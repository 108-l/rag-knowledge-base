# -*- coding: utf-8 -*-
"""
RAG 知识库引擎 — 支持多用户数据隔离
"""
import os, sys, json, glob, re, hashlib
import numpy as np
from pathlib import Path
from openai import OpenAI

# ─── 配置 ───
CONFIG_FILE = Path(__file__).parent / "config.json"
DEFAULT_MODEL = "deepseek-v4-flash"
DEFAULT_API_URL = "https://api.deepseek.com/v1"
KNOWLEDGE_DIR = Path(__file__).parent / "knowledge"

def get_user_knowledge_dir(user_id: str) -> Path:
    """每个用户独立的知识库目录"""
    d = KNOWLEDGE_DIR / user_id
    d.mkdir(parents=True, exist_ok=True)
    return d

def load_config():
    if CONFIG_FILE.exists():
        try:
            return json.loads(CONFIG_FILE.read_text("utf-8"))
        except:
            pass
    return {}

def get_client():
    cfg = load_config()
    key = cfg.get("api_key", "") or os.environ.get("DEEPSEEK_API_KEY", "")
    if not key:
        return None
    return OpenAI(api_key=key, base_url=cfg.get("api_url", DEFAULT_API_URL))

def get_model():
    return load_config().get("model", DEFAULT_MODEL)

# ─── 文本提取 ───

def extract_text_from_pdf(path: str) -> str:
    import fitz
    doc = fitz.open(path)
    text = "\n".join(page.get_text() for page in doc)
    doc.close()
    return text

def extract_text_from_file(path: str) -> str:
    ext = Path(path).suffix.lower()
    if ext == ".pdf":
        return extract_text_from_pdf(path)
    elif ext == ".docx":
        from docx import Document
        doc = Document(path)
        return "\n".join(p.text for p in doc.paragraphs)
    elif ext in (".xlsx", ".xls"):
        import pandas as pd
        df = pd.read_excel(path, sheet_name=None)
        text = ""
        for sn, sdf in df.items():
            text += f"\n=== {sn} ===\n{sdf.to_string(index=False)}\n"
        return text
    elif ext in (".txt", ".md", ".py", ".json", ".csv"):
        return Path(path).read_text("utf-8", errors="replace")
    else:
        return ""

def split_text(text: str, chunk_size: int = 2000, overlap: int = 200) -> list:
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        if end >= len(text):
            chunks.append(text[start:].strip())
            break
        cut = text.rfind("。", start, end)
        if cut > start + chunk_size // 2:
            chunks.append(text[start:cut+1].strip())
            start = cut + 1
        else:
            chunks.append(text[start:end].strip())
            start = end - overlap
    return [c for c in chunks if len(c) > 20]

# ─── 关键词搜索 ───

# 中文数字→阿拉伯数字映射，解决"四班"↔"4班"不匹配
CN_NUM_TABLE = str.maketrans('零一二三四五六七八九十', '012345678910')

def _norm(text: str) -> str:
    """统一数字表示 + 小写"""
    return text.lower().translate(CN_NUM_TABLE)

def _tokenize(text: str) -> set:
    """改进切词：保留单字CJK + alnum不在CJK上越界"""
    tokens = set()
    i = 0
    while i < len(text):
        ch = text[i]
        if '\u4e00' <= ch <= '\u9fff':
            # CJK bigram
            if i + 1 < len(text) and '\u4e00' <= text[i+1] <= '\u9fff':
                tokens.add(text[i:i+2])
            # 单字也加入（解决末尾CJK字丢失）
            tokens.add(ch)
            i += 1
        elif ch.isalnum():
            j = i
            while j < len(text) and text[j].isalnum():
                # alnum 遇到 CJK 就停（不跨界）
                if '\u4e00' <= text[j] <= '\u9fff':
                    break
                j += 1
            token = text[i:j]
            if token:
                tokens.add(token)
            i = j
        else:
            i += 1
    return tokens

def _substring_score(q: str, c: str) -> float:
    """子串匹配得分：处理『四班』↔『中医学4班』这类部分匹配"""
    matches = 0
    total = 0
    for i in range(len(q)):
        for j in range(i + 1, len(q) + 1):
            total += 1
            if q[i:j] in c:
                matches += 1
    return matches / total if total > 0 else 0

