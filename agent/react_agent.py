from models.factory import chat_model
from utils.prompts_load import load_main_prompt
from langchain.agents import create_agent
from agent.tools.agent_tools import *
from agent.tools.middleware import *
from context.manager import ConversationContextManager
import ssl
ssl._create_default_https_context = ssl._create_unverified_context
import urllib3
urllib3.disable_warnings()

class react_agent:
    def __init__(self):
        # 初始化上下文管理器（Redis + MySQL）
        self._context_manager = ConversationContextManager()

        self.agent = create_agent(
            model=chat_model,
            tools=[
                web_search,
                rag_summarize,
                go_hospital,
                get_user_id,
                get_location,
                get_weather,
                get_hospital,
                generate_external_data,
                fetch_external_data
            ],
            system_prompt=load_main_prompt(),
            middleware=[
                monitor_tool,
                report_prompt_switch
            ]
        )

    def _build_messages_with_history(self, user_id: str, current_query: str, conversation_id: str = "default") -> list[dict]:
        """构建包含历史对话的 messages 列表。

        将 Redis 中的历史对话以 user/assistant 角色交替放入 messages，
        最后追加当前用户问题。这样模型能正确理解对话上下文。

        Args:
            user_id: 用户标识
            current_query: 当前用户问题
            conversation_id: 对话ID

        Returns:
            list[dict]: 完整的 messages 列表
        """
        messages = []

        # 1. 从 MySQL 获取历史总结，以 system 消息注入
        history_summary = self._context_manager._mysql_store.get_all_summaries_as_text(user_id, conversation_id)
        if history_summary:
            messages.append({
                "role": "system",
                "content": f"[以下是用户更早期的对话总结，供参考]\n{history_summary}"
            })

        # 2. 从 Redis 获取最近对话，以 user/assistant 角色交替放入
        conversation = self._context_manager._redis_store.get_conversation(user_id, conversation_id)
        for turn in conversation:
            messages.append({"role": "user", "content": turn["user"]})
            messages.append({"role": "assistant", "content": turn["assistant"]})

        # 3. 追加当前用户问题
        messages.append({"role": "user", "content": current_query})

        return messages

    def execute(self, query: str, user_id: str = "user_default", conversation_id: str = "default", debug: bool = False):
        """Execute the agent query as a stream.

        Args:
            query: user input string
            user_id: 用户标识，用于上下文存取
            conversation_id: 对话ID，用于多对话管理
            debug: when True, print raw chunks for debugging (default False)
        """
        # 0. 将当前用户 ID 注入工具模块，供 get_user_id / generate_external_data 等工具使用
        from agent.tools.agent_tools import set_current_user_id
        set_current_user_id(user_id)

        # 1. 构建 messages 列表：先放入历史对话，最后放入当前用户问题
        messages = self._build_messages_with_history(user_id, query, conversation_id)

        # 2. 使用基础 system_prompt（不含历史上下文，历史已在 messages 中）
        agent_with_context = create_agent(
            model=chat_model,
            tools=[
                web_search,
                rag_summarize,
                go_hospital,
                get_user_id,
                get_location,
                get_weather,
                get_hospital,
                generate_external_data,
                fetch_external_data
            ],
            system_prompt=load_main_prompt(),
            middleware=[
                monitor_tool,
                report_prompt_switch
            ]
        )

        input_dict = {
            "messages": messages
        }

        # 3. 收集完整回复
        full_response_parts = []

        for chunk in agent_with_context.stream(input_dict, stream_mode="values", context={"report": False}):
            # optional raw chunk debug output
            if debug:
                try:
                    # keep debug output minimal and safe
                    print(repr(chunk))
                except Exception:
                    pass
            # Different langchain/langgraph versions may emit different chunk shapes.
            # Be permissive: support keys like 'agent', 'model', or a top-level 'messages'.
            part = None
            if isinstance(chunk, dict):
                if "agent" in chunk:
                    part = chunk["agent"]
                elif "model" in chunk:
                    part = chunk["model"]
                elif "messages" in chunk:
                    # normalize to expected shape
                    part = {"messages": chunk["messages"]}

            if not part:
                # nothing to read in this chunk
                continue

            messages = part.get("messages") or []
            if not messages:
                continue

            msg = messages[-1]

            # 只处理 AI/assistant 角色的消息，跳过用户消息和工具消息
            msg_role = None
            try:
                if hasattr(msg, "type"):
                    msg_role = msg.type
                elif isinstance(msg, dict):
                    msg_role = msg.get("role") or msg.get("type")
            except Exception:
                pass

            if msg_role not in ("ai", "assistant"):
                continue

            # msg may be an object with .content or a dict with 'content'
            content = None
            try:
                if hasattr(msg, "content"):
                    content = msg.content
                elif isinstance(msg, dict) and "content" in msg:
                    content = msg["content"]
            except Exception:
                # be defensive: skip malformed message
                content = None

            if content:
                content_str = str(content).strip()
                full_response_parts.append(content_str)
                yield content_str

        # 3. 对话结束后，将本轮对话存入上下文管理器
        full_response = "".join(full_response_parts)
        if full_response:
            try:
                self._context_manager.add_conversation(user_id, query, full_response, conversation_id)
            except Exception as e:
                print(f"[react_agent] 保存对话上下文失败: {e}")

    def close(self):
        """关闭上下文管理器连接"""
        try:
            self._context_manager.close()
        except Exception:
            pass

if __name__ == "__main__":
    agent = react_agent()
    try:
        for chunk in agent.execute("我是user_default，给我取出我的使用报告\n", user_id="user_default"):
            print(chunk, end="", flush=True)
    finally:
        agent.close()