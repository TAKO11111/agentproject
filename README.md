# 💊 Agent-RAG 智能健康助手

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue)](https://python.org)
[![LangChain](https://img.shields.io/badge/LangChain-1.2-green)](https://langchain.com)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.136-teal)](https://fastapi.tiangolo.com)
[![License](https://img.shields.io/badge/License-MIT-yellow)](LICENSE)

> **基于 LangChain + 通义千问的 RAG 智能健康咨询系统**  
> 集成向量知识库检索、外部工具调用、多对话管理、长短期记忆，提供 Web 图形界面。

---

## 📋 目录

- [功能特性](#-功能特性)
- [项目结构](#-项目结构)
- [快速开始](#-快速开始)
- [Web 界面](#-web-界面)
- [API 参考](#-api-参考)
- [架构设计](#-架构设计)
- [增强记录](#-增强记录---v20-新增功能)
- [配置说明](#-配置说明)
- [注意事项](#-注意事项)

---

## ✨ 功能特性

### 🤖 智能健康咨询

基于 RAG（检索增强生成）从本地知识库检索医疗常识，结合大模型生成合规科普回答：

- **RAG 知识库检索** — 自动检索 `.txt` / `.pdf` 医疗文档，提供专业参考资料
- **MMR 多样性检索** — 最大边界相关性算法，兼顾结果相关性与内容多样性
- **联网搜索补充** — 集成 Tavily 搜索引擎，知识库不足时自动联网
- **来源引用** — 回答中标注参考来源，增强可信度

### 🛠️ 外部工具集成

| 工具 | 功能 |
|------|------|
| `rag_summarize` | 从向量数据库检索医疗知识 |
| `web_search` | Tavily 联网搜索 |
| `get_weather` | 高德地图天气查询 |
| `get_location` | 地址 → 经纬度转换 |
| `get_hospital` | 搜索附近 5 家医院 |
| `go_hospital` | 规划就医最优路线 |
| `generate_external_data` | 生成个人健康报告 |
| `fetch_external_data` | 获取历史健康报告 |

### 🧠 长短期记忆机制

```
用户提问
    │
    ▼
① 从 MySQL 拉取历史对话总结（长期记忆）
② 从 Redis 拉取最近 20 轮对话（短期记忆）
③ 注入到 messages → 发给 LLM
④ LLM 流式输出回复
⑤ 本轮对话存入 Redis
⑥ 若轮数 > 20 → LLM 精简总结 → 存入 MySQL
```

- **短期记忆（Redis）**：保留最近 20 轮对话，毫秒级读写
- **长期记忆（MySQL）**：超出阈值后自动 LLM 精简总结，持久化存储
- **多对话隔离**：每个对话独立管理上下文，互不干扰

### 🌐 Web 图形界面

- 多对话管理（创建 / 切换 / 删除）
- SSE 实时流式聊天
- 文件拖拽上传知识库
- 医疗内容自动校验
- 响应式设计，适配桌面与移动端

---

## 📁 项目结构

```
agent-rag/
├── app.py                        # FastAPI Web 服务（新增）
├── main.py                       # 命令行启动入口
├── agent/
│   ├── react_agent.py            # 核心 Agent（ReAct + 流式输出）
│   └── tools/
│       ├── agent_tools.py        # 工具定义 + 用户 ID 注入
│       └── middleware.py         # 工具监控 + 动态 prompt
├── config/
│   ├── agent.yaml                # API 密钥、默认用户
│   ├── chroma.yaml               # 向量库检索/分片参数（增强）
│   ├── context_store.yaml        # Redis/MySQL 配置
│   ├── prompts.yaml              # 提示词路径
│   └── rag.yaml                  # 模型名称与密钥
├── context/
│   ├── manager.py                # 对话上下文管理器（增强：多对话支持）
│   ├── redis_store.py            # Redis 存储（增强：多对话 CRUD）
│   └── mysql_store.py            # MySQL 存储（增强：conversation_id）
├── rag/
│   ├── rag_service.py            # RAG 检索增强生成服务（增强）
│   ├── vector_store.py           # 向量库服务（增强：去重/MMR/医疗校验）
│   └── validator.py              # 医疗内容校验器（新增）
├── models/
│   └── factory.py                # 模型工厂（通义千问 + DashScope）
├── prompts/
│   ├── main_prompt.txt           # 主 Agent 提示词
│   ├── rag_prompt.txt            # RAG 检索提示词（增强）
│   ├── report_prompt.txt         # 报告生成提示词
│   └── summary_prompt.txt        # 对话总结提示词
├── static/
│   ├── css/style.css             # 前端样式（新增）
│   └── js/chat.js                # 前端交互逻辑（新增）
├── templates/
│   └── index.html                # 前端页面（新增）
├── uploads/                      # 文件上传临时目录
├── data/                         # 知识库原始文件
├── chroma_db/                    # Chroma 向量库持久化
└── utils/
    ├── config_get.py             # YAML 配置加载
    ├── filedata_get.py           # 文件读取工具
    ├── path_tool.py              # 路径工具
    └── prompts_load.py           # 提示词加载
```

---

## 🚀 快速开始

### 环境要求

- Python 3.10+
- Redis（短期对话存储）
- MySQL（长期总结存储）
- [DashScope API Key](https://help.aliyun.com/document_detail/2712195.html)（通义千问）
- 高德地图 API Key（可选，天气/医院）
- Tavily API Key（可选，联网搜索）

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

**核心依赖**：

| 包 | 用途 |
|----|------|
| `langchain` / `langchain-community` / `langchain-chroma` | LangChain 框架与 Chroma 向量库 |
| `dashscope` | 通义千问 API |
| `fastapi` / `uvicorn` / `jinja2` / `python-multipart` | Web 服务与前端 |
| `redis` | Redis 客户端 |
| `pymysql` | MySQL 客户端 |
| `pyyaml` | YAML 配置解析 |
| `pypdf` | PDF 文件解析 |

### 2. 配置 API 密钥

编辑 `config/rag.yaml`：

```yaml
chat_model_name: qwen-max
embedding_model_name: text-embedding-v4
dashscope_api_key: sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
```

编辑 `config/agent.yaml`：

```yaml
gaode_api_key: xxxxxxxxxxxxxxxxxxxxxxxxxxxxx
tavily_api_key: tvly-xxxxxxxxxxxxxxxxxxxxxxx
default_user_id: "user_default"
```

### 3. 配置数据库

编辑 `config/context_store.yaml`：

```yaml
redis:
  host: "127.0.0.1"
  port: 6379
  max_rounds: 20

mysql:
  host: "127.0.0.1"
  port: 3306
  user: "root"
  password: "your_password"
  database: "agent_context"
```

创建 MySQL 数据库：

```sql
CREATE DATABASE IF NOT EXISTS agent_context DEFAULT CHARSET utf8mb4;
```

> 表 `conversation_summaries` 首次启动自动创建，无需手动建表。

### 4. 准备知识库

将 `.txt` / `.pdf` 医疗文档放入 `data/` 目录，首次启动自动加载到 Chroma。

### 5. 启动服务

**命令行模式**：

```bash
python main.py
```

**Web 模式**（推荐）：

```bash
python app.py
```

服务启动后自动检测可用端口，访问终端输出的地址即可。

---

## 🌐 Web 界面

### 启动

```bash
python app.py
```

访问 `http://127.0.0.1:8000`（端口被占用时自动递增）。

### 界面预览

```
┌─────────────────────────────────────────────────────┐
│  💊 智能健康助手                    [📤] [+]        │
├────────────┬────────────────────────────────────────┤
│ 📋 对话列表 │  💬 开始一段新的健康咨询               │
│            │                                        │
│  💬 新对话  │       🚀 开始新对话                    │
│  💬 新对话  │                                        │
│            │  ┌──────────────────────────────────┐  │
│            │  │ 输入您的健康问题...    [➤]        │  │
│   [新建]   │  └──────────────────────────────────┘  │
└────────────┴────────────────────────────────────────┘
```

### 功能操作

| 操作 | 方式 |
|------|------|
| **新建对话** | 点击右上角 `[+]`、左侧底部「新建对话」、空状态「开始新对话」 |
| **切换对话** | 点击左侧对话列表 |
| **删除对话** | 悬停对话项，点击 `×` |
| **发送消息** | 输入文字后按 `Enter`（`Shift+Enter` 换行） |
| **上传文件** | 点击 `[📤]` → 选择或拖拽 `.txt`/`.pdf` 文件 |
| **切换侧栏** | 点击左上角 `☰` |

---

## 📡 API 参考

### 对话管理

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/api/conversations?user_id=web_user` | 获取对话列表 |
| `POST` | `/api/conversations` | 创建新对话 |
| `DELETE` | `/api/conversations/{id}?user_id=web_user` | 删除对话 |

### 聊天

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/api/chat/{conv_id}` | SSE 流式聊天 |
| `GET` | `/api/conversations/{id}/messages?user_id=web_user` | 获取历史消息 |

### 知识库

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/api/knowledge/upload` | 上传文件到知识库 |
| `GET` | `/api/knowledge/files` | 文件列表 |
| `GET` | `/api/knowledge/stats` | 知识库统计 |
| `POST` | `/api/knowledge/cleanup?dry_run=true` | 清理重复内容 |

### 系统

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/api/health` | 健康检查 |

### SSE 流式聊天示例

```python
import requests, json

resp = requests.post(
    "http://127.0.0.1:8000/api/chat/{conv_id}",
    data={"query": "高血压需要注意什么？", "user_id": "web_user"},
    stream=True,
)
for line in resp.iter_lines():
    if line and line.startswith(b"data: "):
        data = json.loads(line[6:])
        if data["type"] == "chunk":
            print(data["content"], end="", flush=True)
```

### 文件上传示例

```python
with open("health_guide.pdf", "rb") as f:
    resp = requests.post(
        "http://127.0.0.1:8000/api/knowledge/upload",
        files={"file": f},
        data={"user_id": "web_user"},
    )
    print(resp.json())
```

---

## 🏗 架构设计

```
┌──────────────────────────────────────────────────────────┐
│                     用户浏览器                             │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐   │
│  │  对话列表侧栏  │  │  聊天消息区域  │  │  文件上传弹窗  │   │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘   │
└─────────┼──────────────────┼──────────────────┼──────────┘
          │ REST             │ SSE              │ File
          ▼                  ▼                  ▼
┌──────────────────────────────────────────────────────────┐
│                  FastAPI Web 服务 (app.py)                 │
│  ┌──────────────┐  ┌──────────────┐  ┌────────────────┐  │
│  │  对话管理 API  │  │  SSE 聊天流   │  │  知识库管理 API  │  │
│  └──────┬───────┘  └──────┬───────┘  └───────┬────────┘  │
└─────────┼──────────────────┼──────────────────┼──────────┘
          │                  │                  │
          ▼                  ▼                  ▼
   ┌────────────┐   ┌──────────────┐   ┌──────────────────┐
   │  Redis     │   │   ReAct Agent │   │  Chroma 向量库   │
   │  MySQL     │   │  (通义千问)    │   │  + 医疗校验器    │
   │  上下文存储  │   │  + 8 种工具   │   │  + 内容去重      │
   └────────────┘   └──────────────┘   └──────────────────┘
```

### 核心流程

**对话流程**：
1. 用户输入 → `agent.execute(query, user_id, conversation_id)`
2. 构建 messages：MySQL 总结 + Redis 历史 + 当前问题
3. LLM 自主决策：直接回答 / 调用工具（RAG检索、天气、医院等）
4. 流式输出回复到前端
5. 存入 Redis，检查溢出 → 触发 LLM 总结 → 存入 MySQL

**文件上传流程**：
1. 用户选择文件 → 上传到临时目录
2. **医疗内容校验**：关键词匹配（150+ 医疗关键词）→ 可选 LLM 二次验证
3. **文件级去重**：MD5 校验
4. **文本分片**：RecursiveCharacterTextSplitter（支持中文标点）
5. **内容级去重**：SHA256 哈希比对
6. 存入 Chroma 向量库

---

## 🆕 增强记录 — v2.0 新增功能

### 多对话管理（2026-05）

| 改动 | 文件 | 说明 |
|------|------|------|
| 对话隔离 | `context/redis_store.py` | 支持 `conversation_id`，每个对话独立存 key |
| 对话 CRUD | `context/redis_store.py` | 新增 `list/create/delete/update_conversation` |
| MySQL 适配 | `context/mysql_store.py` | 总结表新增 `conversation_id` 字段 |
| 管理器适配 | `context/manager.py` | 所有方法支持 `conversation_id` |
| Agent 适配 | `agent/react_agent.py` | `execute()` 接收 `conversation_id` |

### FastAPI Web 服务（2026-05）

| 改动 | 文件 | 说明 |
|------|------|------|
| 后端 API | `app.py`（新增） | 对话管理 / SSE 聊天 / 文件上传 / 知识库管理 |
| 前端页面 | `templates/index.html`（新增） | 现代化 UI，侧栏 + 聊天 + 上传弹窗 |
| 前端样式 | `static/css/style.css`（新增） | 完全自定义样式，响应式设计 |
| 前端交互 | `static/js/chat.js`（新增） | SSE 流式渲染、对话切换、文件拖拽上传 |
| 自动端口 | `app.py` | 端口被占用时自动递增查找可用端口 |

### 文件上传与知识库（2026-05）

| 改动 | 文件 | 说明 |
|------|------|------|
| 医疗内容校验 | `rag/validator.py`（新增） | 150+ 医疗关键词 + 文件名辅助 + 可选 LLM 验证 |
| 内容级去重 | `rag/vector_store.py` | SHA256 内容哈希比对，精准去重 |
| 文件上传 | `rag/vector_store.py` | 新增 `upload_user_file()` 完整流程 |
| 知识库清理 | `rag/vector_store.py` | 新增 `clean_duplicates()` 工具 |
| MMR 检索 | `rag/vector_store.py` | 切换为 MMR 模式，提升结果多样性 |
| 检索精度 | `rag/rag_service.py` | 结果去重、来源标记、相关性排序 |

### Bug 修复（2026-05）

| 问题 | 修复 |
|------|------|
| 模型复读用户问题 | 流式输出时只处理 `role="ai"` 的消息 |
| `get_user_id()` 参数缺失 | 改为默认参数 + 全局用户 ID 注入 |
| 文本框高度为 0 | `autoResizeTextarea()` 跳过 hidden 状态 |
| 文件上传对话框弹出两次 | `stopPropagation()` 阻止冒泡 |
| 上传失败进度条不消失 | 修复 `clearInterval` 在 catch 路径的执行 |

---

## ⚙️ 配置说明

### `config/chroma.yaml` — 向量库

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `k` | MMR 最终返回文档数 | `5` |
| `fetch_k` | MMR 候选文档数 | `20` |
| `lambda_mult` | 多样性参数（0-1） | `0.7` |
| `chunk_size` | 分块字符数 | `500` |
| `chunk_overlap` | 分块重叠字符数 | `50` |
| `separators` | 分块分隔符（含中文标点） | `["\n\n","\n","。","！","？",...]` |
| `medical_check.enabled` | 是否启用医疗校验 | `true` |
| `medical_check.use_llm` | 是否启用 LLM 二次验证 | `false` |

### `config/context_store.yaml` — 上下文存储

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `redis.max_rounds` | Redis 最大对话轮数 | `20` |
| `redis.expire_seconds` | 过期时间（0=永不过期） | `86400` |
| `mysql.database` | 数据库名 | `agent_context` |

---

## 📝 注意事项

1. **医疗合规**：所有回答均标注「科普参考，不替代医疗诊断」，**不提供诊断结论**
2. **API 费用**：通义千问、Tavily、高德地图均按量计费，请注意用量
3. **Redis 持久化**：建议开启 Redis AOF/RDB 持久化，避免重启丢失对话
4. **MySQL 连接**：连接失败不会阻塞 Agent 启动，仅在日志提示
5. **文件上传**：仅支持 `.txt` / `.pdf`，最大 20MB，非医疗内容将被拒绝

---

<div align="center">

**💊 智能健康助手 — 科普参考，不替代专业医疗诊断**

如果遇到健康问题，请及时咨询执业医师。

</div>
