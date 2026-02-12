"""对话编排器 - 应用层核心服务"""

import logging
import uuid
from typing import List, Optional, Dict, Any
import numpy as np

from ..infrastructure.embeddings import CachedEmbeddingService
from ..infrastructure.vector_db import VectorDatabase, Document
from ..infrastructure.storage.config import AppConfig
from ..domain.models import Conversation, Message, MessageRole, MemoryContext, Memory, MemoryType
from ..domain.services.chunker import ConversationMessageChunker, DocumentChunker

logger = logging.getLogger(__name__)


class ConversationOrchestrator:
    """对话编排器，协调对话存储和检索"""

    def __init__(
        self,
        config: AppConfig,
        embedding_service: CachedEmbeddingService,
        vector_db: VectorDatabase
    ):
        """
        Args:
            config: 应用配置
            embedding_service: 嵌入服务
            vector_db: 向量数据库
        """
        self.config = config
        self.embedding_service = embedding_service
        self.vector_db = vector_db
        self.chunker = ConversationMessageChunker(
            DocumentChunker(
                chunk_size=config.chunking.chunk_size,
                chunk_overlap=config.chunking.chunk_overlap,
                separator=config.chunking.separator
            )
        )

    async def initialize(self):
        """初始化编排器"""
        await self.vector_db.initialize()
        logger.info("对话编排器初始化完成")

    async def store_conversation(
        self,
        conversation_id: str,
        messages: List[Dict[str, str]]
    ) -> bool:
        """存储对话记忆

        Args:
            conversation_id: 对话 ID
            messages: 消息列表，格式为 [{"role": "user", "content": "..."}, ...]

        Returns:
            是否成功
        """
        try:
            # 转换为领域模型
            message_objects = []
            for msg in messages:
                msg_obj = Message(
                    id=str(uuid.uuid4()),
                    role=MessageRole(msg.get("role", "user")),
                    content=msg.get("content", "")
                )
                message_objects.append(msg_obj)

            # 切分消息
            chunks = self.chunker.chunk_conversation(
                messages,
                conversation_id
            )

            # 生成嵌入并创建文档
            documents = []
            for chunk in chunks:
                chunk_text = chunk.content
                embedding = await self.embedding_service.embed(chunk_text)

                doc = Document(
                    id=str(uuid.uuid4()),
                    content=chunk_text,
                    embedding=embedding.tolist(),
                    conversation_id=conversation_id,
                    metadata=chunk.metadata or {}
                )
                documents.append(doc)

            # 存储到向量数据库
            await self.vector_db.add([
                Document(
                    id=doc.id,
                    content=doc.content,
                    embedding=np.array(doc.embedding),
                    conversation_id=doc.conversation_id,
                    metadata=doc.metadata
                )
                for doc in documents
            ])

            logger.info(f"已存储对话 {conversation_id}，共 {len(documents)} 个文档块")
            return True

        except Exception as e:
            logger.error(f"存储对话失败: {e}")
            return False

    async def retrieve_memory(
        self,
        query: str,
        conversation_id: Optional[str] = None,
        top_k: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """检索相关记忆

        Args:
            query: 查询文本
            conversation_id: 可选的对话 ID 过滤
            top_k: 返回结果数量

        Returns:
            检索结果列表
        """
        try:
            top_k = top_k or self.config.retrieval.top_k

            # 生成查询嵌入
            query_embedding = await self.embedding_service.embed(query)

            # 构建过滤条件
            filters = {"conversation_id": conversation_id} if conversation_id else None

            # 执行搜索
            search_results = await self.vector_db.search(
                query_embedding=query_embedding,
                top_k=top_k,
                filters=filters
            )

            # 过滤低分结果
            filtered_results = [
                r for r in search_results
                if r.score >= self.config.retrieval.score_threshold
            ]

            # 转换为返回格式
            results = []
            for result in filtered_results:
                results.append({
                    "content": result.document.content,
                    "score": result.score,
                    "conversation_id": result.document.conversation_id,
                    "metadata": result.document.metadata
                })

            logger.info(f"检索到 {len(results)} 条相关记忆")
            return results

        except Exception as e:
            logger.error(f"检索记忆失败: {e}")
            return []

    async def get_memory_context(
        self,
        query: str,
        conversation_id: Optional[str] = None,
        max_length: int = 2000
    ) -> str:
        """获取记忆上下文（格式化为文本）

        Args:
            query: 查询文本
            conversation_id: 可选的对话 ID
            max_length: 最大上下文长度

        Returns:
            格式化的上下文文本
        """
        results = await self.retrieve_memory(query, conversation_id)

        context_parts = ["# 相关记忆\n"]
        current_length = len(context_parts[0])

        for result in results:
            memory_text = f"- [{result['score']:.2f}] {result['content']}\n"
            if current_length + len(memory_text) > max_length:
                context_parts.append("\n... (部分记忆已省略)")
                break
            context_parts.append(memory_text)
            current_length += len(memory_text)

        return "".join(context_parts)

    async def delete_conversation(self, conversation_id: str) -> bool:
        """删除对话的所有记忆

        Args:
            conversation_id: 对话 ID

        Returns:
            是否成功
        """
        try:
            # 获取对话的所有文档
            documents = await self.vector_db.list_by_conversation(conversation_id)

            # 删除文档
            document_ids = [doc.id for doc in documents]
            await self.vector_db.delete(document_ids)

            logger.info(f"已删除对话 {conversation_id} 的所有记忆")
            return True

        except Exception as e:
            logger.error(f"删除对话失败: {e}")
            return False

    async def get_conversation_summary(
        self,
        conversation_id: str
    ) -> Dict[str, Any]:
        """获取对话摘要信息

        Args:
            conversation_id: 对话 ID

        Returns:
            摘要信息字典
        """
        try:
            documents = await self.vector_db.list_by_conversation(conversation_id)

            # 统计信息
            total_chunks = len(documents)
            total_chars = sum(len(doc.content) for doc in documents)

            # 提取用户和助手消息数量
            user_messages = sum(
                1 for doc in documents
                if doc.metadata and doc.metadata.get("role") == "user"
            )
            assistant_messages = sum(
                1 for doc in documents
                if doc.metadata and doc.metadata.get("role") == "assistant"
            )

            return {
                "conversation_id": conversation_id,
                "total_chunks": total_chunks,
                "total_characters": total_chars,
                "user_messages": user_messages,
                "assistant_messages": assistant_messages
            }

        except Exception as e:
            logger.error(f"获取对话摘要失败: {e}")
            return {}

    async def close(self):
        """关闭编排器"""
        await self.embedding_service.close()
        await self.vector_db.close()
        logger.info("对话编排器已关闭")
