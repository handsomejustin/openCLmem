"""
应用层 - 检索和索引服务

实现对话记忆的检索和索引功能。
"""

import logging
from datetime import datetime
from typing import List, Optional, Dict, Any
from dataclasses import dataclass

import numpy as np
from src.infrastructure.vector_db.base import Document

logger = logging.getLogger(__name__)


@dataclass
class RetrievalResult:
    """检索结果"""
    content: str
    score: float
    metadata: Optional[Dict[str, Any]] = None
    conversation_id: Optional[str] = None


class RetrievalService:
    """检索服务"""

    def __init__(
        self,
        vector_db=None,
        embedding_service=None,
        chunker=None
    ):
        """
        初始化检索服务

        Args:
            vector_db: 向量数据库实例
            embedding_service: 嵌入服务实例
            chunker: 文档切片器
        """
        self.vector_db = vector_db
        self.embedding_service = embedding_service
        self.chunker = chunker

    async def retrieve(
        self,
        query: str,
        conversation_id: Optional[str] = None,
        top_k: int = 5,
        score_threshold: float = 0.5
    ) -> List[Dict[str, Any]]:
        """
        检索相关记忆

        Args:
            query: 查询文本
            conversation_id: 对话 ID（可选）
            top_k: 返回的最大结果数
            score_threshold: 相似度阈值

        Returns:
            检索结果列表
        """
        if not self.vector_db or not self.embedding_service:
            logger.warning("向量数据库或嵌入服务未配置")
            return []

        try:
            # 生成查询嵌入
            query_embedding = await self.embedding_service.embed(query)

            # 构建过滤条件
            filters = {}
            if conversation_id:
                filters["conversation_id"] = conversation_id

            # 执行搜索
            search_results = await self.vector_db.search(
                query_embedding=query_embedding,
                top_k=top_k * 2,  # 获取更多结果用于重排序
                filters=filters if filters else None
            )

            # 过滤和格式化结果
            results = []
            for result in search_results:
                if result.score >= score_threshold:
                    results.append({
                        "content": result.document.content,
                        "score": result.score,
                        "metadata": result.document.metadata,
                        "conversation_id": result.document.conversation_id
                    })

                if len(results) >= top_k:
                    break

            logger.debug(f"检索到 {len(results)} 条结果")
            return results

        except Exception as e:
            logger.error(f"检索失败: {e}", exc_info=True)
            return []

    async def retrieve_with_global(
        self,
        query: str,
        conversation_id: Optional[str] = None,
        top_k: int = 5,
        score_threshold: float = 0.5
    ) -> List[Dict[str, Any]]:
        """
        检索相关记忆（包含全局记忆）

        同时检索当前对话记忆和全局记忆，并合并结果。

        Args:
            query: 查询文本
            conversation_id: 对话 ID（可选）
            top_k: 返回的最大结果数
            score_threshold: 相似度阈值

        Returns:
            检索结果列表
        """
        if not self.vector_db or not self.embedding_service:
            logger.warning("向量数据库或嵌入服务未配置")
            return []

        try:
            # 生成查询嵌入
            query_embedding = await self.embedding_service.embed(query)

            # 执行两次搜索：当前对话和全局记忆
            results = []

            # 1. 搜索当前对话的记忆
            if conversation_id:
                conversation_results = await self.vector_db.search(
                    query_embedding=query_embedding,
                    top_k=top_k,
                    filters={"conversation_id": conversation_id}
                )
                results.extend(conversation_results)

            # 2. 搜索全局记忆（不限制 conversation_id）
            global_results = await self.vector_db.search(
                query_embedding=query_embedding,
                top_k=top_k * 2,  # 获取更多全局记忆
                filters={"is_global": True}
            )
            results.extend(global_results)

            # 按相似度排序
            results.sort(key=lambda r: r.score, reverse=True)

            # 过滤和格式化结果
            formatted_results = []
            seen = set()  # 去重

            for result in results:
                # 过滤低相似度结果
                if result.score < score_threshold:
                    continue

                # 去重（基于内容）
                content_key = result.document.content[:100]
                if content_key in seen:
                    continue
                seen.add(content_key)

                formatted_results.append({
                    "content": result.document.content,
                    "score": result.score,
                    "metadata": result.document.metadata,
                    "conversation_id": result.document.conversation_id,
                    "source": result.document.metadata.get("source", "unknown")
                })

                if len(formatted_results) >= top_k:
                    break

            # 记录来源统计
            from_conversation = sum(1 for r in formatted_results if r["source"] == "conversation")
            from_global = sum(1 for r in formatted_results if r["source"] == "global")
            logger.debug(
                f"检索到 {len(formatted_results)} 条结果 "
                f"(对话: {from_conversation}, 全局: {from_global})"
            )

            return formatted_results

        except Exception as e:
            logger.error(f"检索失败: {e}", exc_info=True)
            return []


