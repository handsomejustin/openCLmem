# OpenClMem Hook 自动触发架构设计

## 1. 需求分析

### 核心需求变更
- **原需求**：手动触发 `!mem` 命令
- **新需求**：通过 Claude Code 的 Hook 机制自动触发记忆功能

### 关键问题
1. **Hook 集成**：如何与 Claude Code 的 hookify 插件集成
2. **自动触发流程**：对话开始/结束时自动保存，查询时自动检索
3. **循环避免**：防止 Hook → 记忆操作 → 再次触发 Hook 的无限循环
4. **上下文注入**：检索到的记忆如何自动注入到当前对话

---

## 2. Hook 集成架构图

```mermaid
graph TB
    subgraph "Claude Code"
        CC[Claude Code Core]
        Hooks[Hook System]
        HF[hookify Plugin]
    end

    subgraph "OpenClMem Hook Layer"
        HM[MemoryHook]
        HG[HookGuard]
        HC[HookContext]
        CI[ContextInjector]
        HS[HookStrategy]
    end

    subgraph "Memory Core"
        CO[ConversationOrchestrator]
        VE[VectorDB + Embedding]
    end

    CC --> Hooks
    Hooks --> HF
    HF --> HM
    HM --> HG
    HG -->|检查循环| HC
    HC --> CI
    CI --> CC
    HM --> CO
    CO --> VE

    style HG fill:#ff9999
    style CI fill:#99ff99
    style HM fill:#9999ff
```

---

## 3. Hook 生命周期

```mermaid
sequenceDiagram
    participant User as 用户
    participant CC as Claude Code
    participant Hook as MemoryHook
    participant Guard as HookGuard
    participant Orch as Orchestrator
    participant Injector as ContextInjector

    Note over User,Injector: 对话开始
    User->>CC: 发送消息
    CC->>Hook: on_before_prompt()
    Hook->>Guard: 检查是否在 Hook 上下文中
    Guard-->>Hook: 安全（非循环）
    Hook->>Orch: 检索相关记忆
    Orch-->>Hook: 返回记忆
    Hook->>Injector: 注入记忆到提示词
    Injector-->>CC: 增强后的提示词
    CC->>CC: 生成响应

    Note over User,Injector: 对话结束
    CC->>Hook: on_after_response()
    Hook->>Orch: 保存对话记忆
    Orch-->>Hook: 保存完成
```

---

## 4. 核心模块设计

### 4.1 Hook Guard（循环避免机制）

```python
# src/interfaces/hooks/guard.py
import contextvars
from typing import Optional, Set
from dataclasses import dataclass
import threading

# 使用上下文变量跟踪 Hook 调用栈
_hook_context: contextvars.ContextVar[Set[str]] = contextvars.ContextVar(
    "_hook_context",
    default=set()
)


@dataclass
class HookGuardConfig:
    """Hook 守卫配置"""
    max_recursion_depth: int = 3
    enabled_hooks: Set[str] = None
    disabled_hooks: Set[str] = None

    def __post_init__(self):
        if self.enabled_hooks is None:
            self.enabled_hooks = {
                "on_before_prompt",
                "on_after_response",
                "on_conversation_start",
                "on_conversation_end"
            }
        if self.disabled_hooks is None:
            self.disabled_hooks = set()


class HookGuard:
    """Hook 守卫，防止无限递归"""

    _lock = threading.Lock()
    _active_hooks: dict = {}  # {conversation_id: set[hook_name]}

    def __init__(self, config: Optional[HookGuardConfig] = None):
        self.config = config or HookGuardConfig()

    def is_hook_allowed(
        self,
        hook_name: str,
        conversation_id: str
    ) -> bool:
        """检查 Hook 是否允许执行"""
        # 检查是否启用
        if hook_name not in self.config.enabled_hooks:
            return False

        # 检查是否禁用
        if hook_name in self.config.disabled_hooks:
            return False

        # 检查递归深度
        with self._lock:
            active = self._active_hooks.get(conversation_id, set())

            # 统计当前 Hook 的调用次数
            current_depth = sum(1 for h in active if h == hook_name)

            if current_depth >= self.config.max_recursion_depth:
                return False

        return True

    @contextlib.contextmanager
    def enter_hook(self, hook_name: str, conversation_id: str):
        """进入 Hook 上下文"""
        with self._lock:
            if conversation_id not in self._active_hooks:
                self._active_hooks[conversation_id] = set()
            self._active_hooks[conversation_id].add(hook_name)

        try:
            yield
        finally:
            with self._lock:
                if conversation_id in self._active_hooks:
                    self._active_hooks[conversation_id].discard(hook_name)
                    if not self._active_hooks[conversation_id]:
                        del self._active_hooks[conversation_id]

    def is_in_hook_context(self, conversation_id: str) -> bool:
        """检查是否在 Hook 执行上下文中"""
        with self._lock:
            return conversation_id in self._active_hooks and len(
                self._active_hooks[conversation_id]
            ) > 0
```

