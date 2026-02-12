"""ChromaDB 向量数据库实现"""

import chromadb
from chromadb.config import Settings
from chromadb.utils import embedding_functions
import numpy as np
from typing import List, Optional, Dict, Any
import asyncio
from datetime import datetime
import logging

from .base import VectorDatabase, Document, SearchResult

logger = logging.getLogger(__name__)


class ChromaVectorDB(VectorDatabase):
    """ChromaDB 向量数据库实现"""

    def __init__(
        self,
        persist_directory: str = "data/vector_db/chroma",
        collection_name: str = "conversations"
    ):
        """
        Args:
            persist_directory: 数据持久化目录
            collection_name: 集合名称
        """
        self.persist_directory = persist_directory
        self.collection_name = collection_name
        self._client: Optional[chromadb.Client] = None
        self._collection: Optional[chromadb.Collection] = None

    async def initialize(self):
        """初始化 ChromaDB 客户端"""
        def _init():
            self._client = chromadb.PersistentClient(
                path=self.persist_directory,
                settings=Settings(
                    anonymized_telemetry=False,
                    allow_reset=True
                )
            )

            # 获取或创建集合
            try:
                self._collection = self._client.get_collection(name=self.collection_name)
                logger.info(f"已加载集合: {self.collection_name}")
            except chromadb.errors.NotFoundError:
                # 新版 chromadb 使用 NotFoundError
                self._collection = self._client.create_collection(
                    name=self.collection_name,
                    metadata={"hnsw:space": "cosine"}  # 使用余弦相似度
                )
                logger.info(f"已创建集合: {self.collection_name}")

        await asyncio.to_thread(_init)

    async def add(self, documents: List[Document]) -> List[str]:
        """添加文档到集合"""
        if not self._collection:
            raise RuntimeError("数据库未初始化，请先调用 initialize()")

        ids = [doc.id for doc in documents]
        embeddings = [
            doc.embedding.tolist() if doc.embedding is not None else None
            for doc in documents
        ]
        texts = [doc.content for doc in documents]
        metadatas = [
            {
                **(doc.metadata or {}),
                "conversation_id": doc.conversation_id,
                "timestamp": doc.timestamp or datetime.now().timestamp()
            }
            for doc in documents
        ]

        def _add():
            self._collection.add(
                ids=ids,
                embeddings=embeddings,
                documents=texts,
                metadatas=metadatas
            )

        await asyncio.to_thread(_add)
        logger.debug(f"添加 {len(documents)} 个文档到集合")
        return ids

    async def search(
        self,
        query_embedding: np.ndarray,
        top_k: int = 5,
        filters: Optional[Dict[str, Any]] = None
    ) -> List[SearchResult]:
        """相似度搜索"""
        if not self._collection:
            raise RuntimeError("数据库未初始化，请先调用 initialize()")

        def _query():
            return self._collection.query(
                query_embeddings=[query_embedding.tolist()],
                n_results=top_k,
                where=filters
            )

        result = await asyncio.to_thread(_query)

        search_results = []
        if result["ids"] and result["ids"][0]:
            for i, doc_id in enumerate(result["ids"][0]):
                document = Document(
                    id=doc_id,
                    content=result["documents"][0][i],
                    metadata=result["metadatas"][0][i] if result["metadatas"] else None,
                    conversation_id=result["metadatas"][0][i].get("conversation_id")
                    if result["metadatas"] else None,
                    timestamp=result["metadatas"][0][i].get("timestamp")
                    if result["metadatas"] else None
                )

                # ChromaDB 返回的是距离，需要转换为相似度分数
                distance = result["distances"][0][i] if result.get("distances") else 0
                score = 1 - distance  # 余弦距离转余弦相似度

                search_results.append(SearchResult(document=document, score=score))

        return search_results

    async def delete(self, document_ids: List[str]) -> bool:
        """删除文档"""
        if not self._collection:
            raise RuntimeError("数据库未初始化，请先调用 initialize()")

        def _delete():
            self._collection.delete(ids=document_ids)

        await asyncio.to_thread(_delete)
        logger.debug(f"删除 {len(document_ids)} 个文档")
        return True

    async def update(self, document_id: str, document: Document) -> bool:
        """更新文档"""
        if not self._collection:
            raise RuntimeError("数据库未初始化，请先调用 initialize()")

        def _update():
            self._collection.update(
                ids=[document_id],
                embeddings=[document.embedding.tolist()] if document.embedding is not None else None,
                documents=[document.content],
                metadatas=[{
                    **(document.metadata or {}),
                    "conversation_id": document.conversation_id,
                    "timestamp": document.timestamp or datetime.now().timestamp()
                }]
            )

        await asyncio.to_thread(_update)
        logger.debug(f"更新文档: {document_id}")
        return True

    async def get_by_id(self, document_id: str) -> Optional[Document]:
        """根据 ID 获取文档"""
        if not self._collection:
            raise RuntimeError("数据库未初始化，请先调用 initialize()")

        def _get():
            return self._collection.get(ids=[document_id])

        result = await asyncio.to_thread(_get)

        if result["ids"]:
            return Document(
                id=result["ids"][0],
                content=result["documents"][0] if result["documents"] else "",
                metadata=result["metadatas"][0] if result["metadatas"] else None,
                conversation_id=result["metadatas"][0].get("conversation_id")
                if result["metadatas"] else None,
                timestamp=result["metadatas"][0].get("timestamp")
                if result["metadatas"] else None
            )
        return None

    async def list_by_conversation(self, conversation_id: str) -> List[Document]:
        """列出对话的所有文档"""
        if not self._collection:
            raise RuntimeError("数据库未初始化，请先调用 initialize()")

        def _get():
            return self._collection.get(where={"conversation_id": conversation_id})

        result = await asyncio.to_thread(_get)

        documents = []
        for i, doc_id in enumerate(result["ids"]):
            documents.append(Document(
                id=doc_id,
                content=result["documents"][i] if result["documents"] else "",
                metadata=result["metadatas"][i] if result["metadatas"] else None,
                conversation_id=result["metadatas"][i].get("conversation_id")
                if result["metadatas"] else None,
                timestamp=result["metadatas"][i].get("timestamp")
                if result["metadatas"] else None
            ))

        return documents

    async def close(self):
        """关闭连接"""
        # ChromaDB 不需要显式关闭
        pass
