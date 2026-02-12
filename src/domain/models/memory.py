"""记忆领域模型"""

from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from datetime import datetime
from enum import Enum


class MemoryType(Enum):
    """记忆类型枚举"""
    FACTUAL = "factual"        # 事实性记忆
    PROCEDURAL = "procedural"  # 程序性记忆
    SEMANTIC = "semantic"      # 语义记忆
    EPISODIC = "episodic"      # 情景记忆


@dataclass
class Memory:
    """记忆模型"""
    id: str
    content: str
    conversation_id: str
    memory_type: MemoryType = MemoryType.SEMANTIC
    importance: float = 0.5  # 重要性分数 0-1
    access_count: int = 0    # 访问次数
    last_accessed: float = field(default_factory=lambda: datetime.now().timestamp())
    created_at: float = field(default_factory=lambda: datetime.now().timestamp())
    embedding: Optional[List[float]] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def update_access(self):
        """更新访问信息"""
        self.access_count += 1
        self.last_accessed = datetime.now().timestamp()

    def calculate_recency_score(self, decay_factor: float = 0.1) -> float:
        """计算时间衰减分数

        Args:
            decay_factor: 衰减因子

        Returns:
            衰减后的分数
        """
        now = datetime.now().timestamp()
        days_ago = (now - self.last_accessed) / 86400
        return self.importance * (decay_factor ** days_ago)

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "id": self.id,
            "content": self.content,
            "conversation_id": self.conversation_id,
            "memory_type": self.memory_type.value,
            "importance": self.importance,
            "access_count": self.access_count,
            "last_accessed": self.last_accessed,
            "created_at": self.created_at,
            "embedding": self.embedding,
            "metadata": self.metadata
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Memory":
        """从字典创建"""
        return cls(
            id=data["id"],
            content=data["content"],
            conversation_id=data["conversation_id"],
            memory_type=MemoryType(data.get("memory_type", MemoryType.SEMANTIC.value)),
            importance=data.get("importance", 0.5),
            access_count=data.get("access_count", 0),
            last_accessed=data.get("last_accessed", datetime.now().timestamp()),
            created_at=data.get("created_at", datetime.now().timestamp()),
            embedding=data.get("embedding"),
            metadata=data.get("metadata", {})
        )


@dataclass
class MemoryContext:
    """记忆上下文，用于构建检索结果"""
    query: str
    memories: List[Memory] = field(default_factory=list)
    total_tokens: int = 0
    truncated: bool = False

    def format_as_text(self, max_length: int = 2000) -> str:
        """格式化为文本上下文

        Args:
            max_length: 最大长度

        Returns:
            格式化的文本
        """
        context_parts = ["# 相关记忆\n"]

        current_length = len(context_parts[0])
        added_memories = []

        for memory in self.memories:
            memory_text = f"- {memory.content}\n"
            if current_length + len(memory_text) > max_length:
                self.truncated = True
                break
            context_parts.append(memory_text)
            current_length += len(memory_text)
            added_memories.append(memory)

        self.memories = added_memories
        self.total_tokens = current_length

        if self.truncated:
            context_parts.append("\n... (部分记忆已省略)")

        return "".join(context_parts)