### 4.2 MemoryHook（主 Hook 类）

```python
# src/interfaces/hooks/memory_hook.py
import contextlib
from typing import Optional, Dict, Any
from dataclasses import dataclass
import logging

from .guard import HookGuard, HookGuardConfig
from ..application.orchestrator import ConversationOrchestrator
from .context import HookContext
from .injector import ContextInjector

logger = logging.getLogger(__name__)


@dataclass
class HookTriggerConfig:
    """Hook 触发配置"""
    # 自动保存配置
    auto_save_on_response: bool = True
    save_min_messages: int = 2
    save_debounce_seconds: float = 1.0

    # 自动检索配置
    auto_retrieve_on_prompt: bool = True
    retrieve_min_similarity: float = 0.5
    retrieve_max_context_length: int = 2000

    # 对话生命周期配置
    auto_create_conversation: bool = True
    conversation_timeout_seconds: float = 1800  # 30分钟


class MemoryHook:
    """记忆 Hook，与 Claude Code 集成"""

    def __init__(
        self,
        orchestrator: ConversationOrchestrator,
        guard: Optional[HookGuard] = None,
        injector: Optional[ContextInjector] = None,
        trigger_config: Optional[HookTriggerConfig] = None
    ):
        self.orchestrator = orchestrator
        self.guard = guard or HookGuard()
        self.injector = injector or ContextInjector()
        self.trigger_config = trigger_config or HookTriggerConfig()

        # 追踪状态
        self._conversation_buffers: Dict[str, list] = {}
        self._last_save_time: Dict[str, float] = {}

    async def on_before_prompt(
        self,
        prompt: str,
        conversation_id: str,
        metadata: Optional[Dict] = None
    ) -> str:
        """在用户提示词前触发 - 自动检索记忆

        这是 Claude Code 调用的主要 Hook 点
        """
        hook_name = "on_before_prompt"

        # 检查是否允许执行
        if not self.guard.is_hook_allowed(hook_name, conversation_id):
            logger.debug(f"Hook {hook_name} 被守卫阻止（可能的递归）")
            return prompt

        # 检查是否启用自动检索
        if not self.trigger_config.auto_retrieve_on_prompt:
            return prompt

        # 执行 Hook
        with self.guard.enter_hook(hook_name, conversation_id):
            try:
                # 创建 Hook 上下文
                context = HookContext(
                    hook_name=hook_name,
                    conversation_id=conversation_id,
                    input=prompt,
                    metadata=metadata or {}
                )

                # 检索相关记忆
                memory_context = await self.orchestrator.get_memory_context(
                    query=prompt,
                    conversation_id=conversation_id,
                    max_length=self.trigger_config.retrieve_max_context_length
                )

                # 注入记忆到提示词
                if memory_context.strip():
                    enhanced_prompt = self.injector.inject_context(
                        prompt,
                        memory_context,
                        position="before"  # 在原提示词前注入
                    )

                    logger.debug(
                        f"为对话 {conversation_id} 注入 {len(memory_context)} "
                        f"字符的记忆上下文"
                    )

                    return enhanced_prompt

                return prompt

            except Exception as e:
                logger.error(f"Hook {hook_name} 执行失败: {e}")
                return prompt

    async def on_after_response(
        self,
        prompt: str,
        response: str,
        conversation_id: str,
        metadata: Optional[Dict] = None
    ) -> None:
        """在响应生成后触发 - 自动保存记忆

        这是另一个主要的 Hook 点
        """
        hook_name = "on_after_response"

        # 检查是否允许执行
        if not self.guard.is_hook_allowed(hook_name, conversation_id):
            return

        # 检查是否启用自动保存
        if not self.trigger_config.auto_save_on_response:
            return

        with self.guard.enter_hook(hook_name, conversation_id):
            try:
                # 缓存消息到缓冲区
                if conversation_id not in self._conversation_buffers:
                    self._conversation_buffers[conversation_id] = []

                self._conversation_buffers[conversation_id].extend([
                    {"role": "user", "content": prompt},
                    {"role": "assistant", "content": response}
                ])

                # 检查是否满足保存条件
                buffer = self._conversation_buffers[conversation_id]
                if len(buffer) >= self.trigger_config.save_min_messages:
                    await self._save_buffered_messages(conversation_id)

            except Exception as e:
                logger.error(f"Hook {hook_name} 执行失败: {e}")

    async def on_conversation_start(
        self,
        conversation_id: str,
        metadata: Optional[Dict] = None
    ) -> None:
        """对话开始时触发"""
        hook_name = "on_conversation_start"

        if not self.guard.is_hook_allowed(hook_name, conversation_id):
            return

        with self.guard.enter_hook(hook_name, conversation_id):
            # 初始化对话缓冲区
            self._conversation_buffers[conversation_id] = []
            self._last_save_time[conversation_id] = None

            logger.info(f"对话 {conversation_id} 开始追踪")

    async def on_conversation_end(
        self,
        conversation_id: str
    ) -> None:
        """对话结束时触发"""
        hook_name = "on_conversation_end"

        if not self.guard.is_hook_allowed(hook_name, conversation_id):
            return

        with self.guard.enter_hook(hook_name, conversation_id):
            # 保存所有缓冲的消息
            await self._save_buffered_messages(conversation_id)

            # 清理缓冲区
            self._conversation_buffers.pop(conversation_id, None)
            self._last_save_time.pop(conversation_id, None)

            logger.info(f"对话 {conversation_id} 已保存并清理")

    async def _save_buffered_messages(self, conversation_id: str) -> None:
        """保存缓冲的消息"""
        buffer = self._conversation_buffers.get(conversation_id, [])
        if not buffer:
            return

        # 去抖检查
        import time
        last_save = self._last_save_time.get(conversation_id, 0)
        if time.time() - last_save < self.trigger_config.save_debounce_seconds:
            return

        # 保存到向量数据库
        await self.orchestrator.store_conversation(
            conversation_id=conversation_id,
            messages=buffer
        )

        # 清空缓冲区
        self._conversation_buffers[conversation_id] = []
        self._last_save_time[conversation_id] = time.time()

        logger.debug(
            f"已保存对话 {conversation_id} 的 {len(buffer)} 条消息"
        )
```

