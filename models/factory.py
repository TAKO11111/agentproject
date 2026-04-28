from abc import ABC, abstractmethod
from typing import Optional
from langchain_core.embeddings import Embeddings
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_community.embeddings import DashScopeEmbeddings
from langchain_community.chat_models.tongyi import ChatTongyi
from utils.config_get import rag_conf


class BaseModelFactory(ABC):
    _instance = None  # 单例缓存（全局唯一）

    @abstractmethod
    def generator(self) -> Optional[Embeddings | BaseChatModel]:
        pass

    def refresh(self):
        # 刷新模型：下次调用会重新创建实例
        self._instance = None


class ChatModelFactory(BaseModelFactory):
    def generator(self) -> Optional[Embeddings | BaseChatModel]:
        if self._instance is None:
            self._instance = ChatTongyi(model=rag_conf["chat_model_name"],dashscope_api_key=rag_conf["dashscope_api_key"] )
        return self._instance


class EmbeddingsFactory(BaseModelFactory):
    def generator(self) -> Optional[Embeddings | BaseChatModel]:
        if self._instance is None:
            self._instance = DashScopeEmbeddings(model=rag_conf["embedding_model_name"],dashscope_api_key=rag_conf["dashscope_api_key"] )
        return self._instance


# 使用示例（全局只会创建一次）
chat_model = ChatModelFactory().generator()
embed_model = EmbeddingsFactory().generator()