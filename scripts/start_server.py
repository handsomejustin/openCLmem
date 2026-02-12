"""
OpenCLMem 服务器启动脚本

启动 Hook HTTP 服务器和相关服务。
"""

import asyncio
import logging
import sys
from pathlib import Path

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.app import Application
from src.interfaces.hooks.server import HookServer

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


async def main():
    """主函数"""
    # 创建应用
    app = Application("config/default.yaml")

    try:
        # 初始化应用
        await app.initialize()

        # 获取 MemoryHook 实例
        memory_hook = app.get_memory_hook()

        # 创建并启动 Hook 服务器
        hook_server = HookServer(
            memory_hook=memory_hook,
            host="127.0.0.1",
            port=8765
        )

        logger.info("=" * 50)
        logger.info("OpenCLMem Hook 服务器启动成功！")
        logger.info("=" * 50)
        logger.info(f"Hook 端点: http://127.0.0.1:8765/hooks")
        logger.info(f"健康检查: http://127.0.0.1:8765/health")
        logger.info(f"统计信息: http://127.0.0.1:8765/stats")
        logger.info("")
        logger.info("Hook 配置 (.claude/settings.local.json):")
        logger.info('  "hooks": {')
        logger.info('    "UserPromptSubmit": [{...}')
        logger.info('    "SessionEnd": [{...}]')
        logger.info('  }')
        logger.info("=" * 50)

        # 启动服务器
        await hook_server.start()

        # 等待停止信号
        stop_event = asyncio.Event()
        await stop_event.wait()

    except KeyboardInterrupt:
        logger.info("收到停止信号")
    finally:
        await app.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