### 4.3 ContextInjector（上下文注入器）

```python
# src/interfaces/hooks/injector.py
from typing import Optional, List
from dataclasses import dataclass
from enum import Enum


class InjectPosition(Enum):
    """注入位置"""
    BEFORE = "before"    # 在原提示词前
    AFTER = "after"      # 在原提示词后
    REPLACE = "replace"  # 替换原提示词


@dataclass
class InjectTemplate:
    """注入模板"""
    prefix: str = "--- 相关记忆 ---\n"
    suffix: str = "\n--- 基于以上记忆，请回答 ---\n"
    format_item: str = "- {content}\n"


class ContextInjector:
    """上下文注入器，将检索到的记忆注入到提示词中"""

    def __init__(
        self,
        template: Optional[InjectTemplate] = None,
        default_position: InjectPosition = InjectPosition.BEFORE
    ):
        self.template = template or InjectTemplate()
        self.default_position = default_position

    def inject_context(
        self,
        original_prompt: str,
        context: str,
        position: Optional[InjectPosition] = None,
        metadata: Optional[dict] = None
    ) -> str:
        """注入上下文到提示词

        Args:
            original_prompt: 原始提示词
            context: 要注入的上下文
            position: 注入位置
            metadata: 额外元数据

        Returns:
            增强后的提示词
        """
        if not context or not context.strip():
            return original_prompt

        position = position or self.default_position

        # 构建注入内容
        injected_content = self._format_context(context, metadata)

        # 根据位置注入
        if position == InjectPosition.BEFORE:
            return f"{injected_content}\n\n{original_prompt}"
        elif position == InjectPosition.AFTER:
            return f"{original_prompt}\n\n{injected_content}"
        elif position == InjectPosition.REPLACE:
            return injected_content

        return original_prompt

    def _format_context(self, context: str, metadata: Optional[dict]) -> str:
        """格式化上下文"""
        formatted = self.template.prefix
        formatted += context
        formatted += self.template.suffix
        return formatted

    def inject_with_structure(
        self,
        original_prompt: str,
        memories: List[dict],
        position: Optional[InjectPosition] = None
    ) -> str:
        """结构化注入多条记忆

        Args:
            original_prompt: 原始提示词
            memories: 记忆列表 [{"content": "...", "score": 0.9, ...}]
            position: 注入位置

        Returns:
            增强后的提示词
        """
        if not memories:
            return original_prompt

        # 按分数排序
        sorted_memories = sorted(
            memories,
            key=lambda m: m.get("score", 0),
            reverse=True
        )

        # 格式化每条记忆
        formatted_parts = []
        for memory in sorted_memories:
            score = memory.get("score", 0)
            content = memory.get("content", "")
            formatted_parts.append(
                f"[相关度: {score:.2f}] {content}"
            )

        context = "\n".join(formatted_parts)

        return self.inject_context(
            original_prompt,
            context,
            position
        )


# 便捷函数，供 Hook 直接调用
_injector_instance: Optional[ContextInjector] = None


def get_injector() -> ContextInjector:
    """获取全局注入器实例"""
    global _injector_instance
    if _injector_instance is None:
        _injector_instance = ContextInjector()
    return _injector_instance


async def retrieve_memory_context(
    orchestrator: ConversationOrchestrator,
    query: str,
    conversation_id: Optional[str] = None,
    max_length: int = 2000
) -> str:
    """检索记忆上下文的便捷函数

    这是供 Claude Code Hook 直接调用的入口点
    """
    return await orchestrator.get_memory_context(
        query=query,
        conversation_id=conversation_id,
        max_length=max_length
    )


async def save_conversation_memory(
    orchestrator: ConversationOrchestrator,
    conversation_id: str,
    messages: List[dict]
) -> bool:
    """保存对话记忆的便捷函数

    这是供 Claude Code Hook 直接调用的入口点
    """
    return await orchestrator.store_conversation(
        conversation_id=conversation_id,
        messages=messages
    )
```

