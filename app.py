"""
FastAPI Web 应用 —— 多对话健康咨询 + 文件上传知识库
"""
import os
import uuid
import json
import datetime
import shutil
from pathlib import Path
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException, UploadFile, File, Form, Query
from fastapi.responses import StreamingResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.requests import Request
from jinja2 import Environment, FileSystemLoader, select_autoescape

from agent.react_agent import react_agent
from rag.vector_store import VectorStoreService
from utils.path_tool import get_absolute_path, get_project_root
from utils.config_get import chroma_conf


# ──────────────────────────────────────────
# 全局变量
# ──────────────────────────────────────────
agent_instance: Optional[react_agent] = None
vector_service: Optional[VectorStoreService] = None

# 当前默认用户
DEFAULT_USER_ID = "web_user"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    global agent_instance, vector_service
    print("[FastAPI] 正在初始化 agent 和向量服务...")
    agent_instance = react_agent()
    vector_service = VectorStoreService()
    print("[FastAPI] 初始化完成")
    yield
    # 关闭
    if agent_instance:
        agent_instance.close()
    print("[FastAPI] 已关闭")


app = FastAPI(
    title="智能健康助手",
    description="基于 RAG 的多对话健康咨询系统",
    version="2.0.0",
    lifespan=lifespan,
)

# 挂载静态文件
static_dir = get_absolute_path("static")
if os.path.exists(static_dir):
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

# 手动创建 Jinja2 环境（绕过 Starlette 1.0.0 的缓存兼容性问题）
templates_dir = get_absolute_path("templates")
jinja_env = Environment(
    loader=FileSystemLoader(templates_dir),
    autoescape=select_autoescape(["html", "xml"]),
    auto_reload=False,
    cache_size=0,  # 禁用缓存解决 unhashable type 问题
)


def render_template(name: str, context: dict) -> str:
    """渲染 Jinja2 模板"""
    template = jinja_env.get_template(name)
    return template.render(context)


# ===================================================================
#  页面路由
# ===================================================================

@app.get("/", response_class=HTMLResponse)
async def index_page(request: Request):
    """渲染主页面"""
    html = render_template("index.html", {"request": request, "title": "智能健康助手"})
    return HTMLResponse(html)


# ===================================================================
#  对话管理 API
# ===================================================================

@app.get("/api/conversations")
async def list_conversations(user_id: str = DEFAULT_USER_ID):
    """获取用户的所有对话列表"""
    global agent_instance
    if not agent_instance:
        raise HTTPException(status_code=503, detail="服务未就绪")
    convs = agent_instance._context_manager.list_conversations(user_id)
    return {"conversations": convs}


@app.post("/api/conversations")
async def create_conversation(
    user_id: str = Form(DEFAULT_USER_ID),
    title: str = Form("新对话"),
):
    """创建新对话"""
    global agent_instance
    if not agent_instance:
        raise HTTPException(status_code=503, detail="服务未就绪")
    conv = agent_instance._context_manager.create_conversation(user_id, title=title)
    return {"conversation": conv}


@app.delete("/api/conversations/{conversation_id}")
async def delete_conversation(
    conversation_id: str,
    user_id: str = Query(DEFAULT_USER_ID),
):
    """删除指定对话"""
    global agent_instance
    if not agent_instance:
        raise HTTPException(status_code=503, detail="服务未就绪")
    ok = agent_instance._context_manager.delete_conversation(user_id, conversation_id)
    if not ok:
        raise HTTPException(status_code=404, detail="对话不存在")
    return {"success": True, "message": "对话已删除"}


@app.put("/api/conversations/{conversation_id}/title")
async def update_conversation_title(
    conversation_id: str,
    user_id: str = Form(DEFAULT_USER_ID),
    title: str = Form(...),
):
    """更新对话标题"""
    global agent_instance
    if not agent_instance:
        raise HTTPException(status_code=503, detail="服务未就绪")
    ok = agent_instance._context_manager.update_conversation_title(
        user_id, conversation_id, title
    )
    if not ok:
        raise HTTPException(status_code=404, detail="对话不存在")
    return {"success": True}


@app.get("/api/conversations/{conversation_id}/messages")
async def get_conversation_messages(
    conversation_id: str,
    user_id: str = Query(DEFAULT_USER_ID),
):
    """获取指定对话的历史消息"""
    global agent_instance
    if not agent_instance:
        raise HTTPException(status_code=503, detail="服务未就绪")
    messages = agent_instance._context_manager._redis_store.get_conversation(
        user_id, conversation_id
    )
    return {"messages": messages}


# ===================================================================
#  聊天 API（SSE 流式）
# ===================================================================

