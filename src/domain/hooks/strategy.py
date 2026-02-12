"""
Hook 策略引擎

定义 Hook 的触发策略，决定何时触发记忆检索和保存操作。
"""

import asyncio
import logging
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import List, Optional, Dict, Any, Tuple

logger = logging.getLogger(__name__)


class SaveTrigger(Enum):
    """保存触发策略"""
    EVERY_MESSAGE = "every_message"        # 每条消息
    EVERY_N_MESSAGES = "every_n_messages"  # 每隔 N 条
    ON_CONVERSATION_END = "on_end"         # 对话结束时
    SEMANTIC_CHANGE = "semantic_change"    # 话题变化时
    MANUAL = "manual"                      # 手动触发
    IMPORTANCE_BASED = "importance"        # 基于重要性评分


class RetrieveTrigger(Enum):
    """检索触发策略"""
    ALWAYS = "always"                      # 总是检索
    KEYWORD_MATCH = "keyword"              # 关键词匹配时
    CONFIDENCE_THRESHOLD = "confidence"    # 置信度低于阈值时
    SEMANTIC_SIMILARITY = "similarity"     # 语义相似度匹配
    MANUAL = "manual"                      # 手动触发


@dataclass
class HookStrategy:
    """Hook 策略配置"""

    # 保存策略
    save_trigger: SaveTrigger = SaveTrigger.EVERY_N_MESSAGES
    save_n_messages: int = 3
    save_importance_threshold: float = 0.5

    # 检索策略
    retrieve_trigger: RetrieveTrigger = RetrieveTrigger.ALWAYS
    retrieve_keywords: List[str] = field(default_factory=list)
    retrieve_confidence_threshold: float = 0.7
    retrieve_similarity_threshold: float = 0.6

    # 检索结果注入策略
    inject_as_system: bool = True          # 作为系统提示注入
    inject_as_user: bool = False           # 作为用户消息注入
    max_context_tokens: int = 1000         # 最大上下文 token 数

    # 语义变化检测
    semantic_change_threshold: float = 0.3  # 语义变化阈值

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "save_trigger": self.save_trigger.value,
            "save_n_messages": self.save_n_messages,
            "save_importance_threshold": self.save_importance_threshold,
            "retrieve_trigger": self.retrieve_trigger.value,
            "retrieve_keywords": self.retrieve_keywords,
            "retrieve_confidence_threshold": self.retrieve_confidence_threshold,
            "retrieve_similarity_threshold": self.retrieve_similarity_threshold,
            "inject_as_system": self.inject_as_system,
            "inject_as_user": self.inject_as_user,
            "max_context_tokens": self.max_context_tokens,
            "semantic_change_threshold": self.semantic_change_threshold
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "HookStrategy":
        """从字典创建"""
        return cls(
            save_trigger=SaveTrigger(data.get("save_trigger", "every_n_messages")),
            save_n_messages=data.get("save_n_messages", 3),
            save_importance_threshold=data.get("save_importance_threshold", 0.5),
            retrieve_trigger=RetrieveTrigger(data.get("retrieve_trigger", "always")),
            retrieve_keywords=data.get("retrieve_keywords", []),
            retrieve_confidence_threshold=data.get("retrieve_confidence_threshold", 0.7),
            retrieve_similarity_threshold=data.get("retrieve_similarity_threshold", 0.6),
            inject_as_system=data.get("inject_as_system", True),
            inject_as_user=data.get("inject_as_user", False),
            max_context_tokens=data.get("max_context_tokens", 1000),
            semantic_change_threshold=data.get("semantic_change_threshold", 0.3)
        )


