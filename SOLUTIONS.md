# 📚 私域AI知识库 — 解决方案集合

> 项目根目录：`C:\Users\19054\Desktop\RAG知识库`
> 最后更新：2026-05-29

---

## 一、项目结构总览

```
RAG知识库/
├── rag.py          ← RAG引擎核心（文本提取、搜索、问答）
├── auth.py         ← 用户认证（注册、登录、角色、限次）
├── server.py       ← FastAPI 服务（API路由 + 前端HTML页面）
├── config.json     ← 系统配置（API Key、模型名、限次等）
├── SOLUTIONS.md    ← 本文件
├── data/
│   ├── users.json      ← 用户数据库
│   ├── sessions.json   ← 登录会话
│   └── uploads/        ← 用户上传的原始文件
├── knowledge/          ← 用户知识库（分目录）
│   └── u_{user_id}/
│       └── chunks.json ← 切好的知识块
└── __pycache__/
```

### 启动方式

```bash
cd /c/Users/19054/Desktop/RAG知识库
python server.py 8765
# → http://127.0.0.1:8765
# 默认管理员 admin / admin888
```

---

## 二、核心代码架构

### 2.1 rag.py — RAG 引擎

| 函数 | 位置(行) | 职责 | 备注 |
|------|----------|------|------|
| `extract_text_from_file()` | 49 | 提取 PDF/DOCX/XLSX/TXT/MD 文本 | 依赖 fitz、docx、pandas |
| `split_text()` | 69 | 按句号切块 2000字/块，200字重叠 | 纯 Python |
| `_norm()` | 91 | 中文数字→阿拉伯数字（四→4） | 解决"四班"↔"4班"不匹配 |
| `_tokenize()` | 95 | 切词：CJK bigram + alnum 不分家 | 保留单字，不跨界 |
| `_substring_score()` | 123 | 子串模糊匹配得分 | 处理部分匹配 |
| `keyword_match()` | 134 | 综合评分 = token 60% + 子串 40% | 改进后的核心搜索函数 |
| `learn_files()` | 167 | 学习一个或多个文件 | 去重检查 source_key |
| `search()` | 198 | 搜索 top_k 个知识块 | 遍历所有 chunks 打分 |
| `ask()` | 210 | 用户问答 → 调 DeepSeek API | 上下文 + System Prompt |
| `load_knowledge()` | 156 | 加载某用户知识库 | |

### 2.2 auth.py — 用户认证

| 函数 | 行 | 职责 |
|------|----|------|
| `register()` | 27 | 注册+自动登录 |
| `login()` | 61 | 登录+签发 token |
| `validate_token()` | 76 | token→user_id |
| `check_daily_limit()` | 116 | 每日限次检查 |
| `increment_count()` | 139 | 计数+1 |

**限次逻辑：** admin=不限，vip=200次/天，user=10次/天。

### 2.3 server.py — FastAPI 服务

| 路由 | 方法 | 权限 | 功能 |
|------|------|------|------|
| `/` | GET | 公开 | 登录页 |
| `/chat` | GET | 公开(页面) | 聊天页 |
| `/admin` | GET | admin | 管理后台页 |
| `/api/login` | POST | 公开 | 登录 |
| `/api/register` | POST | 公开(可关闭) | 注册 |
| `/api/ask` | POST | 登录 | 提问 |
| `/api/upload` | POST | 登录 | 上传文件学习 |
| `/api/admin/users` | GET | admin | 用户列表 |
| `/api/admin/set-role` | POST | admin | 改角色 |
| `/api/admin/delete-user` | POST | admin | 删用户 |
| `/api/admin/config` | GET/POST | admin | 系统配置 |

---

## 三、已解决错误

### #1 课表搜索"四班"匹配不到"4班"

**现象：** 上传课表后，提问"四班的课"返回"未找到相关文档内容"。
**原因：** 原始 `keyword_match()` 的切词逻辑简单，`tokenize("四班")` → `{"四班"}`，`tokenize("中医学4班")` → `{"中医学", "4班"}`，交集为空。中文汉字"四"和阿拉伯数字"4"在字符串层面完全不匹配。

**修复方案（2026-05-29）：**

1. 新增 `CN_NUM_TABLE` 映射 `零一二三四五六七八九十 → 012345678910`
2. 新增 `_norm()` 函数：统一数字表示 + 小写
3. 重写 `_tokenize()`：保留单字CJK、alnum不跨界、加入 CJK bigram
4. 新增 `_substring_score()`：子串匹配得分，处理"四班"↔"中医学4班"这类部分匹配
5. 综合评分：token 交集 60% + 子串匹配 40%

**涉及代码：** `rag.py` 第 88-152 行

**验证方法：**
```python
rag.keyword_match("四班的课", "中医学4班1组 穿刺术 - 杨阳 创实B112 6/1 周一 上午")
# 应该返回 > 0.3 的分数
```

---

## 四、待实施方案

