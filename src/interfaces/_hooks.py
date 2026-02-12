"""
Claude Code Hook 集成层

本模块实现了与 Claude Code Hook 机制的集成，支持自动记忆检索和保存。
"""

import asyncio
import logging
import re
import uuid
from dataclasses import dataclass, field
from typing import Optional, Dict, Any, List, Callable
from datetime import datetime

logger = logging.getLogger(__name__)


@dataclass
class HookContext:
    """Hook 上下文，包含 Hook 触发时的所有信息"""
    conversation_id: str
    user_message: str
    agent_response: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)
    hook_chain_id: Optional[str] = None
    timestamp: float = field(default_factory=lambda: datetime.now().timestamp())

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "conversation_id": self.conversation_id,
            "user_message": self.user_message,
            "agent_response": self.agent_response,
            "metadata": self.metadata,
            "hook_chain_id": self.hook_chain_id,
            "timestamp": self.timestamp
        }


class HookGuard:
    """
    Hook 防护机制，防止无限循环

    通过追踪 Hook 调用深度和链 ID，防止 Hook 触发导致的无限递归。
    """

    # 类级别的状态追踪
    _in_hook_context: bool = False
    _hook_chain_id: Optional[str] = None
    _hook_depth: int = 0
    _max_hook_depth: int = 2

    @classmethod
    def enter_hook(cls) -> str:
        """
        进入 Hook 上下文

        Returns:
            Hook 链 ID，用于追踪整个 Hook 调用链
        """
        if not cls._in_hook_context:
            # 新的 Hook 链
            cls._in_hook_context = True
            cls._hook_chain_id = str(uuid.uuid4())
            cls._hook_depth = 1
            logger.debug(f"[HookGuard] 进入新的 Hook 链: {cls._hook_chain_id}")
        else:
            # 已在 Hook 链中，增加深度
            cls._hook_depth += 1
            logger.debug(f"[HookGuard] Hook 深度增加到: {cls._hook_depth}")

        return cls._hook_chain_id

    @classmethod
    def exit_hook(cls):
        """退出 Hook 上下文"""
        cls._hook_depth -= 1

        if cls._hook_depth <= 0:
            logger.debug(f"[HookGuard] 退出 Hook 链: {cls._hook_chain_id}")
            cls._in_hook_context = False
            cls._hook_chain_id = None
            cls._hook_depth = 0

    @classmethod
    def is_in_hook(cls) -> bool:
        """检查是否当前处于 Hook 上下文中"""
        return cls._in_hook_context

    @classmethod
    def get_hook_chain_id(cls) -> Optional[str]:
        """获取当前 Hook 链 ID"""
        return cls._hook_chain_id

    @classmethod
    def get_hook_depth(cls) -> int:
        """获取当前 Hook 深度"""
        return cls._hook_depth

    @classmethod
    def can_enter_hook(cls) -> bool:
        """
        检查是否可以进入 Hook（防止无限循环）

        Returns:
            True 如果可以进入 Hook，False 如果已达到最大深度
        """
        if cls._hook_depth >= cls._max_hook_depth:
            logger.warning(
                f"[HookGuard] 已达到最大 Hook 深度 ({cls._max_hook_depth})，阻止进入"
            )
            return False
        return True

    @classmethod
    def set_max_hook_depth(cls, max_depth: int):
        """设置最大 Hook 深度"""
        if max_depth is None:
            max_depth = 3  # 默认值
        if max_depth < 1:
            raise ValueError("最大 Hook 深度必须 >= 1")
        cls._max_hook_depth = max_depth