class StrategyEngine:
    """
    策略引擎，决定何时触发 Hook

    根据配置的策略规则，智能判断是否应该触发检索或保存操作。
    """

    def __init__(self, strategy: HookStrategy):
        """
        初始化策略引擎

        Args:
            strategy: Hook 策略配置
        """
        self.strategy = strategy
        self._message_counts: Dict[str, int] = {}
        self._last_topics: Dict[str, str] = {}
        self._conversation_history: Dict[str, List[Dict]] = {}

        logger.info(f"[StrategyEngine] 初始化完成，策略: {strategy.save_trigger.value}/{strategy.retrieve_trigger.value}")

    def should_save(
        self,
        conversation_id: str,
        user_message: str,
        agent_response: str,
        importance_score: Optional[float] = None
    ) -> bool:
        """
        判断是否应该保存当前对话

        Args:
            conversation_id: 对话 ID
            user_message: 用户消息
            agent_response: 模型回复
            importance_score: 重要性评分（如果使用重要性策略）

        Returns:
            True 如果应该保存
        """
        trigger = self.strategy.save_trigger

        if trigger == SaveTrigger.EVERY_MESSAGE:
            return True

        elif trigger == SaveTrigger.EVERY_N_MESSAGES:
            count = self._message_counts.get(conversation_id, 0) + 1
            self._message_counts[conversation_id] = count

            if count % self.strategy.save_n_messages == 0:
                logger.debug(
                    f"[StrategyEngine] 消息计数达到阈值 "
                    f"({count}/{self.strategy.save_n_messages})，触发保存"
                )
                return True
            return False

        elif trigger == SaveTrigger.SEMANTIC_CHANGE:
            # 检测话题变化
            current_topic = self._extract_topic(user_message)
            last_topic = self._last_topics.get(conversation_id)

            if last_topic and current_topic != last_topic:
                logger.info(
                    f"[StrategyEngine] 检测到话题变化: {last_topic} -> {current_topic}"
                )
                self._last_topics[conversation_id] = current_topic
                return True

            self._last_topics[conversation_id] = current_topic
            return False

        elif trigger == SaveTrigger.IMPORTANCE_BASED:
            if importance_score is None:
                # 如果没有提供评分，使用默认判断
                return self._default_importance_check(user_message, agent_response)

            return importance_score >= self.strategy.save_importance_threshold

        elif trigger == SaveTrigger.ON_CONVERSATION_END:
            # 对话结束时才保存，这里返回 False，由 on_conversation_end 处理
            return False

        elif trigger == SaveTrigger.MANUAL:
            return False

        return False

    def should_retrieve(
        self,
        conversation_id: str,
        user_message: str,
        confidence: Optional[float] = None
    ) -> bool:
        """
        判断是否应该检索记忆

        Args:
            conversation_id: 对话 ID
            user_message: 用户消息
            confidence: 模型置信度（如果使用置信度策略）

        Returns:
            True 如果应该检索
        """
        trigger = self.strategy.retrieve_trigger

        if trigger == RetrieveTrigger.ALWAYS:
            return True

        elif trigger == RetrieveTrigger.KEYWORD_MATCH:
            if not self.strategy.retrieve_keywords:
                return False

            message_lower = user_message.lower()
            matched = any(
                kw.lower() in message_lower
                for kw in self.strategy.retrieve_keywords
            )

            if matched:
                logger.debug(
                    f"[StrategyEngine] 关键词匹配成功: {user_message[:50]}..."
                )
            return matched

        elif trigger == RetrieveTrigger.CONFIDENCE_THRESHOLD:
            if confidence is None:
                return True  # 没有置信度信息，默认检索

            if confidence < self.strategy.retrieve_confidence_threshold:
                logger.debug(
                    f"[StrategyEngine] 置信度低于阈值 "
                    f"({confidence:.2f} < {self.strategy.retrieve_confidence_threshold})"
                )
                return True
            return False

        elif trigger == RetrieveTrigger.SEMANTIC_SIMILARITY:
            # 需要与历史记录比较语义相似度
            # 这里简化为检查是否有历史记录
            history = self._conversation_history.get(conversation_id, [])
            return len(history) > 0

        elif trigger == RetrieveTrigger.MANUAL:
            return False

        return True

    def add_to_history(
        self,
        conversation_id: str,
        user_message: str,
        agent_response: str
    ):
        """
        添加到对话历史

        Args:
            conversation_id: 对话 ID
            user_message: 用户消息
            agent_response: 模型回复
        """
        if conversation_id not in self._conversation_history:
            self._conversation_history[conversation_id] = []

        self._conversation_history[conversation_id].append({
            "user": user_message,
            "agent": agent_response,
            "timestamp": datetime.now().isoformat()
        })

        # 限制历史记录长度
        max_history = 50
        if len(self._conversation_history[conversation_id]) > max_history:
            self._conversation_history[conversation_id] = \
                self._conversation_history[conversation_id][-max_history:]

    def get_history(
        self,
        conversation_id: str,
        limit: Optional[int] = None
    ) -> List[Dict[str, str]]:
        """
        获取对话历史

        Args:
            conversation_id: 对话 ID
            limit: 最大返回数量

        Returns:
            历史记录列表
        """
        history = self._conversation_history.get(conversation_id, [])
        if limit:
            return history[-limit:]
        return history

    def clear_history(self, conversation_id: str):
        """清空指定对话的历史"""
        if conversation_id in self._conversation_history:
            del self._conversation_history[conversation_id]
        if conversation_id in self._message_counts:
            del self._message_counts[conversation_id]
        if conversation_id in self._last_topics:
            del self._last_topics[conversation_id]

    def _extract_topic(self, message: str) -> str:
        """
        提取消息的主题（简化版）

        Args:
            message: 消息内容

        Returns:
            主题关键词
        """
        # 简化的主题提取：提取前几个有意义的关键词
        # 实际应用中可以使用更复杂的 NLP 方法

        # 移除标点符号
        cleaned = re.sub(r'[^\w\s\u4e00-\u9fff]', ' ', message)

        # 分词（中文按字，英文按词）
        words = []
        for word in cleaned.split():
            if len(word) > 1:  # 过滤单字符
                words.append(word.lower())

        # 取前 2 个关键词作为主题
        topic = "_".join(words[:2]) if words else "general"
        return topic

    def _default_importance_check(
        self,
        user_message: str,
        agent_response: str
    ) -> bool:
        """
        默认的重要性检查

        Args:
            user_message: 用户消息
            agent_response: 模型回复

        Returns:
            True 如果内容看起来重要
        """
        # 检查消息长度
        if len(user_message.strip()) < 10 and len(agent_response.strip()) < 30:
            return False

        # 检查是否包含提问
        question_patterns = [
            r'[?？]',  # 包含问号
            r'^(如何|怎么|怎样|为什么|是否|可以|能够)',  # 中文疑问词
            r'^(how|what|why|when|where|who|can|could|should)',  # 英文疑问词
        ]

        combined = f"{user_message} {agent_response}"
        has_question = any(re.search(p, combined, re.IGNORECASE) for p in question_patterns)

        # 检查是否包含代码
        has_code = bool(re.search(r'```|`[^`]+`', combined))

        # 检查是否包含技术关键词
        tech_keywords = [
            'API', '函数', 'function', 'class', '类',
            'bug', '错误', 'error', '异常', 'exception',
            '配置', 'config', '设置', 'setting'
        ]
        has_tech_keyword = any(kw in combined for kw in tech_keywords)

        # 综合判断
        return has_question or has_code or has_tech_keyword

    def reset_conversation(self, conversation_id: str):
        """
        重置对话状态

        Args:
            conversation_id: 对话 ID
        """
        self.clear_history(conversation_id)
        logger.debug(f"[StrategyEngine] 重置对话状态: {conversation_id}")

    def get_stats(self, conversation_id: str) -> Dict[str, Any]:
        """
        获取对话的统计信息

        Args:
            conversation_id: 对话 ID

        Returns:
            统计信息字典
        """
        return {
            "conversation_id": conversation_id,
            "message_count": self._message_counts.get(conversation_id, 0),
            "current_topic": self._last_topics.get(conversation_id, "unknown"),
            "history_length": len(self._conversation_history.get(conversation_id, []))
        }


