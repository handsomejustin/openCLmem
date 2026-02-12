"""嵌入服务抽象基类和异常定义"""

from abc import ABC, abstractmethod
from typing import List
import numpy as np


class EmbeddingError(Exception):
    """嵌入服务异常"""
    pass


class EmbeddingProvider(ABC):
    """嵌入服务抽象基类"""

    @property
    @abstractmethod
    def model(self) -> str:
        """获取模型名称"""
        pass

    @abstractmethod
    async def embed(self, text: str) -> np.ndarray:
        """生成单个文本的嵌入向量

        Args:
            text: 输入文本

        Returns:
            嵌入向量 (numpy.ndarray)
        """
        pass

    @abstractmethod
    async def embed_batch(self, texts: List[str], batch_size: int = 32) -> np.ndarray:
        """批量生成嵌入向量

        Args:
            texts: 输入文本列表
            batch_size: 批处理大小

        Returns:
            嵌入向量矩阵 (numpy.ndarray)
        """
        pass

    @abstractmethod
    def get_dimension(self) -> int:
        """获取向量维度

        Returns:
            向量维度数
        """
        pass

    @abstractmethod
    async def health_check(self) -> bool:
        """健康检查

        Returns:
            服务是否可用
        """
        pass