class ContextInjector:
    """
    上下文注入器

    负责将检索到的记忆上下文以不同方式注入到对话中。
    """

    @staticmethod
    def inject_as_system(context: str, max_tokens: Optional[int] = None) -> str:
        """
        作为系统提示注入

        Args:
            context: 检索到的记忆上下文
            max_tokens: 最大 token 数限制（可选）

        Returns:
            注入后的系统提示文本
        """
        system_prompt = """以下是相关的历史记忆，可能对你回答有帮助：

{context}

请基于这些记忆和用户的当前问题，提供准确的回答。如果记忆中的信息与当前问题相关，请引用记忆内容。"""

        result = system_prompt.format(context=context)

        if max_tokens:
            # 简单的 token 估算（中文约 1.5 字符 = 1 token）
            estimated_tokens = len(result) // 1.5
            if estimated_tokens > max_tokens:
                # 截断上下文
                context_max_len = int(len(context) * (max_tokens / estimated_tokens))
                result = system_prompt.format(context=context[:context_max_len] + "...")

        return result

    @staticmethod
    def inject_as_inline(context: str, user_message: str) -> str:
        """
        作为内联注释注入

        Args:
            context: 检索到的记忆上下文
            user_message: 用户原始消息

        Returns:
            注入后的完整消息
        """
        return f"""[相关记忆]
{context}

[用户输入]
{user_message}"""

    @staticmethod
    def inject_as_metadata(context: str) -> Dict[str, Any]:
        """
        作为元数据注入

        某些模型支持通过元数据传递上下文。

        Args:
            context: 检索到的记忆上下文

        Returns:
            元数据字典
        """
        return {
            "memory_context": context,
            "memory_enabled": True,
            "memory_injected_at": datetime.now().isoformat()
        }

    @staticmethod
    def inject_compact(
        context: List[Dict[str, Any]],
        format: str = "system"
    ) -> str | Dict[str, Any]:
        """
        紧凑格式注入

        Args:
            context: 检索结果列表，每个包含 content, score 等
            format: 注入格式 (system | inline | metadata)

        Returns:
            根据格式返回字符串或字典
        """
        # 构建紧凑的上下文
        context_parts = []
        for i, item in enumerate(context, 1):
            content = item.get("content", "")[:200]
            score = item.get("score", 0)
            context_parts.append(
                f"[记忆 {i}] (相关度: {score:.2f}) {content}..."
            )

        compact_context = "\n".join(context_parts)

        if format == "system":
            return ContextInjector.inject_as_system(compact_context)
        elif format == "inline":
            return ContextInjector.inject_as_inline(compact_context, "[当前问题]")
        elif format == "metadata":
            return ContextInjector.inject_as_metadata(compact_context)

        return compact_context


@dataclass
class HookConfig:
    """Hook 配置"""

    # 自动检索配置
    auto_retrieve: bool = True
    retrieve_top_k: int = 5
    retrieve_score_threshold: float = 0.5
    retrieve_max_tokens: int = 1000

    # 自动保存配置
    auto_save: bool = True
    save_threshold: int = 3  # 每隔 N 条消息保存一次

    # 上下文注入配置
    inject_mode: str = "system"  # system | inline | metadata
    inject_position: str = "before"  # before | after

    # 防护配置
    max_hook_depth: int = 2
    hook_timeout: float = 5.0  # Hook 执行超时时间（秒）

    # 跳过规则
    skip_short_messages: bool = True
    min_message_length: int = 10