class SmartTriggerStrategy(StrategyEngine):
    """
    智能触发策略

    基于对话内容和模型置信度，动态决定是否触发检索/保存。
    """

    def __init__(
        self,
        strategy: HookStrategy,
        embedding_service: Optional[Any] = None
    ):
        """
        初始化智能策略引擎

        Args:
            strategy: Hook 策略配置
            embedding_service: 嵌入服务（用于语义分析）
        """
        super().__init__(strategy)
        self.embedding_service = embedding_service

    async def should_retrieve(
        self,
        conversation_id: str,
        user_message: str,
        confidence: Optional[float] = None
    ) -> Tuple[bool, float]:
        """
        智能判断是否应该检索

        返回 (是否触发, 置信度)

        置信度计算基于：
        1. 消息复杂性（长度、关键词密度）
        2. 对话上下文（是否是新话题）
        3. 历史检索效果（之前的检索是否有效）

        Args:
            conversation_id: 对话 ID
            user_message: 用户消息
            confidence: 模型置信度

        Returns:
            (是否检索, 计算的置信度)
        """
        # 计算消息复杂性得分
        complexity = await self._calculate_complexity(user_message)

        # 检测话题变化
        topic_changed = self._detect_topic_change(conversation_id, user_message)

        # 历史检索效果（简化）
        history_effectiveness = self._get_history_effectiveness(conversation_id)

        # 综合决策
        retrieve_confidence = (
            complexity * 0.4 +
            (1.0 if topic_changed else 0.0) * 0.4 +
            history_effectiveness * 0.2
        )

        logger.debug(
            f"[SmartTrigger] 检索决策: 复杂性={complexity:.2f}, "
            f"话题变化={topic_changed}, "
            f"历史效果={history_effectiveness:.2f}, "
            f"综合置信度={retrieve_confidence:.2f}"
        )

        should_trigger = retrieve_confidence > 0.5
        return should_trigger, retrieve_confidence

    async def _calculate_complexity(self, message: str) -> float:
        """
        计算消息复杂性得分

        Args:
            message: 消息内容

        Returns:
            复杂性得分 (0-1)
        """
        score = 0.0

        # 长度得分 (最长 1000 字符)
        length_score = min(len(message) / 1000, 1.0) * 0.3
        score += length_score

        # 关键词密度
        tech_keywords = [
            'API', '函数', 'function', 'class', 'bug', 'error',
            '配置', 'config', '实现', 'implement', '设计', 'design'
        ]
        keyword_count = sum(1 for kw in tech_keywords if kw.lower() in message.lower())
        keyword_score = min(keyword_count / 5, 1.0) * 0.3
        score += keyword_score

        # 问句得分
        has_question = bool(re.search(r'[?？]|如何|怎么|为什么|how|what|why', message))
        if has_question:
            score += 0.2

        # 代码块得分
        has_code = bool(re.search(r'```|`[^`]+`', message))
        if has_code:
            score += 0.2

        return min(score, 1.0)

    def _detect_topic_change(
        self,
        conversation_id: str,
        current_message: str
    ) -> bool:
        """
        检测话题是否变化

        Args:
            conversation_id: 对话 ID
            current_message: 当前消息

        Returns:
            True 如果话题变化
        """
        current_topic = self._extract_topic(current_message)
        last_topic = self._last_topics.get(conversation_id)

        if last_topic is None:
            self._last_topics[conversation_id] = current_topic
            return True

        # 比较主题
        topic_changed = current_topic != last_topic

        if topic_changed:
            logger.debug(
                f"[SmartTrigger] 话题变化: {last_topic} -> {current_topic}"
            )
            self._last_topics[conversation_id] = current_topic

        return topic_changed

    def _get_history_effectiveness(self, conversation_id: str) -> float:
        """
        获取历史检索效果得分

        简化版：基于对话历史长度

        Args:
            conversation_id: 对话 ID

        Returns:
            效果得分 (0-1)
        """
        history_len = len(self._conversation_history.get(conversation_id, []))

        # 历史越多，检索可能越有效
        return min(history_len / 20, 1.0)

    async def calculate_importance(
        self,
        user_message: str,
        agent_response: str
    ) -> float:
        """
        计算对话重要性得分

        评分因素：
        1. 信息密度（代码、技术术语）
        2. 问题解决性质（问答对）
        3. 决策性内容（确定方案、做出选择）
        4. 独特性（与已有记忆的差异度）

        Args:
            user_message: 用户消息
            agent_response: 模型回复

        Returns:
            重要性得分 (0-1)
        """
        score = 0.0

        # 信息密度
        info_density = await self._calculate_info_density(user_message, agent_response)
        score += info_density * 0.3

        # 问题解决
        is_qa = self._is_qa_pair(user_message, agent_response)
        score += (1.0 if is_qa else 0.0) * 0.3

        # 决策性
        has_decision = self._has_decision(agent_response)
        score += (1.0 if has_decision else 0.0) * 0.2

        # 独特性（简化：内容长度）
        uniqueness = min(len(user_message + agent_response) / 500, 1.0) * 0.2
        score += uniqueness

        return min(score, 1.0)

    async def _calculate_info_density(
        self,
        user_message: str,
        agent_response: str
    ) -> float:
        """计算信息密度"""
        combined = user_message + " " + agent_response

        density = 0.0

        # 代码块
        if re.search(r'```[\s\S]*?```', combined):
            density += 0.4

        # 技术术语
        tech_terms = [
            'API', 'HTTP', 'JSON', 'SQL', '数据库', 'database',
            '算法', 'algorithm', '框架', 'framework'
        ]
        term_count = sum(1 for term in tech_terms if term.lower() in combined.lower())
        density += min(term_count / 5, 1.0) * 0.3

        # 数字和特殊符号（可能表示配置、参数）
        if re.search(r'\d+|[{}\[\]<>]', combined):
            density += 0.3

        return min(density, 1.0)

    def _is_qa_pair(self, user_message: str, agent_response: str) -> bool:
        """判断是否是问答对"""
        # 用户提问
        has_question = bool(re.search(
            r'[?？]|如何|怎么|为什么|是什么|how|what|why|what is',
            user_message
        ))

        # 模型给出实质性回答
        has_answer = len(agent_response.strip()) > 50

        return has_question and has_answer

    def _has_decision(self, agent_response: str) -> bool:
        """判断是否包含决策性内容"""
        decision_patterns = [
            r'(建议|推荐|选择|决定|使用)s*[:：]',
            r'(recommend|suggest|choose|decide|use)s*[:：]',
            r'^(是的|好的|可以|ok)',
            r'^(sure|yes|ok|correct)',
        ]

        return any(re.search(p, agent_response, re.IGNORECASE) for p in decision_patterns)


# 便捷函数

def create_default_strategy() -> HookStrategy:
    """创建默认的 Hook 策略"""
    return HookStrategy()


def create_aggressive_strategy() -> HookStrategy:
    """创建激进策略（更频繁的检索和保存）"""
    return HookStrategy(
        save_trigger=SaveTrigger.EVERY_MESSAGE,
        retrieve_trigger=RetrieveTrigger.ALWAYS,
        save_n_messages=1
    )


def create_conservative_strategy() -> HookStrategy:
    """创建保守策略（较少的检索和保存）"""
    return HookStrategy(
        save_trigger=SaveTrigger.EVERY_N_MESSAGES,
        retrieve_trigger=RetrieveTrigger.KEYWORD_MATCH,
        save_n_messages=5,
        retrieve_keywords=["记忆", "之前", "回顾", "remember", "recall"]
    )
