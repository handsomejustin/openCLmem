"""OpenClMem CLI 入口"""

import asyncio
import logging
import sys
from pathlib import Path

from src.application.orchestrator import ConversationOrchestrator
from src.infrastructure.embeddings import OllamaEmbedding, EmbeddingCache, CachedEmbeddingService
from src.infrastructure.vector_db import ChromaVectorDB
from src.infrastructure.storage.config import AppConfig


def setup_logging(config: AppConfig):
    """设置日志"""
    log_file = Path(config.logging.file)
    log_file.parent.mkdir(parents=True, exist_ok=True)

    logging.basicConfig(
        level=getattr(logging, config.logging.level),
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(log_file, encoding='utf-8'),
            logging.StreamHandler(sys.stdout)
        ]
    )


async def main():
    """主函数"""
    # 加载配置
    config = AppConfig.from_yaml()

    # 设置日志
    setup_logging(config)
    logger = logging.getLogger(__name__)

    logger.info("OpenClMem 启动中...")

    # 检查 Ollama 服务
    embedding_provider = OllamaEmbedding(
        base_url=config.ollama.base_url,
        model=config.ollama.embedding_model,
        timeout=config.ollama.timeout
    )

    if not await embedding_provider.health_check():
        logger.error(f"Ollama 服务不可用，请检查 {config.ollama.base_url}")
        logger.error("确保 Ollama 正在运行：ollama serve")
        return

    # 创建嵌入服务
    cache = EmbeddingCache(cache_dir=config.cache.cache_dir) if config.cache.enabled else None
    embedding_service = CachedEmbeddingService(embedding_provider, cache) if cache else embedding_provider

    # 创建向量数据库
    vector_db = ChromaVectorDB(
        persist_directory=config.vector_db.persist_directory,
        collection_name=config.vector_db.collection_name
    )

    # 创建编排器
    orchestrator = ConversationOrchestrator(config, embedding_service, vector_db)

    try:
        # 初始化
        await orchestrator.initialize()

        # 示例：存储对话
        logger.info("示例：存储对话...")
        await orchestrator.store_conversation(
            conversation_id="example-conversation",
            messages=[
                {"role": "user", "content": "你好，我叫小明"},
                {"role": "assistant", "content": "你好小明！很高兴认识你。"},
                {"role": "user", "content": "我喜欢编程，特别是 Python"},
                {"role": "assistant", "content": "Python 是一门很棒的编程语言！"}
            ]
        )

        # 示例：检索记忆
        logger.info("示例：检索记忆...")
        results = await orchestrator.retrieve_memory(
            query="小明喜欢什么？",
            conversation_id="example-conversation"
        )

        for i, result in enumerate(results, 1):
            logger.info(f"结果 {i}: [{result['score']:.2f}] {result['content']}")

        # 示例：获取上下文
        logger.info("\n示例：获取记忆上下文...")
        context = await orchestrator.get_memory_context(
            query="我们聊了什么？",
            conversation_id="example-conversation"
        )
        logger.info(f"\n{context}")

        # 示例：获取对话摘要
        logger.info("\n示例：对话摘要...")
        summary = await orchestrator.get_conversation_summary("example-conversation")
        logger.info(f"摘要: {summary}")

    except KeyboardInterrupt:
        logger.info("收到中断信号")
    except Exception as e:
        logger.error(f"发生错误: {e}", exc_info=True)
    finally:
        await orchestrator.close()
        logger.info("OpenClMem 已关闭")


if __name__ == "__main__":
    asyncio.run(main())