### 4.4 HookContext（上下文追踪）

```python
# src/interfaces/hooks/context.py
from dataclasses import dataclass, field
from typing import Dict, Any, Optional
from datetime import datetime
import uuid


@dataclass
class HookContext:
    """Hook 执行上下文"""
    hook_name: str
    conversation_id: str
    input: str
    output: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    timestamp: float = field(default_factory=lambda: datetime.now().timestamp())
    context_id: str = field(default_factory=lambda: str(uuid.uuid4()))

    # 追踪信息
    parent_context_id: Optional[str] = None
    recursion_depth: int = 0

    def create_child(self, hook_name: str) -> "HookContext":
        """创建子上下文（用于递归追踪）"""
        return HookContext(
            hook_name=hook_name,
            conversation_id=self.conversation_id,
            input=self.input,
            parent_context_id=self.context_id,
            recursion_depth=self.recursion_depth + 1,
            metadata=self.metadata.copy()
        )

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "context_id": self.context_id,
            "hook_name": self.hook_name,
            "conversation_id": self.conversation_id,
            "input": self.input,
            "output": self.output,
            "metadata": self.metadata,
            "timestamp": self.timestamp,
            "parent_context_id": self.parent_context_id,
            "recursion_depth": self.recursion_depth
        }
```

### 4.5 Hook 集成配置

