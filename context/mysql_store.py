"""
MySQL 对话总结存储服务：存储超出 Redis 容量后被精简总结的对话历史。
支持多对话：每条总结关联到具体的 conversation_id。
"""
import json
from typing import Optional
from utils.config_get import context_store_conf


class MySQLSummaryStore(object):
    """MySQL 对话总结持久化存储（支持多对话）"""

    def __init__(self):
        mysql_conf = context_store_conf["mysql"]
        self._table_name = mysql_conf["summary_table"]
        self._conn = None
        self._mysql_conf = mysql_conf
        self._init_connection()
        self._ensure_table()

    def _init_connection(self):
        """初始化 MySQL 连接"""
        try:
            import pymysql
            mysql_conf = self._mysql_conf
            self._conn = pymysql.connect(
                host=mysql_conf["host"],
                port=mysql_conf["port"],
                user=mysql_conf["user"],
                password=mysql_conf["password"],
                database=mysql_conf["database"],
                charset="utf8mb4",
            )
            print("[MySQLSummaryStore] MySQL 连接成功")
        except ImportError:
            print("[MySQLSummaryStore] pymysql 未安装，请执行: pip install pymysql")
            self._conn = None
        except Exception as e:
            print(f"[MySQLSummaryStore] MySQL 连接失败: {e}")
            self._conn = None

    def _ensure_table(self):
        """确保总结表存在，不存在则创建"""
        if not self._conn:
            return
        try:
            create_sql = f"""
            CREATE TABLE IF NOT EXISTS `{self._table_name}` (
                `id` BIGINT AUTO_INCREMENT PRIMARY KEY,
                `user_id` VARCHAR(128) NOT NULL COMMENT '用户标识',
                `conversation_id` VARCHAR(128) NOT NULL DEFAULT 'default' COMMENT '对话ID',
                `summary` TEXT NOT NULL COMMENT '对话精简总结',
                `original_rounds` INT NOT NULL DEFAULT 0 COMMENT '原始对话轮数',
                `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
                INDEX `idx_user_id` (`user_id`),
                INDEX `idx_conv_id` (`conversation_id`),
                INDEX `idx_created_at` (`created_at`)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='对话总结存储表';
            """
            with self._conn.cursor() as cursor:
                cursor.execute(create_sql)
            self._conn.commit()
            print(f"[MySQLSummaryStore] 表 `{self._table_name}` 就绪")
        except Exception as e:
            print(f"[MySQLSummaryStore] 建表失败: {e}")

    def save_summary(self, user_id: str, summary: str, original_rounds: int, conversation_id: str = "default") -> Optional[int]:
        """保存一条对话总结。

        Args:
            user_id: 用户标识
            summary: 精简后的总结文本
            original_rounds: 原始对话轮数
            conversation_id: 对话ID

        Returns:
            Optional[int]: 插入记录的自增 ID，失败返回 None
        """
        if not self._conn:
            print("[MySQLSummaryStore] 数据库未连接，无法保存总结")
            return None
        try:
            insert_sql = f"""
            INSERT INTO `{self._table_name}` (`user_id`, `conversation_id`, `summary`, `original_rounds`)
            VALUES (%s, %s, %s, %s)
            """
            with self._conn.cursor() as cursor:
                cursor.execute(insert_sql, (user_id, conversation_id, summary, original_rounds))
            self._conn.commit()
            last_id = self._conn.insert_id()
            print(f"[MySQLSummaryStore] 用户 {user_id} 对话 {conversation_id} 的总结已保存，ID={last_id}")
            return last_id
        except Exception as e:
            print(f"[MySQLSummaryStore] 保存总结失败: {e}")
            try:
                self._conn.rollback()
            except Exception:
                pass
            # 尝试重连
            self._init_connection()
            return None

    def get_summaries(self, user_id: str, conversation_id: str = None, limit: int = 10) -> list[dict]:
        """获取指定用户的历史总结。

        Args:
            user_id: 用户标识
            conversation_id: 对话ID（可选，为 None 则查询所有对话）
            limit: 返回条数上限

        Returns:
            list[dict]: 总结列表，按时间倒序
        """
        if not self._conn:
            return []
        try:
            if conversation_id:
                select_sql = f"""
                SELECT `id`, `user_id`, `conversation_id`, `summary`, `original_rounds`, `created_at`
                FROM `{self._table_name}`
                WHERE `user_id` = %s AND `conversation_id` = %s
                ORDER BY `created_at` DESC
                LIMIT %s
                """
                params = (user_id, conversation_id, limit)
            else:
                select_sql = f"""
                SELECT `id`, `user_id`, `conversation_id`, `summary`, `original_rounds`, `created_at`
                FROM `{self._table_name}`
                WHERE `user_id` = %s
                ORDER BY `created_at` DESC
                LIMIT %s
                """
                params = (user_id, limit)
            with self._conn.cursor() as cursor:
                cursor.execute(select_sql, params)
                rows = cursor.fetchall()
            results = []
            for row in rows:
                results.append({
                    "id": row[0],
                    "user_id": row[1],
                    "conversation_id": row[2],
                    "summary": row[3],
                    "original_rounds": row[4],
                    "created_at": row[5].isoformat() if hasattr(row[5], "isoformat") else str(row[5]),
                })
            return results
        except Exception as e:
            print(f"[MySQLSummaryStore] 查询总结失败: {e}")
            self._init_connection()
            return []

    def get_all_summaries_as_text(self, user_id: str, conversation_id: str = "default") -> str:
        """获取用户指定对话的所有历史总结，拼接为纯文本（供注入上下文使用）。

        Returns:
            str: 拼接后的历史总结文本
        """
        summaries = self.get_summaries(user_id, conversation_id=conversation_id, limit=50)
        if not summaries:
            return ""
        lines = ["[历史对话总结]"]
        for s in reversed(summaries):  # 按时间正序
            lines.append(f"- {s['summary']}")
        return "\n".join(lines)

    def close(self):
        """关闭数据库连接"""
        if self._conn:
            try:
                self._conn.close()
            except Exception:
                pass
