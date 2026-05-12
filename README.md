# Agent-RAG 智能健康助手

基于 LangChain + 通义千问的 RAG（检索增强生成）智能健康咨询 Agent，集成向量知识库检索、外部 API 工具调用、以及基于 Redis + MySQL 的长对话上下文记忆机制。

---

## 项目结构

```
agent-rag/
├── main.py                      # 启动入口
├── agent/
│   ├── react_agent.py           # 核心 Agent（ReAct 模式，流式输出）
│   └── tools/
│       ├── agent_tools.py       # 工具定义（RAG检索、天气、医院、报告等）
│       └── middleware.py        # 中间件（工具监控、动态 prompt 切换）
├── config/
│   ├── agent.yaml               # Agent 配置（API 密钥、默认用户ID）
│   ├── chroma.yaml              # Chroma 向量库配置
│   ├── context_store.yaml       # 上下文存储配置（Redis + MySQL）
│   ├── prompts.yaml             # 提示词路径配置
│   └── rag.yaml                 # RAG 模型配置（模型名、API密钥）
├── context/
│   ├── __init__.py
│   ├── manager.py               # 上下文管理器（协调 Redis/MySQL/LLM总结）
│   ├── redis_store.py           # Redis 短期对话存储（最近20轮）
│   └── mysql_store.py           # MySQL 长期总结存储
├── data/                        # 知识库原始文件（.txt / .pdf）
├── chroma_db/                   # Chroma 向量库持久化目录
├── models/
│   └── factory.py               # 模型工厂（单例模式）
├── prompts/
│   ├── main_prompt.txt          # 主 Agent 系统提示词
│   ├── rag_prompt.txt           # RAG 检索总结提示词
│   ├── report_prompt.txt        # 报告生成提示词
│   └── summary_prompt.txt       # 对话总结提示词
├── rag/
│   ├── rag_service.py           # RAG 总结服务
│   └── vector_store.py          # 向量库服务（加载、检索、报告存取）
├── utils/
│   ├── config_get.py            # 配置加载
│   ├── filedata_get.py          # 文件读取（PDF/TXT/MD5）
│   ├── path_tool.py             # 路径工具
│   └── prompts_load.py          # 提示词加载
└── venv/                        # Python 虚拟环境
```

---

## 功能特性

### 1. 智能健康咨询
- 基于 RAG 从本地知识库检索医疗常识，结合大模型生成合规科普回答
- 支持联网搜索（Tavily）作为知识库补充

### 2. 外部工具集成
| 工具 | 功能 |
|------|------|
| `rag_summarize` | 从向量数据库检索医疗知识 |
| `web_search` | Tavily 联网搜索 |
| `get_weather` | 高德地图天气查询 |
| `get_location` | 地址→经纬度转换 |
| `get_hospital` | 搜索附近 5 家医院 |
| `go_hospital` | 规划到医院的最优路线 |
| `generate_external_data` | 生成用户健康报告 |
| `fetch_external_data` | 获取用户历史报告 |

### 3. 长上下文记忆机制

```
用户提问
    │
    ▼
┌─────────────────────────────────────────────┐
│  agent.execute(query, user_id)              │
│                                             │
│  ① 从 Redis 拉取最近 20 轮对话              │
│  ② 从 MySQL 拉取历史对话总结（长期记忆）     │
│  ③ 注入到 messages 中，发给 LLM             │
│  ④ LLM 流式输出回复                         │
│  ⑤ 本轮对话存入 Redis                       │
│                                             │
│  若 Redis 中轮数 > 20：                     │
│    ⑥ 弹出最早对话 → LLM 精简总结            │
│    ⑦ 总结存入 MySQL（持久化）               │
└─────────────────────────────────────────────┘
```

- **短期记忆（Redis）**：保留最近 20 轮对话，快速读写
- **长期记忆（MySQL）**：超出 20 轮后自动触发 LLM 精简总结，持久化存储
- **上下文注入**：每次对话自动将历史对话以 `user`/`assistant` 角色注入 messages，模型能正确理解对话上下文

---

## 快速开始

### 环境要求

- Python 3.10+
- Redis（用于短期对话存储）
- MySQL（用于长期总结存储）
- 通义千问 API Key（DashScope）
- 高德地图 API Key（可选，用于天气/医院工具）
- Tavily API Key（可选，用于联网搜索）

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

