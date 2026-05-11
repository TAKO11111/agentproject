"""
Redis 对话存储服务：以用户为单位，存储最近 N 轮对话（一问一答为一轮）。
"""
import json
from typing import Optional
import redis
from utils.config_get import context_store_conf


class RedisContextStore(object):
    """Redis 对话上下文存储"""

    def __init__(self):
        redis_conf = context_store_conf["redis"]
        self._pool = redis.ConnectionPool(
            host=redis_conf["host"],
            port=redis_conf["port"],
            password=redis_conf.get("password") or None,
            db=redis_conf["db"],
            max_connections=redis_conf.get("pool_size", 10),
            decode_responses=True,
        )
        self._client = redis.Redis(connection_pool=self._pool)
        self._max_rounds = redis_conf["max_rounds"]
        self._key_prefix = redis_conf["key_prefix"]
        self._expire_seconds = redis_conf.get("expire_seconds", 0)

    def _build_key(self, user_id: str) -> str:
        """构建 Redis key"""
        return f"{self._key_prefix}{user_id}"

    def get_conversation(self, user_id: str) -> list[dict]:
        """获取指定用户的对话历史。

        Returns:
            list[dict]: 对话轮次列表，每项为 {"user": str, "assistant": str, "timestamp": str}
        """
        key = self._build_key(user_id)
        data = self._client.get(key)
        if not data:
            return []
        try:
            return json.loads(data)
        except json.JSONDecodeError:
            print(f"[RedisContextStore] 解析 {key} 失败，返回空列表")
            return []

    def add_round(self, user_id: str, user_msg: str, assistant_msg: str):
        """添加一轮对话。

        Args:
            user_id: 用户标识
            user_msg: 用户消息
            assistant_msg: 助手回复
        """
        import datetime
        key = self._build_key(user_id)
        conversation = self.get_conversation(user_id)
        conversation.append({
            "user": user_msg,
            "assistant": assistant_msg,
            "timestamp": datetime.datetime.now().isoformat(),
        })
        self._client.set(key, json.dumps(conversation, ensure_ascii=False))
        if self._expire_seconds > 0:
            self._client.expire(key, self._expire_seconds)

    def get_round_count(self, user_id: str) -> int:
        """获取当前对话轮数"""
        return len(self.get_conversation(user_id))

    def is_overflow(self, user_id: str) -> bool:
        """检查是否超出最大轮数阈值"""
        return self.get_round_count(user_id) > self._max_rounds

    def pop_oldest_rounds(self, user_id: str, count: int) -> list[dict]:
        """弹出最旧的 N 轮对话并返回。

        Args:
            user_id: 用户标识
            count: 要弹出的轮数

        Returns:
            list[dict]: 被弹出的对话轮次
        """
        key = self._build_key(user_id)
        conversation = self.get_conversation(user_id)
        if count >= len(conversation):
            popped = conversation[:]
            self._client.delete(key)
            return popped
        popped = conversation[:count]
        remaining = conversation[count:]
        self._client.set(key, json.dumps(remaining, ensure_ascii=False))
        if self._expire_seconds > 0:
            self._client.expire(key, self._expire_seconds)
        return popped

    def get_all_as_text(self, user_id: str) -> str:
        """将对话历史格式化为纯文本，方便传给 LLM 做总结。

        Returns:
            str: 格式化的对话文本
        """
        conversation = self.get_conversation(user_id)
        lines = []
        for i, turn in enumerate(conversation, 1):
            lines.append(f"第{i}轮：")
            lines.append(f"  用户: {turn['user']}")
            lines.append(f"  助手: {turn['assistant']}")
            lines.append("")
        return "\n".join(lines)

    def clear(self, user_id: str):
        """清除指定用户的对话历史"""
        key = self._build_key(user_id)
        self._client.delete(key)

    def close(self):
        """关闭连接池"""
        try:
            self._pool.disconnect()
        except Exception:
            pass
