"""对话领域模型"""

from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from datetime import datetime
from enum import Enum


class MessageRole(Enum):
    """消息角色枚举"""
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


@dataclass
class Message:
    """消息模型"""
    id: str
    role: MessageRole
    content: str
    timestamp: float = field(default_factory=lambda: datetime.now().timestamp())
    metadata: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "id": self.id,
            "role": self.role.value,
            "content": self.content,
            "timestamp": self.timestamp,
            "metadata": self.metadata or {}
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Message":
        """从字典创建"""
        return cls(
            id=data["id"],
            role=MessageRole(data["role"]),
            content=data["content"],
            timestamp=data.get("timestamp", datetime.now().timestamp()),
            metadata=data.get("metadata")
        )


@dataclass
class ConversationMetadata:
    """对话元数据"""
    title: Optional[str] = None
    tags: List[str] = field(default_factory=list)
    created_at: float = field(default_factory=lambda: datetime.now().timestamp())
    updated_at: float = field(default_factory=lambda: datetime.now().timestamp())
    total_messages: int = 0
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class Conversation:
    """对话模型"""
    id: str
    messages: List[Message] = field(default_factory=list)
    metadata: ConversationMetadata = field(default_factory=ConversationMetadata)

    def add_message(self, message: Message):
        """添加消息"""
        self.messages.append(message)
        self.metadata.total_messages = len(self.messages)
        self.metadata.updated_at = datetime.now().timestamp()

    def get_last_n_messages(self, n: int) -> List[Message]:
        """获取最后 n 条消息"""
        return self.messages[-n:] if n < len(self.messages) else self.messages

    def get_messages_by_role(self, role: MessageRole) -> List[Message]:
        """根据角色获取消息"""
        return [msg for msg in self.messages if msg.role == role]

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "id": self.id,
            "messages": [msg.to_dict() for msg in self.messages],
            "metadata": {
                "title": self.metadata.title,
                "tags": self.metadata.tags,
                "created_at": self.metadata.created_at,
                "updated_at": self.metadata.updated_at,
                "total_messages": self.metadata.total_messages,
                "metadata": self.metadata.metadata
            }
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Conversation":
        """从字典创建"""
        metadata_data = data.get("metadata", {})
        metadata = ConversationMetadata(
            title=metadata_data.get("title"),
            tags=metadata_data.get("tags", []),
            created_at=metadata_data.get("created_at", datetime.now().timestamp()),
            updated_at=metadata_data.get("updated_at", datetime.now().timestamp()),
            total_messages=metadata_data.get("total_messages", 0),
            metadata=metadata_data.get("metadata", {})
        )

        messages = [
            Message.from_dict(msg_data)
            for msg_data in data.get("messages", [])
        ]

        return cls(
            id=data["id"],
            messages=messages,
            metadata=metadata
        )
