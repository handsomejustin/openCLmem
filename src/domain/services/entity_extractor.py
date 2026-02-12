"""
重要信息提取器

自动识别对话中的重要实体和信息，用于全局记忆。
"""

import logging
import re
from typing import List, Dict, Any, Optional
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class Entity:
    """提取的实体"""
    entity_type: str  # name, preference, project, etc.
    value: str
    confidence: float
    context: str


class EntityExtractor:
    """
    重要实体提取器

    从对话中提取重要信息，如用户名字、偏好设置、项目信息等。
    这些信息将被标记为全局记忆，跨对话共享。
    """

    # 实体提取模式
    PATTERNS = {
        "user_name": [
            r"(?:我叫|我的名字是|我是|称呼我|叫我)\s*([^，。！？\n]{1,20})",
            r"My\s+name\s+is\s+(\w+)",
            r"I\s+am\s+(\w+)",
            r"Call\s+me\s+(\w+)"
        ],
        "preference": [
            r"(?:我喜欢|我偏好|我倾向于)\s*([^，。！？\n]{1,50})",
            r"(?:不喜欢|讨厌)\s*([^，。！？\n]{1,50})",
            r"(?:希望|想要)\s*([^，。！？\n]{1,50})"
        ],
        "contact": [
            r"(?:邮箱|email|邮件)[是为]?\s*([\w.-]+@[\w.-]+)",
            r"(?:电话|手机|phone|tel)[是为]?\s*(\d{3,15})"
        ],
        "project": [
            r"(?:当前项目|正在做|项目名)[是为]?\s*([^，。！？\n]{1,50})",
            r"(?:工作在|repository|repo)[是为]?\s*([\w-]+)"
        ],
        "role": [
            r"(?:我是|职业是|工作)\s*([^，。！？\n]{1,30})\s*(?:工程师|开发者|设计师|PM|经理)"
        ]
    }

    # 需要标记为全局记忆的实体类型
    GLOBAL_ENTITY_TYPES = {
        "user_name",
        "preference",
        "contact"
    }

    def __init__(self):
        """初始化提取器"""
        # 编译正则表达式
        self.compiled_patterns = {}
        for entity_type, patterns in self.PATTERNS.items():
            self.compiled_patterns[entity_type] = [
                re.compile(pattern, re.IGNORECASE)
                for pattern in patterns
            ]

        logger.info(f"[EntityExtractor] 初始化完成，支持 {len(self.PATTERNS)} 种实体类型")

    def extract_entities(
        self,
        user_message: str,
        agent_response: str = ""
    ) -> List[Entity]:
        """
        从对话中提取重要实体

        Args:
            user_message: 用户消息
            agent_response: 模型回复（可选）

        Returns:
            提取到的实体列表
        """
        entities = []

        # 合并用户和助手的消息进行分析
        text_to_analyze = f"{user_message}\n{agent_response}"

        for entity_type, patterns in self.compiled_patterns.items():
            for pattern in patterns:
                matches = pattern.finditer(text_to_analyze)
                for match in matches:
                    value = match.group(1).strip()

                    # 基本验证
                    if not self._is_valid_entity(entity_type, value):
                        continue

                    # 计算置信度（基于匹配质量）
                    confidence = self._calculate_confidence(
                        entity_type, value, match.group(0)
                    )

                    # 获取上下文
                    context = self._get_context(text_to_analyze, match.start(), match.end())

                    entities.append(Entity(
                        entity_type=entity_type,
                        value=value,
                        confidence=confidence,
                        context=context
                    ))

        # 去重和排序
        entities = self._deduplicate_entities(entities)
        entities.sort(key=lambda e: e.confidence, reverse=True)

        if entities:
            logger.info(
                f"[EntityExtractor] 提取到 {len(entities)} 个实体: "
                f"{[e.entity_type for e in entities]}"
            )

        return entities

    def is_global_memory(self, entities: List[Entity]) -> bool:
        """
        判断是否应该标记为全局记忆

        Args:
            entities: 提取到的实体列表

        Returns:
            是否为全局记忆
        """
        # 如果有任何全局类型实体，则标记为全局记忆
        for entity in entities:
            if entity.entity_type in self.GLOBAL_ENTITY_TYPES:
                return True

        return False

    def get_global_memory_tags(self, entities: List[Entity]) -> List[str]:
        """
        获取全局记忆标签

        Args:
            entities: 实体列表

        Returns:
            标签列表
        """
        tags = set()

        for entity in entities:
            if entity.entity_type in self.GLOBAL_ENTITY_TYPES:
                # 根据实体类型生成标签
                if entity.entity_type == "user_name":
                    tags.add("用户信息:名字")
                    tags.add(f"用户名字:{entity.value}")
                elif entity.entity_type == "preference":
                    tags.add("用户信息:偏好")
                elif entity.entity_type == "contact":
                    tags.add("用户信息:联系方式")

        return list(tags)

    def _is_valid_entity(self, entity_type: str, value: str) -> bool:
        """验证实体值是否有效"""
        if not value or len(value.strip()) == 0:
            return False

        # 长度检查
        if len(value) > 100:
            return False

        # 特定类型的验证
        if entity_type == "user_name":
            # 排除一些明显不是名字的词
            invalid_names = {"用户", "user", "助手", "assistant", "系统", "AI", "什么", "谁"}
            if value.lower() in invalid_names:
                return False

        return True

    def _calculate_confidence(
        self,
        entity_type: str,
        value: str,
        full_match: str
    ) -> float:
        """
        计算实体置信度

        Args:
            entity_type: 实体类型
            value: 提取的值
            full_match: 完整匹配文本

        Returns:
            置信度分数 (0-1)
        """
        confidence = 0.5  # 基础分数

        # 基于实体类型调整
        if entity_type == "user_name":
            confidence += 0.2
        elif entity_type == "preference":
            confidence += 0.1

        # 基于匹配模式质量调整
        if "我叫" in full_match or "我的名字是" in full_match:
            confidence += 0.2
        elif "My name is" in full_match or "I am" in full_match:
            confidence += 0.3

        # 基于值的特征调整
        if entity_type == "user_name":
            # 名字通常是 2-10 个字符
            if 2 <= len(value) <= 10:
                confidence += 0.1

        return min(confidence, 1.0)

    def _get_context(
        self,
        text: str,
        start: int,
        end: int,
        context_length: int = 50
    ) -> str:
        """
        获取实体上下文

        Args:
            text: 完整文本
            start: 匹配开始位置
            end: 匹配结束位置
            context_length: 上下文长度

        Returns:
            上下文文本
        """
        context_start = max(0, start - context_length)
        context_end = min(len(text), end + context_length)

        context = text[context_start:context_end]

        # 如果不是从开头开始，添加省略号
        if context_start > 0:
            context = "..." + context

        # 如果不是到结尾，添加省略号
        if context_end < len(text):
            context = context + "..."

        return context.strip()

    def _deduplicate_entities(self, entities: List[Entity]) -> List[Entity]:
        """
        去重实体

        Args:
            entities: 实体列表

        Returns:
            去重后的实体列表
        """
        seen = set()
        deduplicated = []

        for entity in entities:
            # 创建唯一键
            key = f"{entity.entity_type}:{entity.value.lower()}"

            if key not in seen:
                seen.add(key)
                deduplicated.append(entity)

        return deduplicated


# 便捷函数

def extract_global_entities(
    user_message: str,
    agent_response: str = ""
) -> tuple[List[Entity], bool, List[str]]:
    """
    便捷函数：提取实体并判断是否为全局记忆

    Args:
        user_message: 用户消息
        agent_response: 模型回复

    Returns:
        (实体列表, 是否全局记忆, 标签列表)
    """
    extractor = EntityExtractor()
    entities = extractor.extract_entities(user_message, agent_response)
    is_global = extractor.is_global_memory(entities)
    tags = extractor.get_global_memory_tags(entities) if is_global else []

    return entities, is_global, tags
