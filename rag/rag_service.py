"""
总结服务类：用户提问，搜索参考资料，将提问和参考资料提交给模型，让模型总结回复
"""
from langchain_core.output_parsers import StrOutputParser
from rag.vector_store import VectorStoreService
from utils.prompts_load import load_rag_prompt
from langchain_core.prompts import PromptTemplate
from models.factory import chat_model
from langchain_core.documents import Document



class RagSummarizeService(object):
    def __init__(self):
        self.vector_store = VectorStoreService()
        self.retriever = self.vector_store.get_retriever()
        self.prompt_text = load_rag_prompt()
        self.prompt_template = PromptTemplate.from_template(self.prompt_text)
        self.model = chat_model
        self.chain = self._init_chain()

    def _init_chain(self):
        chain = self.prompt_template | self.model | StrOutputParser()
        return chain
    
    def retriever_docs(self, query: str) -> list[Document]:
        return self.retriever.invoke(query)

    def rag_summarize(self, query: str) -> str:
        context_docs = self.retriever_docs(query)

        context = ""
        counter = 0
        for doc in context_docs:
            counter += 1
            context += f"【参考资料{counter}】：参考资料：{doc.page_content} | 参考元数据：{doc.metadata}\n"

        return self.chain.invoke(
            {
                "input": query,
                "context": context,
            }
        )
    
    def get_user_report(self, user_id: str) -> list:
        """获取指定用户的报告"""
        return self.vector_store.get_user_report(user_id)
    
    def save_user_report(self, user_id: str, report_content: str):
        """
        将用户报告保存到向量存储，封装底层 VectorStoreService 的方法。
        """
        return self.vector_store.save_user_report(user_id, report_content)

