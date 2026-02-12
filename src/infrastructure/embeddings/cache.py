"""嵌入向量缓存实现"""

import hashlib
import pickle
from pathlib import Path
from typing import Dict, Optional
import numpy as np
import logging

from .base import EmbeddingProvider

logger = logging.getLogger(__name__)


class EmbeddingCache:
    """嵌入向量缓存，避免重复计算"""

    def __init__(self, cache_dir: str = "data/cache/embeddings"):
        """
        Args:
            cache_dir: 缓存目录路径
        """
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._memory_cache: Dict[str, np.ndarray] = {}

    def _get_cache_key(self, text: str, model: str) -> str:
        """生成缓存键"""
        content = f"{model}:{text}"
        return hashlib.sha256(content.encode("utf-8")).hexdigest()

    def get(self, text: str, model: str) -> Optional[np.ndarray]:
        """获取缓存的嵌入向量"""
        key = self._get_cache_key(text, model)

        # 先查内存缓存
        if key in self._memory_cache:
            return self._memory_cache[key]

        # 再查磁盘缓存
        cache_file = self.cache_dir / f"{key}.pkl"
        if cache_file.exists():
            try:
                with open(cache_file, "rb") as f:
                    embedding = pickle.load(f)
                    self._memory_cache[key] = embedding
                    return embedding
            except Exception as e:
                logger.warning(f"缓存文件损坏，删除: {cache_file.name}")
                cache_file.unlink(missing_ok=True)

        return None

    def set(self, text: str, model: str, embedding: np.ndarray):
        """设置缓存"""
        key = self._get_cache_key(text, model)

        # 写入内存缓存
        self._memory_cache[key] = embedding

        # 异步写入磁盘
        cache_file = self.cache_dir / f"{key}.pkl"
        try:
            with open(cache_file, "wb") as f:
                pickle.dump(embedding, f)
        except Exception as e:
            logger.warning(f"缓存写入失败: {e}")

    def clear(self):
        """清空缓存"""
        self._memory_cache.clear()
        for cache_file in self.cache_dir.glob("*.pkl"):
            try:
                cache_file.unlink()
            except Exception as e:
                logger.warning(f"删除缓存文件失败: {e}")


class CachedEmbeddingService(EmbeddingProvider):
    """带缓存的嵌入服务包装器"""

    def __init__(self, provider: EmbeddingProvider, cache: EmbeddingCache):
        """
        Args:
            provider: 底层嵌入服务提供者
            cache: 嵌入向量缓存
        """
        self._provider = provider
        self._cache = cache

    @property
    def model(self) -> str:
        return self._provider.model

    async def embed(self, text: str) -> np.ndarray:
        """生成单个文本的嵌入向量（带缓存）"""
        cached = self._cache.get(text, self._provider.model)
        if cached is not None:
            return cached

        embedding = await self._provider.embed(text)
        self._cache.set(text, self._provider.model, embedding)
        return embedding

    async def embed_batch(self, texts: list, batch_size: int = 32) -> np.ndarray:
        """批量生成嵌入向量（带部分缓存）"""
        results = []
        uncached_texts = []
        uncached_indices = []

        # 检查缓存
        for i, text in enumerate(texts):
            cached = self._cache.get(text, self._provider.model)
            if cached is not None:
                results.append((i, cached))
            else:
                uncached_texts.append(text)
                uncached_indices.append(i)

        # 批量处理未缓存的
        if uncached_texts:
            new_embeddings = await self._provider.embed_batch(uncached_texts, batch_size)
            for idx, text, embedding in zip(uncached_indices, uncached_texts, new_embeddings):
                results.append((idx, embedding))
                self._cache.set(text, self._provider.model, embedding)

        # 按原始顺序排序
        results.sort(key=lambda x: x[0])
        return np.array([emb for _, emb in results])

    def get_dimension(self) -> int:
        return self._provider.get_dimension()

    async def health_check(self) -> bool:
        return await self._provider.health_check()

    async def close(self):
        if hasattr(self._provider, 'close'):
            await self._provider.close()