```python
# src/interfaces/hooks/config.py
from dataclasses import dataclass, field
from typing import Set, Dict, Any, Optional


@dataclass
class HookIntegrationConfig:
    """Hook 集成配置"""

    # Claude Code Hook 端点配置
    hook_endpoint_url: str = "http://localhost:8080/hooks"
    hook_api_key: Optional[str] = None

    # Hook 注册配置
    register_hooks: Set[str] = field(default_factory=lambda: {
        "on_before_prompt",
        "on_after_response",
        "on_conversation_start",
        "on_conversation_end"
    })

    # Hook 优先级
    hook_priority: int = 100  # 越高越优先执行

    # 超时配置
    hook_timeout_seconds: float = 5.0

    # 重试配置
    max_retries: int = 2
    retry_delay_seconds: float = 0.5

    # 循环检测配置
    enable_loop_detection: bool = True
    max_recursion_depth: int = 3

    # 缓存配置
    enable_context_cache: bool = True
    cache_ttl_seconds: int = 300

    # 调试配置
    enable_logging: bool = True
    log_level: str = "DEBUG"


@dataclass
class HookRoute:
    """Hook 路由配置"""
    hook_name: str
    handler_function: str  # 例如 "openclmem.hooks.on_before_prompt"
    enabled: bool = True
    priority: int = 100
    timeout_seconds: float = 5.0
    conditions: Dict[str, Any] = field(default_factory=dict)
    # 例如: {"conversation_type": "coding", "min_message_length": 10}


# Hook 策略引擎配置
@dataclass
class HookStrategyConfig:
    """Hook 策略配置"""

    # 触发策略
    trigger_strategies: Dict[str, Any] = field(default_factory=lambda: {
        "keyword_based": {
            "enabled": True,
            "keywords": ["remember", "之前", "我们聊过", "上次"],
            "min_matches": 1
        },
        "semantic_based": {
            "enabled": True,
            "similarity_threshold": 0.7,
            "query_period": "auto"  # auto, every_n, never
        },
        "time_based": {
            "enabled": True,
            "min_interval_seconds": 30,
            "max_context_age_hours": 24
        }
    })

    # 过滤策略
    filter_strategies: Dict[str, Any] = field(default_factory=lambda: {
        "deduplication": {
            "enabled": True,
            "method": "content_hash"  # content_hash, semantic_similarity
        },
        "relevance": {
            "enabled": True,
            "min_score": 0.5,
            "max_results": 5
        },
        "freshness": {
            "enabled": True,
            "prefer_recent": True,
            "decay_factor": 0.1
        }
    })

    # 注入策略
    injection_strategies: Dict[str, Any] = field(default_factory=lambda: {
        "position": "before",  # before, after, replace
        "format": "structured",  # structured, plain, json
        "max_length": 2000,
        "truncate": "ellipsis"  # ellipsis, smart, hard
    })
```

---

## 5. Claude Code Hook 集成 API

### 5.1 Hook 注册端点

