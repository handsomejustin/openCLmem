"""
Hook 相关模块的单元测试
"""

import pytest
import asyncio
from unittest.mock import Mock, AsyncMock, patch

import sys
from pathlib import Path

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.interfaces.hooks import (
    HookGuard,
    HookContext,
    HookConfig,
    ContextInjector
)


class TestHookGuard:
    """HookGuard 测试"""

    def test_initial_state(self):
        """测试初始状态"""
        assert HookGuard._in_hook_context is False
        assert HookGuard._hook_depth == 0
        assert HookGuard.get_hook_depth() == 0

    def test_enter_hook(self):
        """测试进入 Hook 上下文"""
        chain_id = HookGuard.enter_hook()

        assert chain_id is not None
        assert HookGuard._in_hook_context is True
        assert HookGuard._hook_depth == 1
        assert HookGuard.get_hook_chain_id() == chain_id

    def test_exit_hook(self):
        """测试退出 Hook 上下文"""
        HookGuard.enter_hook()
        HookGuard.exit_hook()

        assert HookGuard._in_hook_context is False
        assert HookGuard._hook_depth == 0
        assert HookGuard.get_hook_chain_id() is None

    def test_multiple_enter(self):
        """测试多次进入 Hook"""
        HookGuard.set_max_hook_depth(3)

        chain_id_1 = HookGuard.enter_hook()
        assert HookGuard._hook_depth == 1

        chain_id_2 = HookGuard.enter_hook()
        assert HookGuard._hook_depth == 2
        assert chain_id_1 == chain_id_2  # 同一个 Hook 链

        HookGuard.exit_hook()
        HookGuard.exit_hook()

        assert HookGuard._in_hook_context is False

    def test_can_enter_hook(self):
        """测试是否可以进入 Hook"""
        HookGuard.set_max_hook_depth(2)

        assert HookGuard.can_enter_hook() is True

        HookGuard.enter_hook()
        assert HookGuard.can_enter_hook() is True

        HookGuard.enter_hook()
        assert HookGuard.can_enter_hook() is False  # 达到最大深度

        # 清理
        while HookGuard._in_hook_context:
            HookGuard.exit_hook()


class TestHookContext:
    """HookContext 测试"""

    def test_create_context(self):
        """测试创建上下文"""
        context = HookContext(
            conversation_id="conv_123",
            user_message="你好"
        )

        assert context.conversation_id == "conv_123"
        assert context.user_message == "你好"
        assert context.agent_response == ""
        assert context.metadata == {}

    def test_to_dict(self):
        """测试转换为字典"""
        context = HookContext(
            conversation_id="conv_123",
            user_message="你好"
        )

        data = context.to_dict()

        assert data["conversation_id"] == "conv_123"
        assert data["user_message"] == "你好"
        assert "timestamp" in data


class TestContextInjector:
    """ContextInjector 测试"""

    def test_inject_as_system(self):
        """测试系统提示注入"""
        context = "这是相关记忆内容"
        result = ContextInjector.inject_as_system(context)

        assert "相关记忆" in result
        assert "基于这些记忆" in result

    def test_inject_as_inline(self):
        """测试内联注入"""
        context = "记忆内容"
        user_message = "我的问题"

        result = ContextInjector.inject_as_inline(context, user_message)

        assert "[相关记忆]" in result
        assert "记忆内容" in result
        assert "[用户输入]" in result
        assert "我的问题" in result

    def test_inject_as_metadata(self):
        """测试元数据注入"""
        context = "记忆内容"
        result = ContextInjector.inject_as_metadata(context)

        assert isinstance(result, dict)
        assert result["memory_context"] == "记忆内容"
        assert result["memory_enabled"] is True

    def test_inject_compact(self):
        """测试紧凑注入"""
        context = [
            {"content": "第一条记忆", "score": 0.9},
            {"content": "第二条记忆", "score": 0.8}
        ]

        result = ContextInjector.inject_compact(context, format="system")

        assert "记忆" in result
        assert "0.90" in result or "0.9" in result


