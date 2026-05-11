"""
上下文管理器：协调 Redis（短期对话）、MySQL（长期总结）和 LLM 精简总结。
- 对话存入 Redis，保留最近 20 轮
- 超出 20 轮后，将最早的对话通过 LLM 精简总结后存入 MySQL
- 每次对话时，从 MySQL 拉取历史总结注入到上下文中
"""
from context.redis_store import RedisContextStore
from context.mysql_store import MySQLSummaryStore
from models.factory import chat_model
from utils.config_get import context_store_conf
from utils.prompts_load import load_summary_prompt
from langchain_core.prompts import PromptTemplate
from langchain_core.output_parsers import StrOutputParser


class ConversationContextManager(object):
    """对话上下文管理器"""

    def __init__(self):
        self._redis_store = RedisContextStore()
        self._mysql_store = MySQLSummaryStore()
        self._max_rounds = context_store_conf["redis"]["max_rounds"]
        self._trigger_threshold = context_store_conf["summary"]["trigger_threshold"]
        # 初始化总结链
        self._summary_prompt = PromptTemplate.from_template(load_summary_prompt())
        self._summary_chain = self._summary_prompt | chat_model | StrOutputParser()

    def get_context_for_agent(self, user_id: str) -> str:
        """获取应注入到 agent 的完整上下文文本。

        包括：
        - MySQL 中的历史总结（长期记忆）
        - Redis 中的最近对话（短期记忆）

        Args:
            user_id: 用户标识

        Returns:
            str: 格式化的上下文文本
        """
        parts = []

        # 1. 从 MySQL 获取历史总结
        history_summary = self._mysql_store.get_all_summaries_as_text(user_id)
        if history_summary:
            parts.append(history_summary)

        # 2. 从 Redis 获取最近对话
        recent_text = self._redis_store.get_all_as_text(user_id)
        if recent_text:
            parts.append("[最近对话]")
            parts.append(recent_text)

        return "\n".join(parts) if parts else ""

    def add_conversation(self, user_id: str, user_msg: str, assistant_msg: str):
        """记录一轮对话，自动处理溢出总结。

        Args:
            user_id: 用户标识
            user_msg: 用户消息
            assistant_msg: 助手回复
        """
        # 1. 先存入 Redis
        self._redis_store.add_round(user_id, user_msg, assistant_msg)

        # 2. 检查是否溢出
        current_rounds = self._redis_store.get_round_count(user_id)
        if current_rounds > self._max_rounds:
            # 计算需要弹出的轮数（弹出超出部分）
            overflow_count = current_rounds - self._max_rounds
            self._summarize_and_archive(user_id, overflow_count)

    def _summarize_and_archive(self, user_id: str, count: int):
        """弹出最旧的 N 轮对话，用 LLM 精简总结后存入 MySQL。

        Args:
            user_id: 用户标识
            count: 要弹出的轮数
        """
        # 1. 弹出旧对话
        popped = self._redis_store.pop_oldest_rounds(user_id, count)
        if not popped:
            return

        # 2. 格式化为文本
        lines = []
        for i, turn in enumerate(popped, 1):
            lines.append(f"第{i}轮：")
            lines.append(f"  用户: {turn['user']}")
            lines.append(f"  助手: {turn['assistant']}")
            lines.append("")
        conversation_text = "\n".join(lines)

        # 3. 调用 LLM 做精简总结
        try:
            summary = self._summary_chain.invoke({"conversation": conversation_text})
            summary = summary.strip()
        except Exception as e:
            print(f"[ConversationContextManager] LLM 总结失败: {e}，使用原始截断文本")
            # 降级：取前 500 字作为简单总结
            summary = conversation_text[:500] + "..."

        # 4. 存入 MySQL
        self._mysql_store.save_summary(user_id, summary, len(popped))
        print(f"[ConversationContextManager] 用户 {user_id} 的 {len(popped)} 轮对话已总结归档")

    def get_recent_rounds(self, user_id: str) -> int:
        """获取当前用户的最近对话轮数"""
        return self._redis_store.get_round_count(user_id)

    def clear_user_context(self, user_id: str):
        """清除指定用户的所有上下文（Redis + MySQL 不删，仅清 Redis）"""
        self._redis_store.clear(user_id)

    def close(self):
        """关闭所有连接"""
        self._redis_store.close()
        self._mysql_store.close()
