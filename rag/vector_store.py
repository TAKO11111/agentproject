from langchain_chroma import Chroma
from utils.config_get import chroma_conf
from utils.path_tool import get_absolute_path
from utils.filedata_get import txt_loader,pdf_loader,listdir_with_allowed_type, get_file_md5_hex
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_core.vectorstores import VectorStoreRetriever
import os
from langchain_core.documents import Document
from models.factory import embed_model
class VectorStoreService:
    def __init__(self):
        self.vector_store = Chroma(
            collection_name=chroma_conf["collection_name"],
            persist_directory=get_absolute_path(chroma_conf["persist_directory"]),
            embedding_function=embed_model)
        self.spliter = RecursiveCharacterTextSplitter(
            chunk_size=chroma_conf["chunk_size"],
            chunk_overlap=chroma_conf["chunk_overlap"],
            separators=chroma_conf["separators"],
            length_function=len)

    def get_retriever(self) -> VectorStoreRetriever:
        """获取向量库的检索器"""
        return self.vector_store.as_retriever(
            search_kwargs={"k": chroma_conf["k"]}
        )

    def load_document(self):
        def check_md5_hex(md5_for_check: str) -> bool:
            """
            检查文件的MD5是否已经处理过
            :param md5_for_check: 要检查的文件MD5值
            :return: True: 已处理过；False: 未处理过
            """
            md5_file_path = get_absolute_path(chroma_conf["md5_hex_store"])
            # 2. 检查MD5记录文件是否存在，不存在则创建
            if not os.path.exists(md5_file_path):
                # 创建空文件
                open(md5_file_path, "w", encoding="utf-8").close()
                return False  # MD5没处理过

            # 3. 读取MD5记录文件，逐行检查是否已存在
            with open(md5_file_path, "r", encoding="utf-8") as f:
                for line in f.readlines():
                    line = line.strip()
                    if line == md5_for_check:
                        return True
            return False
        def save_md5_hex(md5_for_check: str):
   
            with open(get_absolute_path(chroma_conf["md5_hex_store"]), "a", encoding="utf-8") as f:
                f.write(md5_for_check + "\n")


        def get_file_documents(read_path: str):
            """根据文件后缀，调用对应的加载器读取文件"""
            if read_path.endswith(".txt"):
                return txt_loader(read_path)
            if read_path.endswith(".pdf"):
                return pdf_loader(read_path)
            return []
        
        # 遍历文件夹，获取所有允许的文件路径
        allowed_files_path: list[str] = listdir_with_allowed_type(
            get_absolute_path(chroma_conf["data_path"]),
            tuple(chroma_conf["allow_knowledge_file_type"]),
        )

        # 遍历文件，做MD5去重并准备加载
        for path in allowed_files_path:
            # 获取文件的MD5值
            md5_hex = get_file_md5_hex(path)

            if check_md5_hex(md5_hex):
                print(f"[文件去重] 文件 {path} 已处理过，跳过")
                continue
            try:
                documents: list[Document] = get_file_documents(path)

                # 添加调试输出
                print(f"[调试] 文件 {path} 加载了 {len(documents)} 个文档")
                if len(documents) > 0:
                    print(f"[调试] 第一个文档内容长度: {len(documents[0].page_content)}, 内容预览: '{documents[0].page_content[:100]}'")

                if not documents or all(not doc.page_content.strip() for doc in documents):
                    print(f"[加载知识库] {path} 内没有有效文本内容，跳过")
                    continue

                split_document: list[Document] = self.spliter.split_documents(documents)

                
                # 检查分片后文档的内容
                
                # 优化检查逻辑，确保过滤掉只包含空白字符和BOM等特殊字符的文档
                valid_split_documents = []
                for doc in split_document:
                    # 移除常见的无意义字符，包括BOM、零宽空格等
                    cleaned_content = doc.page_content.replace('\ufeff', '').strip()
                    if cleaned_content:  # 如果清理后内容不为空，则添加到有效文档中
                        valid_split_documents.append(Document(page_content=cleaned_content, metadata=doc.metadata))
                
                if not valid_split_documents:
                    print(f"[加载知识库] {path} 分片后没有有效文本内容，跳过")
                    continue

                # 将内容存入向量库（只存有效的文档）
                added_count = len(valid_split_documents)
                self.vector_store.add_documents(valid_split_documents)

                # 记录这个已经处理好的文件的md5，避免下次重复加载
                save_md5_hex(md5_hex)

                print(f"[加载知识库] {path} 内容加载成功，共添加 {added_count} 个文档片段")

            except Exception as e:
                print(f"[加载知识库] {path} 加载失败: {str(e)}")
                continue

    def save_user_report(self, user_id: str, report_content: str):
        """
        保存用户报告到向量数据库
        """
        import time
        import hashlib
        
        # 生成唯一的文档ID，结合用户ID、时间戳和内容哈希
        timestamp = str(time.time())
        content_hash = hashlib.md5(report_content.encode()).hexdigest()[:8]
        unique_id = f"user_report_{user_id}_{timestamp}_{content_hash}"
        
        # 添加文档到集合中
        self.vector_store.add_texts(
            texts=[report_content],
            metadatas=[{"user_id": user_id, "type": "user_report", "timestamp": timestamp}],
            ids=[unique_id]
        )
    
    def get_user_report(self, user_id: str) -> list:
        """
        根据用户ID从向量数据库中获取用户报告
        """
        # 使用向量数据库的相似性搜索功能，通过metadata过滤用户报告
        try:
            # 查询带有特定用户ID的文档（部分 Chroma 实现要求 where 只有一个操作符）
            results = self.vector_store.get(where={"user_id": user_id})
            documents = results.get('documents', [])
            metadatas = results.get('metadatas', [])
            reports = []
            # 有些实现返回 documents 与 metadatas 为并行列表，按索引过滤 type
            for doc, meta in zip(documents, metadatas):
                try:
                    if meta and meta.get('type') == 'user_report':
                        reports.append(doc)
                except Exception:
                    # 防御性：如果 meta 不是 dict 或缺失，则跳过
                    continue
            return reports
        except Exception as e:
            print(f"获取用户报告时发生错误: {str(e)}")
            return []