class TestHookConfig:
    """HookConfig 测试"""

    def test_default_config(self):
        """测试默认配置"""
        config = HookConfig()

        assert config.auto_retrieve is True
        assert config.auto_save is True
        assert config.retrieve_top_k == 5
        assert config.save_threshold == 3
        assert config.max_hook_depth == 2

    def test_custom_config(self):
        """测试自定义配置"""
        config = HookConfig(
            auto_retrieve=False,
            retrieve_top_k=10,
            save_threshold=5
        )

        assert config.auto_retrieve is False
        assert config.retrieve_top_k == 10
        assert config.save_threshold == 5


class TestMemoryHook:
    """MemoryHook 测试"""

    @pytest.fixture
    def mock_retrieval_service(self):
        """模拟检索服务"""
        service = Mock()
        service.retrieve = AsyncMock(return_value=[
            {"content": "相关记忆", "score": 0.9}
        ])
        return service

    @pytest.fixture
    def mock_indexing_service(self):
        """模拟索引服务"""
        service = Mock()
        service.index_conversation = AsyncMock(return_value=True)
        return service

    @pytest.mark.asyncio
    async def test_on_user_prompt_with_results(self, mock_retrieval_service):
        """测试用户输入 Hook（有结果）"""
        from src.interfaces.hooks import MemoryHook

        hook = MemoryHook(
            retrieval_service=mock_retrieval_service,
            config=HookConfig(auto_retrieve=True)
        )

        result = await hook.on_user_prompt(
            conversation_id="conv_123",
            user_message="测试消息"
        )

        assert result is not None
        assert "记忆" in result

    @pytest.mark.asyncio
    async def test_on_user_prompt_no_results(self, mock_retrieval_service):
        """测试用户输入 Hook（无结果）"""
        mock_retrieval_service.retrieve = AsyncMock(return_value=[])

        from src.interfaces.hooks import MemoryHook

        hook = MemoryHook(
            retrieval_service=mock_retrieval_service,
            config=HookConfig(auto_retrieve=True)
        )

        result = await hook.on_user_prompt(
            conversation_id="conv_123",
            user_message="测试消息"
        )

        assert result is None

    @pytest.mark.asyncio
    async def test_on_user_prompt_disabled(self, mock_retrieval_service):
        """测试禁用自动检索"""
        from src.interfaces.hooks import MemoryHook

        hook = MemoryHook(
            retrieval_service=mock_retrieval_service,
            config=HookConfig(auto_retrieve=False)
        )

        result = await hook.on_user_prompt(
            conversation_id="conv_123",
            user_message="测试消息"
        )

        assert result is None
        mock_retrieval_service.retrieve.assert_not_called()

    @pytest.mark.asyncio
    async def test_on_agent_response(self, mock_indexing_service):
        """测试模型响应 Hook"""
        from src.interfaces.hooks import MemoryHook

        hook = MemoryHook(
            indexing_service=mock_indexing_service,
            config=HookConfig(auto_save=True, save_threshold=1)
        )

        await hook.on_agent_response(
            conversation_id="conv_123",
            user_message="测试消息",
            agent_response="测试回复"
        )

        # 需要达到阈值才会保存
        # 这里只是测试调用不会报错

    def test_should_save(self):
        """测试保存判断逻辑"""
        from src.interfaces.hooks import MemoryHook

        hook = MemoryHook(config=HookConfig())

        # 应该保存的情况
        assert hook._should_save(
            "这是一个比较长的消息内容，应该被保存到记忆中。",
            "这是一个比较详细的回复，包含有用的信息。"
        ) is True

        # 不应该保存的情况（太短）
        assert hook._should_save("好的", "OK") is False

        # 不应该保存的情况（确认类）
        assert hook._should_save("好的", "明白") is False


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