核心依赖：
```
langchain langchain-community langchain-chroma
dashscope                          # 通义千问
redis                              # Redis 客户端
pymysql                            # MySQL 客户端
pyyaml                             # YAML 配置解析
```

### 2. 配置 API 密钥

编辑 `config/rag.yaml`：

```yaml
chat_model_name: qwen-max
embedding_model_name: text-embedding-v4
dashscope_api_key: <你的通义千问API密钥>
```

编辑 `config/agent.yaml`：

```yaml
gaode_api_key: <你的高德地图API密钥>
tavily_api_key: <你的Tavily API密钥>
default_user_id: "user_default"
```

### 3. 配置上下文存储

编辑 `config/context_store.yaml`：

```yaml
redis:
  host: "127.0.0.1"
  port: 6379
  password: ""
  db: 0
  max_rounds: 20          # Redis 中保留的最大对话轮数

mysql:
  host: "127.0.0.1"
  port: 3306
  user: "root"
  password: "<你的MySQL密码>"
  database: "agent_context"   # 需提前创建此数据库
```

**创建 MySQL 数据库**：

```sql
CREATE DATABASE IF NOT EXISTS agent_context DEFAULT CHARSET utf8mb4;
```

> 表 `conversation_summaries` 会在首次启动时自动创建，无需手动建表。

### 4. 准备知识库

将 `.txt` 或 `.pdf` 文件放入 `data/` 目录，首次启动时会自动加载到 Chroma 向量库。

### 5. 启动

```bash
python main.py
```

---

## 使用示例

```python
from agent.react_agent import react_agent

agent = react_agent()

# 第一轮：自我介绍
for chunk in agent.execute("你好，我叫张三，有高血压", user_id="user_001"):
    print(chunk, end="", flush=True)

# 第二轮：agent 会记得上下文
for chunk in agent.execute("我叫什么名字？", user_id="user_001"):
    print(chunk, end="", flush=True)

agent.close()
```

## Web 界面（FastAPI + 多对话 + 文件上传）

项目现已集成 FastAPI Web 服务，提供图形化界面、多对话管理和文件上传功能。

### 启动 Web 服务

```bash
python app.py
```

访问 `http://127.0.0.1:8000` 即可打开智能健康助手界面。

### Web 功能特性

| 功能 | 说明 |
|------|------|
| **多对话管理** | 左侧对话列表，支持创建、切换、删除多个独立对话 |
| **SSE 流式聊天** | 基于 Server-Sent Events 的实时流式对话输出 |
| **文件上传知识库** | 支持拖拽或点击上传 `.txt` / `.pdf` 文件到向量知识库 |
| **自动对话标题** | 发送首条消息后自动以问题内容更新对话标题 |
| **历史消息加载** | 切换对话时自动加载该对话的历史消息记录 |
| **响应式设计** | 适配桌面和移动设备 |

### API 接口

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/api/conversations` | 获取用户对话列表 |
| `POST` | `/api/conversations` | 创建新对话 |
| `DELETE` | `/api/conversations/{id}` | 删除指定对话 |
| `PUT` | `/api/conversations/{id}/title` | 更新对话标题 |
| `GET` | `/api/conversations/{id}/messages` | 获取对话历史消息 |
| `POST` | `/api/chat/{id}` | SSE 流式聊天 |
| `POST` | `/api/knowledge/upload` | 上传文件到知识库 |
| `GET` | `/api/knowledge/files` | 知识库文件列表 |
| `GET` | `/api/knowledge/stats` | 知识库统计信息 |
| `GET` | `/api/health` | 健康检查 |

### 架构图

```
┌──────────────────────────────────────────────────────┐
│                  用户浏览器 (HTML/CSS/JS)              │
│  ┌─────────────┐  ┌──────────────┐  ┌─────────────┐  │
│  │ 对话列表侧栏 │  │ 聊天消息区域 │  │ 文件上传弹窗 │  │
│  └──────┬──────┘  └──────┬───────┘  └──────┬──────┘  │
└─────────┼─────────────────┼──────────────────┼────────┘
          │ REST API        │ SSE Stream       │ File Upload
          ▼                 ▼                  ▼