```python
# src/interfaces/hooks/registry.py
from typing import Dict, Any, Optional
import aiohttp
import logging

from .config import HookIntegrationConfig, HookRoute
from .memory_hook import MemoryHook

logger = logging.getLogger(__name__)


class HookRegistry:
    """Hook 注册器，向 Claude Code 注册 Hook"""

    def __init__(
        self,
        memory_hook: MemoryHook,
        config: Optional[HookIntegrationConfig] = None
    ):
        self.memory_hook = memory_hook
        self.config = config or HookIntegrationConfig()
        self._registered: bool = False
        self._session: Optional[aiohttp.ClientSession] = None

    async def register(self) -> bool:
        """向 Claude Code 注册所有 Hook"""
        if self._registered:
            logger.warning("Hook 已经注册")
            return True

        # 构建注册数据
        registration_data = {
            "plugin_name": "openclmem",
            "plugin_version": "0.1.0",
            "hooks": []
        }

        # 遍历要注册的 Hook
        for hook_name in self.config.register_hooks:
            if hasattr(self.memory_hook, hook_name):
                route = HookRoute(
                    hook_name=hook_name,
                    handler_function=f"openclmem.hooks.{hook_name}",
                    enabled=True,
                    priority=self.config.hook_priority,
                    timeout_seconds=self.config.hook_timeout_seconds
                )
                registration_data["hooks"].append({
                    "name": hook_name,
                    "handler": route.handler_function,
                    "priority": route.priority,
                    "timeout": route.timeout_seconds,
                    "enabled": route.enabled
                })

        # 发送注册请求
        try:
            session = await self._get_session()
            url = f"{self.config.hook_endpoint_url}/register"

            headers = {}
            if self.config.hook_api_key:
                headers["Authorization"] = f"Bearer {self.config.hook_api_key}"

            async with session.post(
                url,
                json=registration_data,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=10)
            ) as response:
                if response.status == 200:
                    self._registered = True
                    logger.info("Hook 注册成功")
                    return True
                else:
                    error_text = await response.text()
                    logger.error(f"Hook 注册失败: {error_text}")
                    return False

        except Exception as e:
            logger.error(f"Hook 注册异常: {e}")
            return False

    async def unregister(self) -> bool:
        """从 Claude Code 注销 Hook"""
        if not self._registered:
            return True

        try:
            session = await self._get_session()
            url = f"{self.config.hook_endpoint_url}/unregister"

            headers = {}
            if self.config.hook_api_key:
                headers["Authorization"] = f"Bearer {self.config.hook_api_key}"

            async with session.post(
                url,
                json={"plugin_name": "openclmem"},
                headers=headers
            ) as response:
                if response.status == 200:
                    self._registered = False
                    logger.info("Hook 注销成功")
                    return True
                return False

        except Exception as e:
            logger.error(f"Hook 注销异常: {e}")
            return False

    async def _get_session(self) -> aiohttp.ClientSession:
        """获取或创建 HTTP 会话"""
        if self._session is None or self._session.closed:
            timeout = aiohttp.ClientTimeout(total=self.config.hook_timeout_seconds)
            self._session = aiohttp.ClientSession(timeout=timeout)
        return self._session

    async def close(self):
        """关闭会话"""
        if self._session and not self._session.closed:
            await self._session.close()
```

### 5.2 Hook HTTP 服务器

```python
# src/interfaces/hooks/server.py
from aiohttp import web
import logging
from typing import Dict, Any

from .memory_hook import MemoryHook

logger = logging.getLogger(__name__)


class HookServer:
    """Hook HTTP 服务器，接收 Claude Code 的 Hook 调用"""

    def __init__(
        self,
        memory_hook: MemoryHook,
        host: str = "127.0.0.1",
        port: int = 8765
    ):
        self.memory_hook = memory_hook
        self.host = host
        self.port = port
        self.app = web.Application()
        self._setup_routes()
        self._runner: Optional[web.AppRunner] = None

    def _setup_routes(self):
        """设置路由"""
        self.app.router.add_post("/hooks/on_before_prompt", self._on_before_prompt)
        self.app.router.add_post("/hooks/on_after_response", self._on_after_response)
        self.app.router.add_post("/hooks/on_conversation_start", self._on_conversation_start)
        self.app.router.add_post("/hooks/on_conversation_end", self._on_conversation_end)
        self.app.router.add_get("/health", self._health_check)

    async def _on_before_prompt(self, request: web.Request) -> web.Response:
        """处理 on_before_prompt Hook"""
        try:
            data = await request.json()

            prompt = data.get("prompt", "")
            conversation_id = data.get("conversation_id", "default")
            metadata = data.get("metadata", {})

            enhanced_prompt = await self.memory_hook.on_before_prompt(
                prompt=prompt,
                conversation_id=conversation_id,
                metadata=metadata
            )

            return web.json_response({
                "success": True,
                "prompt": enhanced_prompt
            })

        except Exception as e:
            logger.error(f"on_before_prompt 处理失败: {e}")
            return web.json_response({
                "success": False,
                "error": str(e)
            }, status=500)

    async def _on_after_response(self, request: web.Request) -> web.Response:
        """处理 on_after_response Hook"""
        try:
            data = await request.json()

            prompt = data.get("prompt", "")
            response = data.get("response", "")
            conversation_id = data.get("conversation_id", "default")
            metadata = data.get("metadata", {})

            await self.memory_hook.on_after_response(
                prompt=prompt,
                response=response,
                conversation_id=conversation_id,
                metadata=metadata
            )

            return web.json_response({"success": True})

        except Exception as e:
            logger.error(f"on_after_response 处理失败: {e}")
            return web.json_response({
                "success": False,
                "error": str(e)
            }, status=500)

    async def _on_conversation_start(self, request: web.Request) -> web.Response:
        """处理 on_conversation_start Hook"""
        try:
            data = await request.json()

            conversation_id = data.get("conversation_id", "default")
            metadata = data.get("metadata", {})

            await self.memory_hook.on_conversation_start(
                conversation_id=conversation_id,
                metadata=metadata
            )

            return web.json_response({"success": True})

        except Exception as e:
            logger.error(f"on_conversation_start 处理失败: {e}")
            return web.json_response({
                "success": False,
                "error": str(e)
            }, status=500)

    async def _on_conversation_end(self, request: web.Request) -> web.Response:
        """处理 on_conversation_end Hook"""
        try:
            data = await request.json()

            conversation_id = data.get("conversation_id", "default")

            await self.memory_hook.on_conversation_end(
                conversation_id=conversation_id
            )

            return web.json_response({"success": True})

        except Exception as e:
            logger.error(f"on_conversation_end 处理失败: {e}")
            return web.json_response({
                "success": False,
                "error": str(e)
            }, status=500)

    async def _health_check(self, request: web.Request) -> web.Response:
        """健康检查"""
        return web.json_response({"status": "healthy"})

    async def start(self):
        """启动服务器"""
        self._runner = web.AppRunner(self.app)
        await self._runner.setup()
        site = web.TCPSite(self._runner, self.host, self.port)
        await site.start()
        logger.info(f"Hook 服务器启动于 http://{self.host}:{self.port}")

    async def stop(self):
        """停止服务器"""
        if self._runner:
            await self._runner.cleanup()
            logger.info("Hook 服务器已停止")
```

