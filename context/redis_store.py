"""
Redis 对话存储服务：以用户+对话ID为单位，存储最近 N 轮对话（一问一答为一轮）。
支持多对话管理：每个用户可创建多个独立对话。
"""
import json
import datetime
from typing import Optional
import redis
from utils.config_get import context_store_conf


class RedisContextStore(object):
    """Redis 对话上下文存储（支持多对话）"""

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

    # ──────────────────────────────────────────
    # Key 构建
    # ──────────────────────────────────────────

    def _build_key(self, user_id: str, conversation_id: str = "default") -> str:
        """构建对话 Redis key"""
        return f"{self._key_prefix}{user_id}:{conversation_id}"

    def _build_conversations_key(self, user_id: str) -> str:
        """构建用户对话列表 key"""
        return f"{self._key_prefix}{user_id}:conversations"

    # ──────────────────────────────────────────
    # 多对话管理
    # ──────────────────────────────────────────

    def list_conversations(self, user_id: str) -> list[dict]:
        """获取指定用户的所有对话列表。

        Returns:
            list[dict]: 每项为 {"id": str, "title": str, "created_at": str, "updated_at": str}
        """
        key = self._build_conversations_key(user_id)
        data = self._client.get(key)
        if not data:
            return []
        try:
            return json.loads(data)
        except json.JSONDecodeError:
            return []

    def create_conversation(self, user_id: str, conversation_id: str = None, title: str = "新对话") -> dict:
        """创建一个新的对话。

        Args:
            user_id: 用户标识
            conversation_id: 对话ID（不传则自动生成）
            title: 对话标题

        Returns:
            dict: 创建的对话信息
        """
        import uuid
        conv_id = conversation_id or str(uuid.uuid4())
        now = datetime.datetime.now().isoformat()
        conv_info = {
            "id": conv_id,
            "title": title,
            "created_at": now,
            "updated_at": now,
        }
        conversations = self.list_conversations(user_id)
        # 检查是否已存在
        for i, c in enumerate(conversations):
            if c["id"] == conv_id:
                conversations[i] = conv_info
                break
        else:
            conversations.insert(0, conv_info)  # 新对话插到最前面
        self._client.set(
            self._build_conversations_key(user_id),
            json.dumps(conversations, ensure_ascii=False),
        )
        return conv_info

    def update_conversation_title(self, user_id: str, conversation_id: str, title: str) -> bool:
        """更新对话标题。"""
        conversations = self.list_conversations(user_id)
        for c in conversations:
            if c["id"] == conversation_id:
                c["title"] = title
                c["updated_at"] = datetime.datetime.now().isoformat()
                self._client.set(
                    self._build_conversations_key(user_id),
                    json.dumps(conversations, ensure_ascii=False),
                )
                return True
        return False

    def delete_conversation(self, user_id: str, conversation_id: str) -> bool:
        """删除指定对话及其所有消息。"""
        # 1. 删除对话消息
        msg_key = self._build_key(user_id, conversation_id)
        self._client.delete(msg_key)

        # 2. 从对话列表中移除
        conversations = self.list_conversations(user_id)
        new_list = [c for c in conversations if c["id"] != conversation_id]
        if len(new_list) == len(conversations):
            return False
        self._client.set(
            self._build_conversations_key(user_id),
            json.dumps(new_list, ensure_ascii=False),
        )
        return True

    # ──────────────────────────────────────────
    # 对话消息操作
    # ──────────────────────────────────────────

    def get_conversation(self, user_id: str, conversation_id: str = "default") -> list[dict]:
        """获取指定对话的历史消息。

        Returns:
            list[dict]: 对话轮次列表，每项为 {"user": str, "assistant": str, "timestamp": str}
        """
        key = self._build_key(user_id, conversation_id)
        data = self._client.get(key)
        if not data:
            return []
        try:
            return json.loads(data)
        except json.JSONDecodeError:
            print(f"[RedisContextStore] 解析 {key} 失败，返回空列表")
            return []

    def add_round(self, user_id: str, user_msg: str, assistant_msg: str, conversation_id: str = "default"):
        """添加一轮对话。

        Args:
            user_id: 用户标识
            user_msg: 用户消息
            assistant_msg: 助手回复
            conversation_id: 对话ID（默认 "default"）
        """
        key = self._build_key(user_id, conversation_id)
        conversation = self.get_conversation(user_id, conversation_id)
        conversation.append({
            "user": user_msg,
            "assistant": assistant_msg,
            "timestamp": datetime.datetime.now().isoformat(),
        })
        self._client.set(key, json.dumps(conversation, ensure_ascii=False))
        if self._expire_seconds > 0:
            self._client.expire(key, self._expire_seconds)

        # 更新对话的 updated_at
        self.update_conversation_updated_at(user_id, conversation_id)

    def update_conversation_updated_at(self, user_id: str, conversation_id: str):
        """更新对话的更新时间。"""
        conversations = self.list_conversations(user_id)
        for c in conversations:
            if c["id"] == conversation_id:
                c["updated_at"] = datetime.datetime.now().isoformat()
                self._client.set(
                    self._build_conversations_key(user_id),
                    json.dumps(conversations, ensure_ascii=False),
                )
                return

    def get_round_count(self, user_id: str, conversation_id: str = "default") -> int:
        """获取指定对话的轮数"""
        return len(self.get_conversation(user_id, conversation_id))

    def is_overflow(self, user_id: str, conversation_id: str = "default") -> bool:
        """检查是否超出最大轮数阈值"""
        return self.get_round_count(user_id, conversation_id) > self._max_rounds

    def pop_oldest_rounds(self, user_id: str, count: int, conversation_id: str = "default") -> list[dict]:
        """弹出最旧的 N 轮对话并返回。

        Args:
            user_id: 用户标识
            count: 要弹出的轮数
            conversation_id: 对话ID

        Returns:
            list[dict]: 被弹出的对话轮次
        """
        key = self._build_key(user_id, conversation_id)
        conversation = self.get_conversation(user_id, conversation_id)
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

    def get_all_as_text(self, user_id: str, conversation_id: str = "default") -> str:
        """将对话历史格式化为纯文本。

        Returns:
            str: 格式化的对话文本
        """
        conversation = self.get_conversation(user_id, conversation_id)
        lines = []
        for i, turn in enumerate(conversation, 1):
            lines.append(f"第{i}轮：")
            lines.append(f"  用户: {turn['user']}")
            lines.append(f"  助手: {turn['assistant']}")
            lines.append("")
        return "\n".join(lines)

    def clear(self, user_id: str, conversation_id: str = None):
        """清除指定用户的对话历史。
        
        Args:
            user_id: 用户标识
            conversation_id: 对话ID，为 None 则清除该用户所有对话
        """
        if conversation_id:
            key = self._build_key(user_id, conversation_id)
            self._client.delete(key)
        else:
            # 清除该用户所有对话
            conversations = self.list_conversations(user_id)
            for c in conversations:
                key = self._build_key(user_id, c["id"])
                self._client.delete(key)
            self._client.delete(self._build_conversations_key(user_id))

    def close(self):
        """关闭连接池"""
        try:
            self._pool.disconnect()
        except Exception:
            pass
