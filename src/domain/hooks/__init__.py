"""域层 Hook 模块 - 定义 Hook 触发策略和决策逻辑"""

from .strategy import (
    SaveTrigger,
    RetrieveTrigger,
    HookStrategy,
    StrategyEngine,
    SmartTriggerStrategy,
    create_default_strategy,
    create_aggressive_strategy,
    create_conservative_strategy
)

__all__ = [
    "SaveTrigger",
    "RetrieveTrigger",
    "HookStrategy",
    "StrategyEngine",
    "SmartTriggerStrategy",
    "create_default_strategy",
    "create_aggressive_strategy",
    "create_conservative_strategy"
]
