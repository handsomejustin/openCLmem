"""Ollama 嵌入服务实现"""

import aiohttp
from typing import List, Optional
import numpy as np
import logging

from .base import EmbeddingProvider, EmbeddingError

logger = logging.getLogger(__name__)


class OllamaEmbedding(EmbeddingProvider):
    """Ollama 嵌入服务实现"""

    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        model: str = "nomic-embed-text",
        timeout: int = 30
    ):
        """
        Args:
            base_url: Ollama API 基础 URL
            model: 嵌入模型名称
            timeout: 请求超时时间（秒）
        """
        self.base_url = base_url.rstrip("/")
        self._model = model
        self.timeout = timeout
        self._dimension: Optional[int] = None
        self._session: Optional[aiohttp.ClientSession] = None

    @property
    def model(self) -> str:
        return self._model

    async def _get_session(self) -> aiohttp.ClientSession:
        """获取或创建 HTTP 会话"""
        if self._session is None or self._session.closed:
            timeout = aiohttp.ClientTimeout(total=self.timeout)
            self._session = aiohttp.ClientSession(timeout=timeout)
        return self._session

    async def embed(self, text: str) -> np.ndarray:
        """生成单个文本的嵌入向量"""
        embeddings = await self.embed_batch([text])
        return embeddings[0]

    async def embed_batch(
        self,
        texts: List[str],
        batch_size: int = 32
    ) -> np.ndarray:
        """批量生成嵌入向量，自动分批处理"""
        all_embeddings = []

        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            batch_embeddings = await self._embed_batch_impl(batch)
            all_embeddings.append(batch_embeddings)

        if not all_embeddings:
            return np.array([])

        return np.vstack(all_embeddings)

    async def _embed_batch_impl(self, texts: List[str]) -> np.ndarray:
        """实际执行批量嵌入的内部方法"""
        session = await self._get_session()

        # Ollama API: 单个输入用 "input"，多个输入用 "input" 数组
        # 根据输入数量选择正确的格式
        if len(texts) == 1:
            payload = {
                "model": self._model,
                "input": texts[0]
            }
        else:
            payload = {
                "model": self._model,
                "input": texts
            }

        url = f"{self.base_url}/api/embed"
        headers = {"Content-Type": "application/json; charset=utf-8"}

        try:
            async with session.post(url, json=payload, headers=headers) as response:
                if response.status != 200:
                    error_text = await response.text()
                    raise EmbeddingError(
                        f"Ollama API 返回错误状态 {response.status}: {error_text}"
                    )

                data = await response.json()

                # 缓存向量维度
                if self._dimension is None and data.get("embeddings"):
                    self._dimension = len(data["embeddings"][0])

                return np.array(data["embeddings"])

        except aiohttp.ClientError as e:
            logger.error(f"Ollama API 调用失败: {e}")
            raise EmbeddingError(f"Ollama API 调用失败: {e}") from e

    def get_dimension(self) -> int:
        """获取向量维度"""
        if self._dimension is None:
            # 默认 nomic-embed-text 的维度
            return 768
        return self._dimension

    async def health_check(self) -> bool:
        """健康检查"""
        try:
            session = await self._get_session()
            url = f"{self.base_url}/api/tags"
            async with session.get(url) as response:
                return response.status == 200
        except Exception as e:
            logger.warning(f"Ollama 健康检查失败: {e}")
            return False

    async def close(self):
        """关闭会话"""
        if self._session and not self._session.closed:
            await self._session.close()
            self._session = None