@app.post("/api/chat/{conversation_id}")
async def chat_stream(
    conversation_id: str,
    query: str = Form(...),
    user_id: str = Form(DEFAULT_USER_ID),
):
    """发送消息并获取 SSE 流式回复"""
    global agent_instance
    if not agent_instance:
        raise HTTPException(status_code=503, detail="服务未就绪")

    # 确保对话存在（如不存在则自动创建）
    convs = agent_instance._context_manager.list_conversations(user_id)
    if not any(c["id"] == conversation_id for c in convs):
        agent_instance._context_manager.create_conversation(
            user_id, conversation_id=conversation_id, title=query[:30]
        )

    async def event_generator():
        full_response = ""
        try:
            for chunk in agent_instance.execute(
                query, user_id=user_id, conversation_id=conversation_id
            ):
                full_response += chunk
                # SSE 格式
                yield f"data: {json.dumps({'type': 'chunk', 'content': chunk}, ensure_ascii=False)}\n\n"

            yield f"data: {json.dumps({'type': 'done', 'content': full_response}, ensure_ascii=False)}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'content': str(e)}, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# ===================================================================
#  知识库文件管理 API
# ===================================================================

UPLOAD_DIR = get_absolute_path("uploads")
ALLOWED_EXTENSIONS = {".txt", ".pdf"}


@app.post("/api/knowledge/upload")
async def upload_knowledge_file(
    file: UploadFile = File(...),
    user_id: str = Form(DEFAULT_USER_ID),
):
    """上传文件到知识库"""
    global vector_service
    if not vector_service:
        raise HTTPException(status_code=503, detail="服务未就绪")

    # 验证文件类型
    file_ext = os.path.splitext(file.filename or "")[1].lower()
    if file_ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"不支持的文件类型 {file_ext}，仅支持 {', '.join(ALLOWED_EXTENSIONS)}",
        )

    # 保存上传文件到临时目录
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    safe_filename = f"{uuid.uuid4().hex}{file_ext}"
    temp_path = os.path.join(UPLOAD_DIR, safe_filename)

    try:
        # 写入临时文件
        content = await file.read()
        with open(temp_path, "wb") as f:
            f.write(content)

        # 调用向量服务处理文件
        result = vector_service.upload_user_file(temp_path, user_id)

        if not result["success"]:
            # 如果文件已存在，也返回成功（幂等）
            if "已存在" in result["message"]:
                return {
                    "success": True,
                    "message": f"文件「{file.filename}」已存在于知识库中",
                    "chunks": 0,
                }
            raise HTTPException(status_code=400, detail=result["message"])

        return {
            "success": True,
            "message": f"文件「{file.filename}」上传成功，已添加 {result['chunks']} 个知识片段",
            "chunks": result["chunks"],
            "filename": file.filename,
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"文件处理失败: {str(e)}")
    finally:
        # 清理临时文件
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except Exception:
                pass


@app.get("/api/knowledge/files")
async def list_knowledge_files():
    """列出知识库中的文件记录"""
    global vector_service
    if not vector_service:
        raise HTTPException(status_code=503, detail="服务未就绪")
    try:
        files = vector_service.list_uploaded_files()
        return {"files": files, "total": len(files)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取文件列表失败: {str(e)}")


@app.get("/api/knowledge/stats")
async def knowledge_stats():
    """获取知识库统计信息"""
    global vector_service
    if not vector_service:
        raise HTTPException(status_code=503, detail="服务未就绪")
    try:
        files = vector_service.list_uploaded_files()
        stats = vector_service.get_collection_stats()
        return {
            "file_count": len(files),
            "chunk_count": stats.get("total_chunks", 0),
        }
    except Exception as e:
        return {"file_count": 0, "chunk_count": 0, "error": str(e)}


@app.post("/api/knowledge/cleanup")
async def cleanup_knowledge_base(dry_run: bool = Query(True)):
    """清理知识库中的重复内容（默认仅报告不删除）。"""
    global vector_service
    if not vector_service:
        raise HTTPException(status_code=503, detail="服务未就绪")
    try:
        result = vector_service.clean_duplicates(dry_run=dry_run)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"清理失败: {str(e)}")


# ===================================================================
#  系统 API
# ===================================================================

@app.get("/api/health")
async def health_check():
    """健康检查"""
    return {
        "status": "ok",
        "timestamp": datetime.datetime.now().isoformat(),
    }


@app.get("/api/system/info")
async def system_info():
    """获取系统信息"""
    global agent_instance, vector_service
    return {
        "agent_ready": agent_instance is not None,
        "vector_ready": vector_service is not None,
        "upload_dir": UPLOAD_DIR,
        "data_dir": get_absolute_path(chroma_conf["data_path"]),
    }


# ===================================================================
#  启动入口
# ===================================================================

if __name__ == "__main__":
    import uvicorn
    import socket

    def find_available_port(start_port=8000, max_attempts=10):
        """从 start_port 开始查找可用端口"""
        for port in range(start_port, start_port + max_attempts):
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                try:
                    s.bind(("0.0.0.0", port))
                    return port
                except OSError:
                    continue
        return None

    port = find_available_port()
    if port is None:
        print("❌ 无法找到可用端口，请检查网络配置")
        exit(1)

    print("=" * 60)
    print("  💊 智能健康助手 Web 服务")
    print(f"  🌐 访问地址: http://127.0.0.1:{port}")
    print("=" * 60)

    if port != 8000:
        print(f"  ⚠️  端口 8000 被占用，自动使用端口 {port}")

    uvicorn.run("app:app", host="0.0.0.0", port=port, reload=True)