┌──────────────────────────────────────────────────────┐
│              FastAPI Web 服务 (app.py)                 │
│  ┌──────────┐ ┌──────────┐ ┌──────────────────────┐  │
│  │ 对话管理 │ │ 聊天流 │ │ 文件上传与知识库管理 │  │
│  └────┬─────┘ └────┬─────┘ └──────────┬───────────┘  │
└───────┼────────────┼───────────────────┼──────────────┘
        │            │                   │
        ▼            ▼                   ▼
   ┌────────┐  ┌──────────┐  ┌──────────────────┐
   │ Redis  │  │  Agent   │  │  Chroma 向量库   │
   │ MySQL  │  │ (LLM)    │  │  (知识库文件)    │
   └────────┘  └──────────┘  └──────────────────┘
```

## 多对话 API 使用示例 (Python)

```python
import requests

BASE = "http://127.0.0.1:8000"

# 1. 创建对话
resp = requests.post(f"{BASE}/api/conversations", data={
    "user_id": "web_user", "title": "高血压咨询"
})
conv = resp.json()["conversation"]
conv_id = conv["id"]

# 2. 发送聊天消息（SSE 流式）
import json
resp = requests.post(f"{BASE}/api/chat/{conv_id}", data={
    "query": "高血压患者饮食需要注意什么？",
    "user_id": "web_user"
}, stream=True)
for line in resp.iter_lines():
    if line and line.startswith(b"data: "):
        data = json.loads(line[6:])
        if data["type"] == "chunk":
            print(data["content"], end="", flush=True)

# 3. 上传文件到知识库
with open("document.pdf", "rb") as f:
    resp = requests.post(f"{BASE}/api/knowledge/upload",
        files={"file": f},
        data={"user_id": "web_user"}
    )
    print(resp.json())
```

### 测试效果
🤖 助手: 好的，张三先生，我已经记住了您今年35岁并且有高血压病史的信息...

👤 用户: 请问我叫什么名字？我有什么健康问题？
🤖 助手: 您叫张三，今年35岁，并且有高血压的健康问题...
```

---

## 配置说明

### `config/context_store.yaml` — 上下文存储

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `redis.host` | Redis 地址 | `127.0.0.1` |
| `redis.port` | Redis 端口 | `6379` |
| `redis.max_rounds` | Redis 最大对话轮数 | `20` |
| `redis.expire_seconds` | Redis key 过期时间（秒），0=永不过期 | `86400` |
| `mysql.host` | MySQL 地址 | `127.0.0.1` |
| `mysql.database` | MySQL 数据库名 | `agent_context` |
| `mysql.summary_table` | 总结存储表名 | `conversation_summaries` |
| `summary.trigger_threshold` | 触发总结的轮数阈值 | `20` |

### `config/rag.yaml` — 模型配置

| 配置项 | 说明 |
|--------|------|
| `chat_model_name` | 对话模型（如 `qwen-max`） |
| `embedding_model_name` | 向量化模型（如 `text-embedding-v4`） |
| `dashscope_api_key` | 阿里云 DashScope API 密钥 |

### `config/chroma.yaml` — 向量库配置

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `collection_name` | 集合名称 | `agent` |
| `persist_directory` | 持久化目录 | `chroma_db` |
| `k` | 检索返回文档数 | `3` |
| `chunk_size` | 文档分块大小 | `500` |
| `chunk_overlap` | 分块重叠大小 | `20` |

---

## 架构说明

### Agent 模式
使用 LangChain 的 `create_agent`（ReAct 模式），Agent 自主决定何时调用工具、如何组合工具结果来回答问题。

### 流式输出
`execute()` 方法是生成器（generator），逐块输出 LLM 回复，适合对接 WebSocket / SSE 等实时交互场景。

### 中间件
- `monitor_tool`：监控每次工具调用的输入输出，便于调试
- `report_prompt_switch`：根据上下文状态动态切换 system prompt（普通模式 / 报告模式）

### 上下文管理
- `ConversationContextManager` 作为协调层，对上层暴露简洁接口
- `RedisContextStore` 负责短期对话的 JSON 序列化存取
- `MySQLSummaryStore` 负责长期总结的持久化，自动建表、断线重连

---

## 注意事项

1. **医疗合规**：所有回答均标注"科普参考，不替代医疗诊断"，不提供诊断结论
2. **API 费用**：通义千问、Tavily、高德地图均按量计费，请注意用量
3. **Redis 持久化**：建议开启 Redis AOF/RDB 持久化，避免重启丢失对话
4. **MySQL 连接**：首次连接失败不会阻塞 Agent 启动，会在日志中提示