---

## 6. 配置文件更新

```yaml
# config/hooks.yaml
# Hook 集成配置

hooks:
  # Hook 服务器配置
  server:
    enabled: true
    host: "127.0.0.1"
    port: 8765

  # Hook 守卫配置
  guard:
    max_recursion_depth: 3
    enabled_hooks:
      - "on_before_prompt"
      - "on_after_response"
      - "on_conversation_start"
      - "on_conversation_end"
    disabled_hooks: []

  # 触发配置
  triggers:
    # 自动保存
    auto_save:
      enabled: true
      min_messages: 2
      debounce_seconds: 1.0

    # 自动检索
    auto_retrieve:
      enabled: true
      min_similarity: 0.5
      max_context_length: 2000

  # 注入配置
  injection:
    position: "before"  # before, after, replace
    template:
      prefix: "--- 相关记忆 ---\n"
      suffix: "\n--- 基于以上记忆，请回答 ---\n"

  # 调试配置
  debug:
    enabled: false
    log_all_hooks: true
    include_context_in_logs: false
```

---

## 7. 使用示例

### 7.1 初始化 Hook 系统

```python
# src/hooks_init.py
from src.application.orchestrator import ConversationOrchestrator
from src.interfaces.hooks.memory_hook import MemoryHook, HookTriggerConfig
from src.interfaces.hooks.guard import HookGuard
from src.interfaces.hooks.server import HookServer
from src.infrastructure.storage.config import AppConfig


async def initialize_hook_system():
    """初始化 Hook 系统"""

    # 加载配置
    config = AppConfig.from_yaml("config/default.yaml")

    # 创建编排器
    orchestrator = ConversationOrchestrator(
        config=config,
        embedding_service=...,
        vector_db=...
    )
    await orchestrator.initialize()

    # 创建 Hook 守卫
    guard = HookGuard()

    # 创建记忆 Hook
    memory_hook = MemoryHook(
        orchestrator=orchestrator,
        guard=guard,
        trigger_config=HookTriggerConfig(
            auto_save_on_response=True,
            auto_retrieve_on_prompt=True
        )
    )

    # 启动 Hook 服务器
    server = HookServer(
        memory_hook=memory_hook,
        host="127.0.0.1",
        port=8765
    )
    await server.start()

    return server


if __name__ == "__main__":
    import asyncio
    server = asyncio.run(initialize_hook_system())

    # 保持运行
    try:
        asyncio.Event().wait()
    except KeyboardInterrupt:
        asyncio.run(server.stop())
```

### 7.2 Claude Code Hook 配置