class MemoryHook:
    """
    记忆 Hook 处理器

    实现 Claude Code 的 Hook 机制，自动触发记忆的检索和保存操作。
    """

    def __init__(
        self,
        retrieval_service: Optional[Any] = None,
        indexing_service: Optional[Any] = None,
        config: Optional[HookConfig] = None,
        entity_extractor: Optional[Any] = None
    ):
        """
        初始化 MemoryHook

        Args:
            retrieval_service: 检索服务实例
            indexing_service: 索引服务实例
            config: Hook 配置
            entity_extractor: 实体提取器（用于识别全局记忆）
        """
        self.retrieval = retrieval_service
        self.indexing = indexing_service
        self.config = config or HookConfig()
        self.entity_extractor = entity_extractor

        # 设置 Hook 防护的最大深度
        HookGuard.set_max_hook_depth(self.config.max_hook_depth)

        # 消息计数器（用于 save_threshold）
        self._message_counts: Dict[str, int] = {}

        # 对话历史缓存 - 用于在对话结束时保存未通过 on_agent_response 保存的对话
        # 格式: {conversation_id: [(user_message, agent_response), ...]}
        self._pending_conversations: Dict[str, List[tuple]] = {}

        # 统计信息
        self._stats = {
            "retrieve_triggered": 0,
            "retrieve_success": 0,
            "retrieve_failed": 0,
            "save_triggered": 0,
            "save_success": 0,
            "save_skipped": 0,
            "global_memories": 0
        }

        logger.info(f"[MemoryHook] 初始化完成，配置: {self.config}")

    async def on_user_prompt(
        self,
        conversation_id: str,
        user_message: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Optional[str]:
        """
        用户输入 Hook - 自动检索相关记忆

        当用户输入消息时，自动检索相关的历史记忆并注入到对话上下文中。

        Args:
            conversation_id: 对话 ID
            user_message: 用户输入的消息
            metadata: 额外的元数据

        Returns:
            检索到的记忆上下文（将被注入到系统提示中），如果没有相关记忆则返回 None
        """
        if not self.config.auto_retrieve:
            return None

        # 记录对话到缓存（用于在对话结束时保存未通过 on_agent_response 保存的对话）
        if conversation_id and self.config.auto_save:
            if conversation_id not in self._pending_conversations:
                self._pending_conversations[conversation_id] = []
            # 记录用户消息，等待可能的 agent_response
            self._pending_conversations[conversation_id].append((user_message, ""))

        # 检查是否可以进入 Hook（防止无限循环）
        if not HookGuard.can_enter_hook():
            logger.debug("[MemoryHook] 无法进入 Hook（已达最大深度）")
            return None

        # 进入 Hook 上下文
        hook_chain_id = HookGuard.enter_hook()

        try:
            # 添加超时控制
            async def _retrieve():
                self._stats["retrieve_triggered"] += 1

                if not self.retrieval:
                    logger.warning("[MemoryHook] 检索服务未配置")
                    return None

                # 执行检索 - 同时检索当前对话记忆和全局记忆
                results = await self.retrieval.retrieve_with_global(
                    query=user_message,
                    conversation_id=conversation_id,
                    top_k=self.config.retrieve_top_k,
                    score_threshold=self.config.retrieve_score_threshold
                )

                if not results:
                    logger.debug(f"[MemoryHook] 未找到相关记忆 (conversation: {conversation_id})")
                    return None

                self._stats["retrieve_success"] += 1
                logger.info(
                    f"[MemoryHook] 检索到 {len(results)} 条相关记忆 "
                    f"(conversation: {conversation_id})"
                )

                # 构建上下文
                context_results = [
                    {
                        "content": r.get("content", ""),
                        "score": r.get("score", 0),
                        "metadata": r.get("metadata", {})
                    }
                    for r in results
                ]

                # 根据配置选择注入模式
                injector = ContextInjector()
                if self.config.inject_mode == "system":
                    return injector.inject_compact(context_results, "system")
                elif self.config.inject_mode == "inline":
                    return injector.inject_compact(context_results, "inline")
                elif self.config.inject_mode == "metadata":
                    # 元数据模式返回字典，调用方需要处理
                    return injector.inject_compact(context_results, "metadata")

                return injector.inject_compact(context_results)

            # 带超时的执行
            context = await asyncio.wait_for(
                _retrieve(),
                timeout=self.config.hook_timeout
            )

            return context

        except asyncio.TimeoutError:
            self._stats["retrieve_failed"] += 1
            logger.error(f"[MemoryHook] 检索超时 (>{self.config.hook_timeout}s)")
            return None

        except Exception as e:
            self._stats["retrieve_failed"] += 1
            logger.error(f"[MemoryHook] 检索失败: {e}", exc_info=True)
            return None

        finally:
            # 退出 Hook 上下文
            HookGuard.exit_hook()

    async def on_agent_response(
        self,
        conversation_id: str,
        user_message: str,
        agent_response: str,
        metadata: Optional[Dict[str, Any]] = None
    ):
        """
        模型输出 Hook - 决定是否保存记忆

        当模型回复后，根据配置决定是否将这段对话保存到记忆中。

        Args:
            conversation_id: 对话 ID
            user_message: 用户输入的消息
            agent_response: 模型的回复
            metadata: 额外的元数据
        """
        # 更新缓存中的对话（添加 agent_response）
        if conversation_id in self._pending_conversations:
            # 找到最后一个 user_message 匹配的条目并更新其 agent_response
            for i in range(len(self._pending_conversations[conversation_id]) - 1, -1, -1):
                cached_user_msg, _ = self._pending_conversations[conversation_id][i]
                if cached_user_msg == user_message:
                    # 更新最后一个匹配的条目
                    self._pending_conversations[conversation_id][i] = (user_message, agent_response)
                    break

        if not self.config.auto_save:
            return

        # 首先提取实体并判断是否为全局记忆
        is_global = False
        global_tags = []
        if self.entity_extractor:
            try:
                entities = self.entity_extractor.extract_entities(
                    user_message, agent_response
                )
                is_global = self.entity_extractor.is_global_memory(entities)
                global_tags = self.entity_extractor.get_global_memory_tags(entities)

                if is_global:
                    self._stats["global_memories"] += 1
                    logger.info(
                        f"[MemoryHook] 检测到全局记忆: {global_tags}"
                    )
            except Exception as e:
                logger.warning(f"[MemoryHook] 实体提取失败: {e}")

        # 全局记忆立即保存，跳过其他检查
        if is_global:
            logger.debug("[MemoryHook] 全局记忆，立即保存")
        else:
            # 检查是否应该保存
            if not self._should_save(user_message, agent_response):
                self._stats["save_skipped"] += 1
                logger.debug("[MemoryHook] 跳过保存（不符合保存条件）")
                return

            # 检查消息计数阈值
            count = self._message_counts.get(conversation_id, 0) + 1
            if count < self.config.save_threshold:
                self._message_counts[conversation_id] = count
                logger.debug(
                    f"[MemoryHook] 消息计数: {count}/{self.config.save_threshold}，"
                    f"暂不保存"
                )
                return

            # 重置计数器
            self._message_counts[conversation_id] = 0

        # 进入 Hook 上下文
        hook_chain_id = HookGuard.enter_hook()

        try:
            self._stats["save_triggered"] += 1

            if not self.indexing:
                logger.warning("[MemoryHook] 索引服务未配置")
                return

            # 构建 metadata - 过滤空列表（ChromaDB 不允许空列表值）
            doc_metadata = {
                **(metadata or {}),
                "hook_chain_id": hook_chain_id,
                "is_hook_generated": HookGuard.is_in_hook(),
                "is_global": is_global,
                "timestamp": datetime.now().isoformat()
            }
            # 只有当 global_tags 非空时才添加到 metadata
            if global_tags:
                doc_metadata["global_tags"] = global_tags

            # 构建文档
            document = {
                "conversation_id": conversation_id,
                "user_message": user_message,
                "agent_response": agent_response,
                "is_global": is_global,
                "metadata": doc_metadata
            }

            # 异步保存
            await self.indexing.index_conversation([document])

            self._stats["save_success"] += 1
            logger.info(f"[MemoryHook] 已保存对话记忆 (conversation: {conversation_id})")

            # 从缓存中移除已保存的对话
            if conversation_id in self._pending_conversations:
                # 找到并移除刚保存的对话
                self._pending_conversations[conversation_id] = [
                    (um, ar) for um, ar in self._pending_conversations[conversation_id]
                    if not (um == user_message and ar == agent_response)
                ]

        except Exception as e:
            self._stats["save_failed"] = self._stats.get("save_failed", 0) + 1
            logger.error(f"[MemoryHook] 保存失败: {e}", exc_info=True)

        finally:
            HookGuard.exit_hook()

    async def on_conversation_end(
        self,
        conversation_id: str
    ):
        """
        对话结束 Hook - 执行最终处理

        Args:
            conversation_id: 对话 ID
        """
        logger.info(f"[MemoryHook] 对话结束 (conversation: {conversation_id})")

        # 保存所有未保存的对话（通过 on_agent_response 保存的对话不在缓存中）
        if conversation_id in self._pending_conversations and self.config.auto_save:
            pending = self._pending_conversations[conversation_id]

            if pending and self.indexing:
                for user_msg, agent_resp in pending:
                    try:
                        document = {
                            "conversation_id": conversation_id,
                            "user_message": user_msg,
                            "agent_response": agent_resp,
                            "is_global": False,
                            "metadata": {
                                "saved_at_end": True,
                                "timestamp": datetime.now().isoformat()
                            }
                        }

                        # 跳过过短的消息
                        if len(user_msg.strip()) >= self.config.min_message_length:
                            await self.indexing.index_conversation([document])
                            logger.info(f"[MemoryHook] 对话结束时保存记忆 (conversation: {conversation_id})")
                    except Exception as e:
                        logger.error(f"[MemoryHook] 对话结束时保存失败: {e}", exc_info=True)

        # 清理消息计数器
        if conversation_id in self._message_counts:
            del self._message_counts[conversation_id]

        # 清理缓存
        if conversation_id in self._pending_conversations:
            del self._pending_conversations[conversation_id]

    def _should_save(self, user_message: str, agent_response: str) -> bool:
        """
        决策函数：判断是否应该保存这段对话

        避免保存无意义的内容：
        - 过短的消息
        - 纯粹的确认/问候
        - 命令输出

        Args:
            user_message: 用户消息
            agent_response: 模型回复

        Returns:
            True 如果应该保存，False 否则
        """
        # 检查消息长度
        if self.config.skip_short_messages:
            user_len = len(user_message.strip())
            agent_len = len(agent_response.strip())

            if user_len < self.config.min_message_length and \
               agent_len < self.config.min_message_length * 2:
                return False

        # 过滤规则：跳过纯确认类消息
        skip_patterns = [
            r"^(好的|嗯|是的|OK|ok|okay)$",
            r"^(谢谢|感谢|thank)$",
            r"^(继续|continue|next)$",
            r"^(明白|了解|got[ ]+it)$",
        ]

        combined = f"{user_message.strip()} {agent_response.strip()}"

        for pattern in skip_patterns:
            if re.match(pattern, combined, re.IGNORECASE):
                return False

        return True

    def get_stats(self) -> Dict[str, int]:
        """获取 Hook 统计信息"""
        return self._stats.copy()

    def reset_stats(self):
        """重置统计信息"""
        self._stats = {
            "retrieve_triggered": 0,
            "retrieve_success": 0,
            "retrieve_failed": 0,
            "save_triggered": 0,
            "save_success": 0,
            "save_skipped": 0
        }

    def update_config(self, **kwargs):
        """
        更新 Hook 配置

        Args:
            **kwargs: 要更新的配置项
        """
        for key, value in kwargs.items():
            if hasattr(self.config, key):
                setattr(self.config, key, value)
                logger.info(f"[MemoryHook] 配置更新: {key} = {value}")
            else:
                logger.warning(f"[MemoryHook] 未知的配置项: {key}")


# 便捷函数

async def retrieve_memory_context(
    conversation_id: str,
    user_message: str,
    retrieval_service,
    config: Optional[HookConfig] = None
) -> Optional[str]:
    """
    便捷函数：检索记忆上下文

    Args:
        conversation_id: 对话 ID
        user_message: 用户消息
        retrieval_service: 检索服务
        config: Hook 配置

    Returns:
        检索到的上下文，或 None
    """
    hook = MemoryHook(retrieval_service=retrieval_service, config=config)
    return await hook.on_user_prompt(conversation_id, user_message)


async def save_conversation_memory(
    conversation_id: str,
    user_message: str,
    agent_response: str,
    indexing_service,
    config: Optional[HookConfig] = None
) -> bool:
    """
    便捷函数：保存对话记忆

    Args:
        conversation_id: 对话 ID
        user_message: 用户消息
        agent_response: 模型回复
        indexing_service: 索引服务
        config: Hook 配置

    Returns:
        是否成功保存
    """
    hook = MemoryHook(indexing_service=indexing_service, config=config)
    await hook.on_agent_response(conversation_id, user_message, agent_response)
    return hook.get_stats()["save_success"] > 0
