"""领域层模块"""

from .hooks import (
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
