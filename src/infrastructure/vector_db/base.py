"""向量数据库抽象基类和数据模型"""

from abc import ABC, abstractmethod
from typing import List, Optional, Dict, Any
from dataclasses import dataclass, field
import numpy as np


@dataclass
class Document:
    """文档数据类"""
    id: str
    content: str
    embedding: Optional[np.ndarray] = None
    metadata: Optional[Dict[str, Any]] = None
    conversation_id: Optional[str] = None
    timestamp: Optional[float] = None


@dataclass
class SearchResult:
    """搜索结果数据类"""
    document: Document
    score: float


class VectorDatabase(ABC):
    """向量数据库抽象基类"""

    @abstractmethod
    async def add(self, documents: List[Document]) -> List[str]:
        """添加文档

        Args:
            documents: 文档列表

        Returns:
            添加的文档 ID 列表
        """
        pass

    @abstractmethod
    async def search(
        self,
        query_embedding: np.ndarray,
        top_k: int = 5,
        filters: Optional[Dict[str, Any]] = None
    ) -> List[SearchResult]:
        """相似度搜索

        Args:
            query_embedding: 查询向量
            top_k: 返回结果数量
            filters: 元数据过滤条件

        Returns:
            搜索结果列表
        """
        pass

    @abstractmethod
    async def delete(self, document_ids: List[str]) -> bool:
        """删除文档

        Args:
            document_ids: 文档 ID 列表

        Returns:
            是否成功
        """
        pass

    @abstractmethod
    async def update(self, document_id: str, document: Document) -> bool:
        """更新文档

        Args:
            document_id: 文档 ID
            document: 新文档内容

        Returns:
            是否成功
        """
        pass

    @abstractmethod
    async def get_by_id(self, document_id: str) -> Optional[Document]:
        """根据 ID 获取文档

        Args:
            document_id: 文档 ID

        Returns:
            文档对象，不存在时返回 None
        """
        pass

    @abstractmethod
    async def list_by_conversation(self, conversation_id: str) -> List[Document]:
        """列出对话的所有文档

        Args:
            conversation_id: 对话 ID

        Returns:
            文档列表
        """
        pass

    @abstractmethod
    async def initialize(self):
        """初始化数据库"""
        pass

    @abstractmethod
    async def close(self):
        """关闭连接"""
        pass
