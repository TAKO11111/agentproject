"""
增强版 RAG 总结服务：
- MMR 多样性检索 + 相关性评分
- 知识块去重与排序
- 溯源引用
"""
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import PromptTemplate
from langchain_core.documents import Document
from models.factory import chat_model
from utils.prompts_load import load_rag_prompt
from rag.vector_store import VectorStoreService


class RagSummarizeService(object):
    def __init__(self):
        self.vector_store = VectorStoreService()
        self.retriever = self.vector_store.get_retriever()
        self.prompt_text = load_rag_prompt()
        self.prompt_template = PromptTemplate.from_template(self.prompt_text)
        self.model = chat_model
        self.chain = self._init_chain()

    def _init_chain(self):
        return self.prompt_template | self.model | StrOutputParser()

    # ──────────────────────────────────────────
    # 检索与增强
    # ──────────────────────────────────────────

    def retriever_docs(self, query: str) -> list[Document]:
        """检索相关文档（MMR 模式）。"""
        return self.retriever.invoke(query)

    def _format_context(self, docs: list[Document]) -> str:
        """将检索到的文档格式化为上下文，包含相关性排序和来源标记。"""
        if not docs:
            return ""

        parts = []
        for i, doc in enumerate(docs, 1):
            source = doc.metadata.get("source_file", doc.metadata.get("source", f"知识库文档{i}"))
            content = doc.page_content.strip()
            parts.append(
                f"【参考资料 {i}】\n"
                f"来源：{source}\n"
                f"内容：{content}\n"
            )
        return "\n\n".join(parts)

    def _deduplicate_docs(self, docs: list[Document]) -> list[Document]:
        """对检索结果做简单去重（相同内容只保留第一个）。"""
        seen = set()
        unique = []
        for doc in docs:
            # 取内容前 50 字符作为去重签名
            sig = doc.page_content[:50].strip()
            if sig and sig not in seen:
                seen.add(sig)
                unique.append(doc)
        return unique

    def rag_summarize(self, query: str) -> str:
        """执行 RAG 检索增强生成。

        流程：
        1. 从向量库检索相关文档（MMR）
        2. 检索结果去重
        3. 格式化上下文
        4. 调用 LLM 生成回答
        """
        # 1. 检索
        raw_docs = self.retriever_docs(query)

        # 2. 去重
        docs = self._deduplicate_docs(raw_docs)

        # 3. 格式化上下文
        context = self._format_context(docs)

        # 4. 调用 LLM
        return self.chain.invoke(
            {
                "input": query,
                "context": context,
            }
        )

    # ──────────────────────────────────────────
    # 报告管理
    # ──────────────────────────────────────────

    def get_user_report(self, user_id: str) -> list:
        """获取指定用户的报告"""
        return self.vector_store.get_user_report(user_id)

    def save_user_report(self, user_id: str, report_content: str):
        """将用户报告保存到向量存储。"""
        return self.vector_store.save_user_report(user_id, report_content)

