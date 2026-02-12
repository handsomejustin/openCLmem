"""CLI 命令行接口"""

import asyncio
import click
import logging
from pathlib import Path

from ..application.orchestrator import ConversationOrchestrator
from ..infrastructure.embeddings import OllamaEmbedding, EmbeddingCache, CachedEmbeddingService
from ..infrastructure.vector_db import ChromaVectorDB
from ..infrastructure.storage.config import AppConfig


def setup_logger(level: str = "INFO"):
    """设置日志"""
    logging.basicConfig(
        level=getattr(logging, level.upper()),
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )


@click.group()
@click.option('--config', '-c', default='config/default.yaml', help='配置文件路径')
@click.option('--verbose', '-v', is_flag=True, help='详细输出')
@click.pass_context
def cli(ctx, config, verbose):
    """OpenClMem - Claude Code 项目长效记忆插件"""
    ctx.ensure_object(dict)
    ctx.obj['config_path'] = config
    ctx.obj['verbose'] = verbose

    setup_logger('DEBUG' if verbose else 'INFO')


async def get_orchestrator(config_path: str) -> ConversationOrchestrator:
    """获取编排器实例"""
    config = AppConfig.from_yaml(config_path)

    # 检查 Ollama 服务
    embedding_provider = OllamaEmbedding(
        base_url=config.ollama.base_url,
        model=config.ollama.embedding_model,
        timeout=config.ollama.timeout
    )

    if not await embedding_provider.health_check():
        raise click.ClickException(
            f"Ollama 服务不可用 ({config.ollama.base_url})\n"
            "请确保 Ollama 正在运行：ollama serve"
        )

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
    await orchestrator.initialize()

    return orchestrator


@cli.command()
@click.pass_context
def health(ctx):
    """检查系统健康状态"""
    async def _health():
        config_path = ctx.obj['config_path']
        config = AppConfig.from_yaml(config_path)

        click.echo("检查系统状态...")

        # 检查 Ollama
        click.echo(f"  Ollama 服务 ({config.ollama.base_url})...", nl=False)
        embedding_provider = OllamaEmbedding(
            base_url=config.ollama.base_url,
            model=config.ollama.embedding_model
        )
        if await embedding_provider.health_check():
            click.echo(click.style(" ✓", fg='green'))
        else:
            click.echo(click.style(" ✗", fg='red'))

        # 检查向量数据库
        click.echo(f"  向量数据库 ({config.vector_db.persist_directory})...", nl=False)
        db_path = Path(config.vector_db.persist_directory)
        if db_path.exists():
            click.echo(click.style(" ✓", fg='green'))
        else:
            click.echo(click.style(" ✗", fg='red'))

        # 检查缓存
        click.echo(f"  缓存目录 ({config.cache.cache_dir})...", nl=False)
        cache_path = Path(config.cache.cache_dir)
        if cache_path.exists():
            click.echo(click.style(" ✓", fg='green'))
        else:
            click.echo(click.style(" ✗", fg='red'))

    asyncio.run(_health())


@cli.command()
@click.argument('conversation_id')
@click.option('--file', '-f', type=click.File('r'), help='从文件读取对话')
@click.option('--message', '-m', multiple=True, help='添加消息（可多次使用）')
@click.pass_context
def store(ctx, conversation_id, file, message):
    """存储对话记忆

    示例:
        openclmem store conv-123 -m "user: 你好" -m "assistant: 你好！"
        openclmem store conv-123 -f conversation.txt
    """
    async def _store():
        orchestrator = await get_orchestrator(ctx.obj['config_path'])

        try:
            messages = []

            if file:
                import json
                try:
                    messages = json.load(file)
                except json.JSONDecodeError:
                    # 简单文本格式
                    content = file.read()
                    for line in content.strip().split('\n'):
                        if ':' in line:
                            role, content = line.split(':', 1)
                            messages.append({"role": role.strip(), "content": content.strip()})

            for msg in message:
                if ':' in msg:
                    role, content = msg.split(':', 1)
                    messages.append({"role": role.strip(), "content": content.strip()})

            if not messages:
                raise click.ClickException("没有提供任何消息")

            success = await orchestrator.store_conversation(conversation_id, messages)

            if success:
                click.echo(click.style(f"✓ 已存储对话 {conversation_id}", fg='green'))
            else:
                raise click.ClickException("存储失败")

        finally:
            await orchestrator.close()

    asyncio.run(_store())