### 方案A ✅ 已完成 — 改进关键词匹配

> 2026-05-29 已实施。

### 方案B 🔄 规划中 — 加向量嵌入搜索

**目标：** 实现语义搜索，让"六一的课"能匹配"6/1星期一"，"穿刺"能跨班级找到所有穿刺课。

**技术选型对比：**

| 方案 | 依赖 | 体积 | 内存 | 成本 | 延迟 |
|------|------|------|------|------|------|
| B1-本地模型 | `sentence-transformers` + `onnxruntime` | 500MB-2GB | 2-4GB | 免费 | 10-20s/启动 |
| B2-通义千问API | `requests` | 0 | 0 | 免费(100万tokens/月) | ~0.5s/次 |
| B3-BGE-M3 | `FlagEmbedding` | ~2GB | 4GB | 免费 | 10-30s/启动 |
| B4-硅基流动API | `requests` | 0 | 0 | ¥0.15/百万tokens | ~0.5s/次 |

**推荐方案：B2 通义千问 embedding API（免费，零部署）**

**具体实现思路：**

1. **新增 `embedding.py` 模块：**
   ```python
   # 调用通义千问 text-embedding-v2 API
   # 每次 learn_files 时生成向量并保存
   # 搜索时先向量检索 top_50，再关键词重排
   ```

2. **知识块格式升级：**
   ```python
   {
     "id": "...",
     "text": "...",
     "embedding": [0.123, 0.456, ...],  # 新增
     "source": "...",
     "filename": "...",
     "index": 0,
   }
   ```

3. **新增向量存储文件：**
   ```
   knowledge/u_{user_id}/
   ├── chunks.json     ← 文本+向量（合在一起）
   └── (或者分拆为 vectors.npy 加速加载)
   ```

4. **搜索改为混合检索：**
   - 向量检索（余弦相似度）取 top_50
   - 关键词匹配对 top_50 重排取 top_10
   - 最终分数 = 向量分 × 0.7 + 关键词分 × 0.3

5. **增量更新：** 只有新增/重新学习的文件才更新向量，已有向量不变

**性能影响：** 每个 chunk 约 2000 字，embedding 一次约 0.2 秒（API），100 个 chunk 约 20 秒（可批量提交）。

**注意事项：**
- 通义千问 embedding 模型是 text-embedding-v2，维度 1536
- 需要使用单独的 API Key（DashScope），不是 DeepSeek 的
- 启动首问可能较慢（如果有大量向量需要计算）
- 向量存储可以用 numpy 的 `.npy` 格式提高加载速度

---

## 五、开发路线图

### Phase 1 ✅ 基础功能 — 已完成
- [x] 基础 RAG 引擎（文本提取+切块+关键词搜索）
- [x] 多用户数据隔离
- [x] 用户认证系统
- [x] 每日限次（user 10次、vip 200次）
- [x] 管理后台
- [x] 前端登录/注册/聊天页面
- [x] 关键词匹配优化（数字统一+子串匹配）

### Phase 2 🔄 搜索增强 — 规划中
- [ ] 向量嵌入搜索（方案B：通义千问 API）
- [ ] 混合检索（向量+关键词）
- [ ] 搜索结果高亮
- [ ] 知识库增量更新优化

### Phase 3 📱 商业化 — 远期规划
- [ ] 用户系统完善（VIP 到期时间、付费注册）
- [ ] 案例集首页/营销页面
- [ ] 使用统计图表
- [ ] 自定义 AI 人格（行业预设）
- [ ] 嵌入到第三方网站（iframe）
- [ ] 导出问答记录

---

## 六、已知坑点

| 问题 | 原因 | 解决办法 |
|------|------|----------|
| PDF 表格提取乱码 | `fitz` 不支持复杂表格 | 建议把表格转为 XLSX 再上传 |
| XLSX 内容被截断 | `split_text` 可能从中间切 | 已用句号断句优化 |
| 断电后启动慢 | 每次加载 chunks.json | 数据量<1000条时<1秒，可接受 |
| 中文数字匹配不到 | 原始代码无数字统一 | 已修复（见方案A） |
| 用户上传同名文件 | 去重依赖 source_key 路径 | 用时间戳前缀区分 |
| 首次启动没管理员 | 自动检测并创建 | 见 server.py 第 664-672 行 |

---

## 七、快速调试

### 测试搜索
```python
cd /c/Users/19054/Desktop/RAG知识库
python3 -c "
import rag
results = rag.search('四班的课', 'u_54b3de22ef73810f')
for r in results:
    print(f\"得分:{rag.keyword_match('四班的课', r['text']):.3f} | {r['text'][:60]}\")
"
```

### 测试问答
```python
python3 -c "
import rag
print(rag.ask('四班周一上午有什么课', 'u_54b3de22ef73810f'))
"
```

### 查看知识库统计
```python
python3 -c "
import rag
print(rag.get_stats('u_54b3de22ef73810f'))
"
```
