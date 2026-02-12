"""
OpenCLMem 主应用入口

整合所有模块，提供依赖注入容器和应用启动逻辑。
"""

import asyncio
import logging
from pathlib import Path
from typing import Optional
from dependency_injector import containers, providers
from dependency_injector.wiring import Provide, inject

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


class Container(containers.DeclarativeContainer):
    """依赖注入容器"""

    # 配置
    config = providers.Configuration()

    # 基础设施层 - 嵌入服务
    from src.infrastructure.embeddings.base import EmbeddingProvider
    from src.infrastructure.embeddings.ollama import OllamaEmbedding
    from src.infrastructure.embeddings.cache import EmbeddingCache, CachedEmbeddingService

    embedding_cache = providers.Singleton(
        EmbeddingCache,
        cache_dir=config.cache_dir
    )

    embedding_provider = providers.Singleton(
        OllamaEmbedding,
        base_url=config.ollama.base_url,
        model=config.ollama.embedding_model,
        timeout=config.ollama.timeout
    )

    embedding_service = providers.Singleton(
        CachedEmbeddingService,
        provider=embedding_provider,
        cache=embedding_cache
    )

    # 基础设施层 - 向量数据库
    from src.infrastructure.vector_db.base import VectorDatabase
    from src.infrastructure.vector_db.chroma import ChromaVectorDB

    vector_database = providers.Singleton(
        ChromaVectorDB,
        persist_directory=config.vector_db.persist_directory,
        collection_name=config.vector_db.collection_name
    )

    # 领域层 - 服务
    from src.domain.services.chunker import DocumentChunker
    from src.domain.services.entity_extractor import EntityExtractor

    chunker = providers.Singleton(
        DocumentChunker,
        chunk_size=config.chunking.chunk_size,
        chunk_overlap=config.chunking.chunk_overlap,
        separator=config.chunking.separator
    )

    entity_extractor = providers.Singleton(
        EntityExtractor
    )

    # 应用层 - 检索和索引服务
    from src.application.retrieval_service import RetrievalService
    from src.application.indexing_service import IndexingService

    retrieval_service = providers.Singleton(
        RetrievalService,
        vector_db=vector_database,
        embedding_service=embedding_service,
        chunker=chunker
    )

    indexing_service = providers.Singleton(
        IndexingService,
        vector_db=vector_database,
        embedding_service=embedding_service,
        chunker=chunker
    )

    # 接口层 - Hook
    from src.interfaces import (
        MemoryHook,
        HookConfig,
        HookGuard
    )

    hook_config = providers.Singleton(
        HookConfig,
        auto_retrieve=config.hooks.auto_retrieve,
        retrieve_top_k=config.hooks.retrieve_top_k,
        retrieve_score_threshold=config.hooks.retrieve_score_threshold,
        retrieve_max_tokens=config.hooks.retrieve_max_tokens,
        auto_save=config.hooks.auto_save,
        save_threshold=config.hooks.save_threshold,
        max_hook_depth=config.hooks.max_hook_depth,
        hook_timeout=config.hooks.hook_timeout
    )

    memory_hook = providers.Singleton(
        MemoryHook,
        retrieval_service=retrieval_service,
        indexing_service=indexing_service,
        config=hook_config,
        entity_extractor=entity_extractor
    )

    # API 路由
    from src.interfaces.api import create_hook_api_router

    hook_api_router = providers.Singleton(
        create_hook_api_router,
        memory_hook=memory_hook,
        retrieval_service=retrieval_service,
        indexing_service=indexing_service
    )


class Application:
    """OpenCLMem 主应用类"""

    def __init__(self, config_path: Optional[str] = None):
        """
        初始化应用

        Args:
            config_path: 配置文件路径
        """
        self.config_path = config_path or "config/default.yaml"
        self.container = Container()
        self._setup_config()

    def _setup_config(self):
        """设置配置"""
        import yaml
        from pathlib import Path

        config_file = Path(self.config_path)
        if config_file.exists():
            with open(config_file, "r", encoding="utf-8") as f:
                config_data = yaml.safe_load(f)
        else:
            config_data = {}
            logger.warning(f"配置文件不存在: {self.config_path}，使用默认配置")

        # 设置默认值
        self.container.config.from_dict(config_data)

        # 设置默认配置值
        if not hasattr(self.container.config, "ollama"):
            self.container.config.ollama.base_url = "http://localhost:11434"
            self.container.config.ollama.embedding_model = "nomic-embed-text"
            self.container.config.ollama.timeout = 30

        if not hasattr(self.container.config, "vector_db"):
            self.container.config.vector_db.persist_directory = "data/vector_db"
            self.container.config.vector_db.collection_name = "conversations"

        if not hasattr(self.container.config, "chunking"):
            self.container.config.chunking.chunk_size = 500
            self.container.config.chunking.chunk_overlap = 50

        if not hasattr(self.container.config, "hooks"):
            self.container.config.hooks.auto_retrieve = True
            self.container.config.hooks.auto_save = True
            self.container.config.hooks.retrieve_top_k = 5
            self.container.config.hooks.save_threshold = 3
            self.container.config.hooks.max_hook_depth = 2

    async def initialize(self):
        """初始化应用"""
        logger.info("初始化 OpenCLMem 应用...")

        # 初始化向量数据库
        vector_db = self.container.vector_database()
        await vector_db.initialize()
        logger.info("向量数据库初始化完成")

        # 检查嵌入服务
        embedding_service = self.container.embedding_service()
        if await embedding_service.health_check():
            logger.info("嵌入服务连接正常")
        else:
            logger.warning("嵌入服务连接失败，请检查 Ollama 服务")

        logger.info("OpenCLMem 应用初始化完成")

    async def shutdown(self):
        """关闭应用"""
        logger.info("关闭 OpenCLMem 应用...")

        # 关闭向量数据库
        vector_db = self.container.vector_database()
        await vector_db.close()

        # 关闭嵌入服务
        embedding_service = self.container.embedding_service()
        await embedding_service.close()

        logger.info("OpenCLMem 应用已关闭")

    def get_memory_hook(self) -> "MemoryHook":
        """获取 MemoryHook 实例"""
        return self.container.memory_hook()

    def get_hook_api_router(self):
        """获取 Hook API 路由"""
        return self.container.hook_api_router()

    def get_retrieval_service(self):
        """获取检索服务"""
        return self.container.retrieval_service()

    def get_indexing_service(self):
        """获取索引服务"""
        return self.container.indexing_service()


async def main():
    """主函数"""
    app = Application()

    try:
        await app.initialize()
        logger.info("应用运行中，按 Ctrl+C 停止...")

        # 保持运行
        await asyncio.Event().wait()

    except KeyboardInterrupt:
        logger.info("收到停止信号")
    finally:
        await app.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