def keyword_match(query: str, chunk: str) -> float:
    q = _norm(query)
    c = _norm(chunk)

    q_tokens = _tokenize(q)
    c_tokens = _tokenize(c)

    if not q_tokens:
        return 0

    # ① token 交集（精确词匹配）
    intersection = q_tokens & c_tokens
    token_score = len(intersection) / len(q_tokens)

    # ② 子串匹配（模糊部分匹配）
    sub_score = _substring_score(q, c)

    # 综合：token 60% + 子串 40%
    return token_score * 0.6 + sub_score * 0.4

# ─── 知识库管理（多用户）───

def load_knowledge(user_id: str) -> list:
    """加载指定用户的知识库"""
    f = get_user_knowledge_dir(user_id) / "chunks.json"
    if f.exists():
        return json.loads(f.read_text("utf-8"))
    return []

def save_knowledge(user_id: str, chunks: list):
    f = get_user_knowledge_dir(user_id) / "chunks.json"
    f.write_text(json.dumps(chunks, ensure_ascii=False, indent=2), "utf-8")

def learn_files(file_paths: list, user_id: str):
    """学习文件（指定用户）"""
    all_chunks = load_knowledge(user_id)
    existing = {c.get("source", "") for c in all_chunks}
    
    new_count = 0
    for fp in file_paths:
        path = Path(fp)
        if not path.exists():
            continue
        source_key = str(path.resolve())
        if source_key in existing:
            continue
        text = extract_text_from_file(str(path))
        if not text:
            continue
        chunks = split_text(text)
        for i, chunk in enumerate(chunks):
            all_chunks.append({
                "id": hashlib.md5(f"{source_key}_{i}".encode()).hexdigest(),
                "source": source_key,
                "filename": path.name,
                "index": i,
                "text": chunk,
            })
        existing.add(source_key)
        new_count += 1
    
    save_knowledge(user_id, all_chunks)
    return new_count

def search(query: str, user_id: str, top_k: int = 8) -> list:
    chunks = load_knowledge(user_id)
    if not chunks:
        return []
    scored = []
    for c in chunks:
        score = keyword_match(query, c["text"])
        if score > 0:
            scored.append((score, c))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [c for _, c in scored[:top_k]]

def ask(question: str, user_id: str) -> str:
    """指定用户问答"""
    client = get_client()
    if not client:
        return "⚠️ 请先在管理后台配置 API Key"
    
    relevant = search(question, user_id, top_k=10)
    if not relevant:
        context = "未找到相关文档内容。"
    else:
        context = "以下是教材原文片段，请严格依据这些内容回答：\n\n"
        for i, c in enumerate(relevant, 1):
            context += f"--- 片段{i} (来自《{c['filename']}》) ---\n{c['text']}\n\n"
    
    system = "你是一个专业的知识问答助手。\n\n## 规则\n1. 必须引用原文具体内容\n2. 原文没有的就说'资料中未明确记载'，不要编造\n3. 回答要精确完整\n\n## 输出格式\n- 每个要点引用原文\n- 分条列举\n- 不确定的地方要说明"
    
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": f"{context}\n\n问题：{question}"},
    ]
    
    try:
        resp = client.chat.completions.create(
            model=get_model(),
            messages=messages,
            temperature=0.05,
            max_tokens=4096,
        )
        return resp.choices[0].message.content
    except Exception as e:
        return f"❌ 调用失败: {e}"

def list_knowledge(user_id: str) -> dict:
    chunks = load_knowledge(user_id)
    sources = {}
    for c in chunks:
        fn = c["filename"]
        if fn not in sources:
            sources[fn] = {"count": 0, "source": c["source"]}
        sources[fn]["count"] += 1
    return sources

def clear_knowledge(user_id: str):
    f = get_user_knowledge_dir(user_id) / "chunks.json"
    if f.exists():
        f.unlink()

def get_stats(user_id: str) -> dict:
    """获取用户知识库统计"""
    chunks = load_knowledge(user_id)
    files = set(c["filename"] for c in chunks)
    return {"chunks": len(chunks), "files": len(files)}