@cli.command()
@click.argument('query')
@click.option('--conversation-id', '-c', help='限制到特定对话')
@click.option('--top-k', '-k', default=5, help='返回结果数量')
@click.pass_context
def search(ctx, query, conversation_id, top_k):
    """搜索相关记忆

    示例:
        openclmem search "小明喜欢什么？"
        openclmem search "我们聊了什么？" -c conv-123 -k 3
    """
    async def _search():
        orchestrator = await get_orchestrator(ctx.obj['config_path'])

        try:
            results = await orchestrator.retrieve_memory(
                query=query,
                conversation_id=conversation_id,
                top_k=top_k
            )

            if not results:
                click.echo("没有找到相关记忆")
                return

            click.echo(f"\n找到 {len(results)} 条相关记忆:\n")
            for i, result in enumerate(results, 1):
                score_color = 'green' if result['score'] > 0.8 else 'yellow'
                score_text = f"[{result['score']:.2f}]"
                click.echo(f"{i}. {click.style(score_text, fg=score_color)} {result['content']}")
                if result.get('metadata', {}).get('conversation_id'):
                    click.echo(f"   来源: {result['metadata']['conversation_id']}")

        finally:
            await orchestrator.close()

    asyncio.run(_search())


@cli.command()
@click.argument('conversation_id')
@click.pass_context
def delete(ctx, conversation_id):
    """删除对话的所有记忆

    示例:
        openclmem delete conv-123
    """
    async def _delete():
        orchestrator = await get_orchestrator(ctx.obj['config_path'])

        try:
            if click.confirm(f'确定要删除对话 {conversation_id} 的所有记忆吗？'):
                success = await orchestrator.delete_conversation(conversation_id)
                if success:
                    click.echo(click.style(f"✓ 已删除对话 {conversation_id}", fg='green'))
                else:
                    raise click.ClickException("删除失败")

        finally:
            await orchestrator.close()

    asyncio.run(_delete())


@cli.command()
@click.argument('conversation_id')
@click.pass_context
def summary(ctx, conversation_id):
    """获取对话摘要

    示例:
        openclmem summary conv-123
    """
    async def _summary():
        orchestrator = await get_orchestrator(ctx.obj['config_path'])

        try:
            info = await orchestrator.get_conversation_summary(conversation_id)

            click.echo(f"\n对话摘要: {conversation_id}\n")
            click.echo(f"  总块数: {info.get('total_chunks', 0)}")
            click.echo(f"  总字符数: {info.get('total_characters', 0)}")
            click.echo(f"  用户消息: {info.get('user_messages', 0)}")
            click.echo(f"  助手消息: {info.get('assistant_messages', 0)}")

        finally:
            await orchestrator.close()

    asyncio.run(_summary())


@cli.command()
@click.pass_context
def interactive(ctx):
    """交互式对话模式"""
    async def _interactive():
        orchestrator = await get_orchestrator(ctx.obj['config_path'])

        try:
            click.echo("进入交互模式 (输入 /quit 退出)\n")

            conversation_id = "interactive-session"

            while True:
                user_input = click.prompt("你")

                if user_input == "/quit":
                    break

                # 这里可以添加与 Ollama 聊天的逻辑
                # 现在只演示存储和检索

                await orchestrator.store_conversation(
                    conversation_id,
                    [{"role": "user", "content": user_input}]
                )

                # 获取相关上下文
                context = await orchestrator.get_memory_context(
                    query=user_input,
                    conversation_id=conversation_id
                )

                if context.strip():
                    click.echo(f"\n[记忆上下文]\n{context}\n")

        finally:
            await orchestrator.close()

    asyncio.run(_interactive())


def main():
    """CLI 入口"""
    cli(obj={})


if __name__ == '__main__':
    main()
