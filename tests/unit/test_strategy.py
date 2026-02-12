"""
策略引擎单元测试
"""

import pytest
import sys
from pathlib import Path

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.domain.hooks.strategy import (
    SaveTrigger,
    RetrieveTrigger,
    HookStrategy,
    StrategyEngine
)


class TestSaveTrigger:
    """SaveTrigger 测试"""

    def test_enum_values(self):
        """测试枚举值"""
        assert SaveTrigger.EVERY_MESSAGE.value == "every_message"
        assert SaveTrigger.EVERY_N_MESSAGES.value == "every_n_messages"
        assert SaveTrigger.ON_CONVERSATION_END.value == "on_end"
        assert SaveTrigger.SEMANTIC_CHANGE.value == "semantic_change"
        assert SaveTrigger.MANUAL.value == "manual"


class TestRetrieveTrigger:
    """RetrieveTrigger 测试"""

    def test_enum_values(self):
        """测试枚举值"""
        assert RetrieveTrigger.ALWAYS.value == "always"
        assert RetrieveTrigger.KEYWORD_MATCH.value == "keyword"
        assert RetrieveTrigger.CONFIDENCE_THRESHOLD.value == "confidence"
        assert RetrieveTrigger.MANUAL.value == "manual"


class TestHookStrategy:
    """HookStrategy 测试"""

    def test_default_strategy(self):
        """测试默认策略"""
        strategy = HookStrategy()

        assert strategy.save_trigger == SaveTrigger.EVERY_N_MESSAGES
        assert strategy.save_n_messages == 3
        assert strategy.retrieve_trigger == RetrieveTrigger.ALWAYS
        assert strategy.retrieve_top_k == 5

    def test_custom_strategy(self):
        """测试自定义策略"""
        strategy = HookStrategy(
            save_trigger=SaveTrigger.EVERY_MESSAGE,
            retrieve_trigger=RetrieveTrigger.KEYWORD_MATCH,
            retrieve_keywords=["test", "记忆"]
        )

        assert strategy.save_trigger == SaveTrigger.EVERY_MESSAGE
        assert strategy.retrieve_trigger == RetrieveTrigger.KEYWORD_MATCH
        assert "test" in strategy.retrieve_keywords

    def test_to_dict(self):
        """测试转换为字典"""
        strategy = HookStrategy(save_n_messages=5)

        data = strategy.to_dict()

        assert data["save_n_messages"] == 5
        assert data["save_trigger"] == "every_n_messages"

    def test_from_dict(self):
        """测试从字典创建"""
        data = {
            "save_trigger": "every_message",
            "save_n_messages": 1,
            "retrieve_trigger": "keyword",
            "retrieve_keywords": ["test"]
        }

        strategy = HookStrategy.from_dict(data)

        assert strategy.save_trigger == SaveTrigger.EVERY_MESSAGE
        assert strategy.save_n_messages == 1
        assert strategy.retrieve_keywords == ["test"]


class TestStrategyEngine:
    """StrategyEngine 测试"""

    def test_initial_state(self):
        """测试初始状态"""
        strategy = HookStrategy()
        engine = StrategyEngine(strategy)

        assert engine._message_counts == {}
        assert engine._last_topics == {}

    def test_should_save_every_message(self):
        """测试每条消息都保存"""
        strategy = HookStrategy(save_trigger=SaveTrigger.EVERY_MESSAGE)
        engine = StrategyEngine(strategy)

        assert engine.should_save("conv_1", "消息", "回复") is True

    def test_should_save_every_n_messages(self):
        """测试每 N 条消息保存"""
        strategy = HookStrategy(save_trigger=SaveTrigger.EVERY_N_MESSAGES, save_n_messages=3)
        engine = StrategyEngine(strategy)

        # 前 2 次不应该保存
        assert engine.should_save("conv_1", "消息1", "回复1") is False
        assert engine.should_save("conv_1", "消息2", "回复2") is False

        # 第 3 次应该保存
        assert engine.should_save("conv_1", "消息3", "回复3") is True

    def test_should_retrieve_always(self):
        """测试总是检索"""
        strategy = HookStrategy(retrieve_trigger=RetrieveTrigger.ALWAYS)
        engine = StrategyEngine(strategy)

        assert engine.should_retrieve("conv_1", "任何消息") is True

    def test_should_retrieve_keyword_match(self):
        """测试关键词匹配检索"""
        strategy = HookStrategy(
            retrieve_trigger=RetrieveTrigger.KEYWORD_MATCH,
            retrieve_keywords=["记忆", "之前"]
        )
        engine = StrategyEngine(strategy)

        # 匹配关键词
        assert engine.should_retrieve("conv_1", "我们之前讨论过什么") is True

        # 不匹配关键词
        assert engine.should_retrieve("conv_1", "你好世界") is False

    def test_add_to_history(self):
        """测试添加到历史"""
        strategy = HookStrategy()
        engine = StrategyEngine(strategy)

        engine.add_to_history("conv_1", "用户消息", "助手回复")

        history = engine.get_history("conv_1")

        assert len(history) == 1
        assert history[0]["user"] == "用户消息"

    def test_clear_history(self):
        """测试清空历史"""
        strategy = HookStrategy()
        engine = StrategyEngine(strategy)

        engine.add_to_history("conv_1", "消息", "回复")
        engine.clear_history("conv_1")

        assert engine.get_history("conv_1") == []

    def test_get_stats(self):
        """测试获取统计"""
        strategy = HookStrategy()
        engine = StrategyEngine(strategy)

        engine.add_to_history("conv_1", "消息1", "回复1")
        engine.add_to_history("conv_1", "消息2", "回复2")

        stats = engine.get_stats("conv_1")

        assert stats["conversation_id"] == "conv_1"
        assert stats["history_length"] == 2


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