```json
// ~/.claude-code/hooks/openclmem.json
{
  "name": "openclmem",
  "version": "0.1.0",
  "enabled": true,
  "hooks": [
    {
      "event": "on_before_prompt",
      "endpoint": "http://127.0.0.1:8765/hooks/on_before_prompt",
      "method": "POST",
      "timeout": 5000,
      "priority": 100
    },
    {
      "event": "on_after_response",
      "endpoint": "http://127.0.0.1:8765/hooks/on_after_response",
      "method": "POST",
      "timeout": 5000,
      "priority": 100
    },
    {
      "event": "on_conversation_start",
      "endpoint": "http://127.0.0.1:8765/hooks/on_conversation_start",
      "method": "POST",
      "timeout": 3000,
      "priority": 100
    },
    {
      "event": "on_conversation_end",
      "endpoint": "http://127.0.0.1:8765/hooks/on_conversation_end",
      "method": "POST",
      "timeout": 3000,
      "priority": 100
    }
  ]
}
```

---

## 8. 循环避免机制详解

### 8.1 问题场景

```
用户消息 → Claude Code → on_before_prompt Hook
    ↓
检索记忆 → 可能触发新的 API 调用
    ↓
API 调用 → 再次触发 Hook（无限循环！）
```

### 8.2 解决方案

1. **调用栈追踪**：使用 `contextvars` 追踪当前 Hook 调用
2. **递归深度限制**：同一 Hook 最多递归 N 次
3. **上下文标记**：在 Hook 执行期间设置特殊标记
4. **去抖机制**：短时间内重复调用合并处理

### 8.3 守卫决策流程

```
                    ┌─────────────────┐
                    │ Hook 被触发     │
                    └────────┬────────┘
                             │
                             ▼
                    ┌─────────────────┐
                    │ Hook 在允许列表? │
                    └────────┬────────┘
                      否 │         │ 是
                         ▼         ▼
                    ┌──────────┐  ┌──────────────────┐
                    │ 拒绝执行  │  │ 检查递归深度     │
                    └──────────┘  └────────┬─────────┘
                                        │
                              超限 │         │ 未超限
                                  ▼         ▼
                          ┌──────────┐  ┌────────────┐
                          │ 拒绝执行  │  │ 允许执行   │
                          └──────────┘  └────────────┘
```

---

## 9. 目录结构更新

```
openclmem/
├── src/
│   ├── interfaces/
│   │   └── hooks/                 # Hook 模块（新增）
│   │       ├── __init__.py
│   │       ├── guard.py           # Hook 守卫
│   │       ├── memory_hook.py     # 主 Hook 类
│   │       ├── context.py         # Hook 上下文
│   │       ├── injector.py        # 上下文注入器
│   │       ├── config.py          # Hook 配置
│   │       ├── registry.py        # Hook 注册器
│   │       ├── server.py          # Hook HTTP 服务器
│   │       └── strategy.py        # Hook 策略引擎
│   ├── application/
│   │   └── orchestrator.py        # 现有编排器
│   └── ...
├── config/
│   ├── default.yaml
│   ├── hooks.yaml                 # Hook 配置（新增）
│   └── models.yaml
```

---

## 10. 总结

### Hook 自动触发架构的关键设计

1. **HookGuard（守卫）**：防止无限递归的核心机制
2. **MemoryHook（主 Hook）**：实现 4 个关键 Hook 点
3. **ContextInjector（注入器）**：智能注入记忆到提示词
4. **HookServer（HTTP 服务）**：接收 Claude Code 的 Hook 调用
5. **HookRegistry（注册器）**：向 Claude Code 注册 Hook

### 自动触发流程

| 时机 | Hook | 动作 |
|------|------|------|
| 对话开始 | `on_conversation_start` | 初始化缓冲区 |
| 用户提问前 | `on_before_prompt` | 检索记忆 → 注入提示词 |
| AI 回答后 | `on_after_response` | 缓存消息 → 满足条件时保存 |
| 对话结束 | `on_conversation_end` | 保存所有缓冲消息 |

### 下一步实现任务

1. 实现 `HookGuard` 类
2. 实现 `MemoryHook` 类
3. 实现 `ContextInjector` 类
4. 实现 `HookServer` HTTP 服务器
5. 编写 Hook 配置文件
6. 创建初始化脚本
