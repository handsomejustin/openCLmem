"""
Hook 命令行接口

支持通过 CLI 触发 Hook 操作，用于调试和手动触发。
"""

import argparse
import asyncio
import json
import logging
import sys
from pathlib import Path
from typing import Optional

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from src.interfaces import (
    MemoryHook,
    HookConfig,
    retrieve_memory_context,
    save_conversation_memory
)
from src.domain import (
    HookStrategy,
    StrategyEngine,
    SaveTrigger,
    RetrieveTrigger
)

logger = logging.getLogger(__name__)


class HookCLI:
    """Hook 命令行接口"""

    def __init__(self):
        self.parser = self._create_parser()

    def _create_parser(self) -> argparse.ArgumentParser:
        """创建命令行参数解析器"""
        parser = argparse.ArgumentParser(
            prog="openclmem-hook",
            description="OpenCLMem Hook 命令行接口"
        )

        subparsers = parser.add_subparsers(dest="command", help="子命令")

        # retrieve 命令
        retrieve_parser = subparsers.add_parser(
            "retrieve",
            help="检索相关记忆"
        )
        retrieve_parser.add_argument(
            "--conversation-id",
            required=True,
            help="对话 ID"
        )
        retrieve_parser.add_argument(
            "--message",
            required=True,
            help="用户消息"
        )
        retrieve_parser.add_argument(
            "--top-k",
            type=int,
            default=5,
            help="返回的最大结果数"
        )
        retrieve_parser.add_argument(
            "--threshold",
            type=float,
            default=0.5,
            help="相似度阈值"
        )
        retrieve_parser.add_argument(
            "--output",
            choices=["text", "json"],
            default="text",
            help="输出格式"
        )

        # save 命令
        save_parser = subparsers.add_parser(
            "save",
            help="保存对话记忆"
        )
        save_parser.add_argument(
            "--conversation-id",
            required=True,
            help="对话 ID"
        )
        save_parser.add_argument(
            "--user-message",
            required=True,
            help="用户消息"
        )
        save_parser.add_argument(
            "--agent-response",
            required=True,
            help="模型回复"
        )
        save_parser.add_argument(
            "--metadata",
            help="额外元数据 (JSON 格式)"
        )

        # end 命令
        end_parser = subparsers.add_parser(
            "end",
            help="对话结束处理"
        )
        end_parser.add_argument(
            "--conversation-id",
            required=True,
            help="对话 ID"
        )

        # cleanup 命令
        cleanup_parser = subparsers.add_parser(
            "cleanup",
            help="清理对话状态"
        )
        cleanup_parser.add_argument(
            "--conversation-id",
            required=True,
            help="对话 ID"
        )

        # stats 命令
        subparsers.add_parser("stats", help="显示统计信息")

        # config 命令
        config_parser = subparsers.add_parser(
            "config",
            help="配置管理"
        )
        config_parser.add_argument(
            "--action",
            choices=["get", "set"],
            required=True,
            help="操作类型"
        )
        config_parser.add_argument(
            "--key",
            help="配置键"
        )
        config_parser.add_argument(
            "--value",
            help="配置值"
        )

        return parser

    def run(self, args: Optional[list] = None):
        """运行 CLI"""
        parsed_args = self.parser.parse_args(args)

        if not parsed_args.command:
            self.parser.print_help()
            return 1

        try:
            if parsed_args.command == "retrieve":
                return self._cmd_retrieve(parsed_args)
            elif parsed_args.command == "save":
                return self._cmd_save(parsed_args)
            elif parsed_args.command == "end":
                return self._cmd_end(parsed_args)
            elif parsed_args.command == "cleanup":
                return self._cmd_cleanup(parsed_args)
            elif parsed_args.command == "stats":
                return self._cmd_stats(parsed_args)
            elif parsed_args.command == "config":
                return self._cmd_config(parsed_args)
            else:
                self.parser.print_help()
                return 1
        except Exception as e:
            logger.error(f"命令执行失败: {e}", exc_info=True)
            return 1

    def _cmd_retrieve(self, args) -> int:
        """执行检索命令"""
        async def _retrieve():
            # 这里需要实际的检索服务实例
            # 暂时返回模拟数据
            print(f"检索记忆:")
            print(f"  对话 ID: {args.conversation_id}")
            print(f"  消息: {args.message}")
            print(f"  Top-K: {args.top_k}")
            print(f"  阈值: {args.threshold}")
            print(f"\n[注意] 检索功能需要配置实际的检索服务")

            return 0

        return asyncio.run(_retrieve())

    def _cmd_save(self, args) -> int:
        """执行保存命令"""
        async def _save():
            metadata = {}
            if args.metadata:
                try:
                    metadata = json.loads(args.metadata)
                except json.JSONDecodeError:
                    print(f"错误: 无效的 JSON 格式: {args.metadata}", file=sys.stderr)
                    return 1

            print(f"保存记忆:")
            print(f"  对话 ID: {args.conversation_id}")
            print(f"  用户消息: {args.user_message[:50]}...")
            print(f"  模型回复: {args.agent_response[:50]}...")
            print(f"  元数据: {metadata}")
            print(f"\n[注意] 保存功能需要配置实际的索引服务")

            return 0

        return asyncio.run(_save())

    def _cmd_end(self, args) -> int:
        """执行对话结束命令"""
        print(f"对话结束处理:")
        print(f"  对话 ID: {args.conversation_id}")
        print(f"\n[注意] 对话结束功能需要配置实际的 Hook 实例")
        return 0

    def _cmd_cleanup(self, args) -> int:
        """执行清理命令"""
        print(f"清理对话状态:")
        print(f"  对话 ID: {args.conversation_id}")
        return 0

    def _cmd_stats(self, args) -> int:
        """执行统计命令"""
        print("Hook 统计信息:")
        print("  [注意] 统计功能需要配置实际的 Hook 实例")
        return 0

    def _cmd_config(self, args) -> int:
        """执行配置命令"""
        if args.action == "get":
            print("当前配置:")
            config = self._load_config()
            for key, value in config.items():
                print(f"  {key}: {value}")
        elif args.action == "set":
            if not args.key or not args.value:
                print("错误: --key 和 --value 是必需的", file=sys.stderr)
                return 1
            print(f"设置配置: {args.key} = {args.value}")
            # 实际实现需要保存配置

        return 0

    def _load_config(self) -> dict:
        """加载配置"""
        # 实际实现需要从配置文件加载
        return {
            "auto_retrieve": True,
            "auto_save": True,
            "save_threshold": 3,
            "retrieve_top_k": 5
        }


def main():
    """主入口"""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )

    cli = HookCLI()
    sys.exit(cli.run())


def hook_cli():
    """Hook CLI 入口点（用于模块调用）"""
    return HookCLI()


if __name__ == "__main__":
    main()
