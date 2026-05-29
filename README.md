# 📚 私域AI知识库系统

> 面向小B商户的私有部署 AI 知识库，数据本地存储，支持多用户隔离、会员管理。

## ✨ 功能

- **多用户系统** — 注册/登录、角色管理（普通/VIP/管理员）、每日限次
- **数据隔离** — 每个用户独立知识库，互不可见
- **文件学习** — 上传 PDF / DOCX / XLSX / TXT / MD / CSV，自动提取文本
- **AI 问答** — 基于 DeepSeek API，引用原文精确回答
- **管理后台** — 用户管理、角色分配、系统配置、统计面板
- **外网穿透** — 配合 ngrok 可公网访问（适合演示/对外服务）

## 🚀 快速开始

```bash
# 1. 克隆
git clone https://github.com/108-l/rag-knowledge-base.git
cd rag-knowledge-base

# 2. 安装依赖
pip install fastapi uvicorn openai numpy fitz python-docx pandas

# 3. 配置 API Key
cp config.example.json config.json
# 编辑 config.json，填入你的 DeepSeek API Key

# 4. 启动
python server.py 8765
# → http://127.0.0.1:8765
```

首次启动会自动创建管理员账号 **admin / admin888**（可在 config.json 中改密码）。

## 🏗️ 项目结构

```
├── server.py       # FastAPI 服务 + 前端页面
├── rag.py          # RAG 引擎（文本提取、搜索、问答）
├── auth.py         # 用户认证模块
├── config.json     # 系统配置（不提交到 Git）
├── config.example.json  # 配置模板
├── SOLUTIONS.md    # 开发笔记 & 解决方案集合
├── data/           # 运行时数据（用户、会话、上传文件）
├── knowledge/      # 知识库存储（按用户隔离）
└── .gitignore
```

## 🔍 搜索说明

当前采用**改进的关键词匹配**，支持：
- 中文数字统一（"四班"↔"4班"）
- 子串模糊匹配
- 双字词+单字双索引

**规划中：** 向量嵌入搜索（语义检索），实现"打针相关的课"→"穿刺术"这种语义匹配。

## 🧩 依赖

| 包 | 用途 | 安装 |
|----|------|------|
| `fastapi` + `uvicorn` | Web 服务 | `pip install fastapi uvicorn` |
| `openai` | DeepSeek API 调用 | `pip install openai` |
| `numpy` | 向量运算（预留） | `pip install numpy` |
| `fitz` (PyMuPDF) | PDF 提取 | `pip install PyMuPDF` |
| `python-docx` | DOCX 提取 | `pip install python-docx` |
| `pandas` | XLSX 读取 | `pip install pandas` |

## 📜 协议

MIT — 可自由使用、修改、商用。
