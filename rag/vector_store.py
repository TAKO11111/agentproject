import hashlib
import time
from typing import Optional
from langchain_chroma import Chroma
from utils.config_get import chroma_conf
from utils.path_tool import get_absolute_path
from utils.filedata_get import txt_loader, pdf_loader, listdir_with_allowed_type, get_file_md5_hex
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_core.vectorstores import VectorStoreRetriever
import os
from langchain_core.documents import Document
from models.factory import embed_model
from rag.validator import validate_medical_content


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

    # ──────────────────────────────────────────
    # 内容哈希去重
    # ──────────────────────────────────────────

    def _compute_chunk_hash(self, text: str) -> str:
        """计算文本块的 SHA256 哈希（用于内容级去重）。"""
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    def _get_existing_hashes(self) -> set:
        """获取向量库中所有已存储的内容哈希。"""
        try:
            all_data = self.vector_store.get()
            metadatas = all_data.get("metadatas", []) or []
            hashes = set()
            for meta in metadatas:
                if meta and "content_hash" in meta:
                    hashes.add(meta["content_hash"])
            return hashes
        except Exception as e:
            print(f"[去重] 获取已有哈希失败: {e}")
            return set()

    def _deduplicate_chunks(self, chunks: list[Document]) -> list[Document]:
        """内容级去重：移除与知识库中已存在的相同文本块。

        Args:
            chunks: 待添加的文档块列表

        Returns:
            list[Document]: 去重后的文档块
        """
        existing_hashes = self._get_existing_hashes()
        unique_chunks = []
        skipped = 0

        for doc in chunks:
            chunk_hash = self._compute_chunk_hash(doc.page_content)
            if chunk_hash in existing_hashes:
                skipped += 1
                continue
            # 在 metadata 中记录内容哈希
            doc.metadata["content_hash"] = chunk_hash
            existing_hashes.add(chunk_hash)
            unique_chunks.append(doc)

        if skipped > 0:
            print(f"[去重] 跳过 {skipped} 个已存在的重复内容块")
        return unique_chunks

    # ──────────────────────────────────────────
    # 检索器
    # ──────────────────────────────────────────

    def get_retriever(self) -> VectorStoreRetriever:
        """获取向量库的检索器（MMR 模式，提高结果多样性）。"""
        return self.vector_store.as_retriever(
            search_type="mmr",
            search_kwargs={
                "k": chroma_conf.get("k", 5),
                "fetch_k": chroma_conf.get("fetch_k", 20),
                "lambda_mult": chroma_conf.get("lambda_mult", 0.7),
            }
        )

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

                # 内容级去重
                deduped_docs = self._deduplicate_chunks(valid_split_documents)

                if not deduped_docs:
                    print(f"[加载知识库] {path} 所有内容均已存在，跳过")
                    save_md5_hex(md5_hex)
                    continue

                # 将内容存入向量库（只存有效的文档）
                added_count = len(deduped_docs)
                self.vector_store.add_documents(deduped_docs)

                # 记录这个已经处理好的文件的md5，避免下次重复加载
                save_md5_hex(md5_hex)

                print(f"[加载知识库] {path} 内容加载成功，共添加 {added_count} 个文档片段（去重跳过 {len(valid_split_documents) - added_count} 个）")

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

    # ──────────────────────────────────────────
    # 用户上传文件管理
    # ──────────────────────────────────────────

    def upload_user_file(
        self,
        file_path: str,
        user_id: str = "default",
        enable_medical_check: bool = True,
        use_llm_validation: bool = False,
    ) -> dict:
        """上传用户文件到知识库（单文件），集成医疗校验和内容去重。

        Args:
            file_path: 文件绝对路径
            user_id: 上传用户标识
            enable_medical_check: 是否启用医疗内容校验
            use_llm_validation: 是否启用 LLM 二次验证

        Returns:
            dict: {"success": bool, "message": str, "chunks": int}
        """
        import os

        # 1. 获取文件MD5
        md5_hex = get_file_md5_hex(file_path)
        if not md5_hex:
            return {"success": False, "message": "无法计算文件MD5", "chunks": 0}

        # 2. 检查MD5是否已存在（文件级去重）
        md5_file_path = get_absolute_path(chroma_conf["md5_hex_store"])
        if os.path.exists(md5_file_path):
            with open(md5_file_path, "r", encoding="utf-8") as f:
                for line in f:
                    if line.strip() == md5_hex:
                        return {"success": False, "message": "该文件已存在于知识库中，无需重复上传", "chunks": 0}

        # 3. 读取文件
        filename = os.path.basename(file_path)
        file_ext = os.path.splitext(file_path)[1].lower()
        if file_ext == ".txt":
            documents = txt_loader(file_path)
        elif file_ext == ".pdf":
            documents = pdf_loader(file_path)
        else:
            return {"success": False, "message": f"不支持的文件类型: {file_ext}", "chunks": 0}

        if not documents:
            return {"success": False, "message": "文件内容为空或无法读取", "chunks": 0}

        # 4. 医疗内容校验
        if enable_medical_check:
            # 合并全文用于校验
            full_text = "\n".join([doc.page_content for doc in documents])
            validation = validate_medical_content(
                full_text,
                filename=filename,
                use_llm=use_llm_validation,
            )
            if not validation["is_medical"]:
                return {
                    "success": False,
                    "message": (
                        f"文件「{filename}」未通过医疗内容校验。"
                        f"原因：{validation['reason']}。"
                        f"请上传与医疗健康相关的文档（如健康常识、药品说明、疾病护理等）。"
                    ),
                    "chunks": 0,
                    "validation": validation,
                }

        # 5. 分片
        split_docs = self.spliter.split_documents(documents)
        valid_docs = []
        for doc in split_docs:
            cleaned = doc.page_content.replace('\ufeff', '').strip()
            if cleaned:
                valid_docs.append(Document(
                    page_content=cleaned,
                    metadata={
                        **doc.metadata,
                        "upload_user": user_id,
                        "upload_time": time.time(),
                        "source_file": filename,
                    }
                ))

        if not valid_docs:
            return {"success": False, "message": "分片后无有效文本内容", "chunks": 0}

        # 6. 内容级去重（消除与现有知识库重复的文本块）
        deduped_docs = self._deduplicate_chunks(valid_docs)

        if not deduped_docs:
            # 所有内容块都已存在，但仍记录MD5防止重复上传
            os.makedirs(os.path.dirname(md5_file_path), exist_ok=True)
            with open(md5_file_path, "a", encoding="utf-8") as f:
                f.write(md5_hex + "\n")
            return {
                "success": True,
                "message": f"文件「{filename}」的所有内容已存在于知识库中，无需重复添加",
                "chunks": 0,
            }

        # 7. 存入向量库
        self.vector_store.add_documents(deduped_docs)

        # 8. 记录MD5
        os.makedirs(os.path.dirname(md5_file_path), exist_ok=True)
        with open(md5_file_path, "a", encoding="utf-8") as f:
            f.write(md5_hex + "\n")

        return {
            "success": True,
            "message": (
                f"文件「{filename}」上传成功，"
                f"已添加 {len(deduped_docs)} 个知识片段"
                f'{"（" + str(len(valid_docs) - len(deduped_docs)) + " 个重复片段已跳过）" if len(deduped_docs) < len(valid_docs) else ""}'
            ),
            "chunks": len(deduped_docs),
            "total_chunks": len(valid_docs),
        }

    def list_uploaded_files(self, md5_path: str = None) -> list[dict]:
        """列出已上传到知识库的文件记录。

        Returns:
            list[dict]: 文件信息列表
        """
        import os
        md5_path = md5_path or get_absolute_path(chroma_conf["md5_hex_store"])
        files = []
        if not os.path.exists(md5_path):
            return files
        with open(md5_path, "r", encoding="utf-8") as f:
            for line in f:
                md5 = line.strip()
                if md5:
                    files.append({
                        "md5": md5,
                        "id": md5[:12],
                        "filename": f"doc_{md5[:12]}",
                    })
        return files

    # ──────────────────────────────────────────
    # 知识库维护
    # ──────────────────────────────────────────

    def get_collection_stats(self) -> dict:
        """获取向量库统计信息。"""
        try:
            all_data = self.vector_store.get()
            doc_count = len(all_data.get("ids", []))
            return {
                "total_chunks": doc_count,
                "collection_name": chroma_conf["collection_name"],
            }
        except Exception as e:
            return {"total_chunks": 0, "error": str(e)}

    def clean_duplicates(self, dry_run: bool = True) -> dict:
        """清理向量库中的近似重复内容。

        基于内容哈希精确去重，清理 content_hash 相同的文档块。

        Args:
            dry_run: 如果为 True，仅报告不执行删除

        Returns:
            dict: 清理统计信息
        """
        try:
            all_data = self.vector_store.get()
            ids = all_data.get("ids", []) or []
            metadatas = all_data.get("metadatas", []) or []
            documents = all_data.get("documents", []) or []

            seen_hashes = {}  # hash -> id
            duplicate_ids = []

            for i, doc_id in enumerate(ids):
                meta = metadatas[i] if i < len(metadatas) else {}
                content_hash = meta.get("content_hash") if meta else None

                if not content_hash and i < len(documents):
                    # 没有 content_hash 的文档，按内容计算
                    content_hash = self._compute_chunk_hash(documents[i])
                    # 补充 metadata
                    if meta and content_hash:
                        all_data["metadatas"][i]["content_hash"] = content_hash

                if content_hash:
                    if content_hash in seen_hashes:
                        duplicate_ids.append(doc_id)
                    else:
                        seen_hashes[content_hash] = doc_id

            result = {
                "total_docs": len(ids),
                "duplicate_found": len(duplicate_ids),
                "dry_run": dry_run,
            }

            if not dry_run and duplicate_ids:
                # 批量删除重复文档
                self.vector_store.delete(ids=duplicate_ids)
                result["deleted"] = len(duplicate_ids)
                print(f"[知识库清理] 已删除 {len(duplicate_ids)} 个重复文档块")

            return result
        except Exception as e:
            print(f"[知识库清理] 失败: {e}")
            return {"error": str(e)}