class IndexingService:
    """索引服务"""

    def __init__(
        self,
        vector_db=None,
        embedding_service=None,
        chunker=None
    ):
        """
        初始化索引服务

        Args:
            vector_db: 向量数据库实例
            embedding_service: 嵌入服务实例
            chunker: 文档切片器
        """
        self.vector_db = vector_db
        self.embedding_service = embedding_service
        self.chunker = chunker

    async def index_conversation(
        self,
        documents: List[Dict[str, Any]]
    ) -> bool:
        """
        索引对话记忆

        Args:
            documents: 文档列表

        Returns:
            是否成功
        """
        if not self.vector_db or not self.embedding_service:
            logger.warning("向量数据库或嵌入服务未配置")
            return False

        try:
            docs_to_add = []

            for doc_data in documents:
                conversation_id = doc_data.get("conversation_id", "")
                user_message = doc_data.get("user_message", "")
                agent_response = doc_data.get("agent_response", "")
                is_global = doc_data.get("is_global", False)

                # 组合内容
                content = f"用户: {user_message}\n助手: {agent_response}"

                # 生成嵌入
                embedding = await self.embedding_service.embed(content)

                # 创建文档元数据
                doc_metadata = {
                    **doc_data.get("metadata", {}),
                    "user_message": user_message,
                    "agent_response": agent_response,
                    "is_global": is_global
                }

                # 为全局记忆添加特殊标记
                if is_global:
                    doc_metadata["source"] = "global"
                    logger.info(f"[IndexingService] 索引全局记忆: {conversation_id}")
                else:
                    doc_metadata["source"] = "conversation"

                # 创建文档
                doc = Document(
                    id=f"{conversation_id}_{datetime.now().timestamp()}",
                    content=content,
                    embedding=embedding,
                    metadata=doc_metadata,
                    conversation_id=conversation_id,
                    timestamp=datetime.now().timestamp()
                )

                docs_to_add.append(doc)

            # 批量添加到向量数据库
            if docs_to_add:
                await self.vector_db.add(docs_to_add)
                logger.info(f"已索引 {len(docs_to_add)} 条对话记忆")
                return True

            return False

        except Exception as e:
            logger.error(f"索引失败: {e}", exc_info=True)
            return False

    async def index_message(
        self,
        conversation_id: str,
        user_message: str,
        agent_response: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> bool:
        """
        索引单条消息

        Args:
            conversation_id: 对话 ID
            user_message: 用户消息
            agent_response: 模型回复
            metadata: 额外元数据

        Returns:
            是否成功
        """
        return await self.index_conversation([{
            "conversation_id": conversation_id,
            "user_message": user_message,
            "agent_response": agent_response,
            "metadata": metadata or {}
        }])

    async def delete_conversation(self, conversation_id: str) -> bool:
        """
        删除对话记忆

        Args:
            conversation_id: 对话 ID

        Returns:
            是否成功
        """
        if not self.vector_db:
            return False

        try:
            # 获取对话的所有文档
            docs = await self.vector_db.list_by_conversation(conversation_id)
            doc_ids = [doc.id for doc in docs]

            if doc_ids:
                await self.vector_db.delete(doc_ids)
                logger.info(f"已删除对话 {conversation_id} 的 {len(doc_ids)} 条记忆")
                return True

            return False

        except Exception as e:
            logger.error(f"删除对话记忆失败: {e}", exc_info=True)
            return False
