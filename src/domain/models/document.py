"""文档领域模型"""

from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from datetime import datetime
from enum import Enum


class DocumentType(Enum):
    """文档类型枚举"""
    MESSAGE = "message"       # 对话消息
    SUMMARY = "summary"       # 摘要
    FACT = "fact"            # 事实
    CODE = "code"            # 代码片段
    NOTE = "note"            # 笔记


@dataclass
class Document:
    """文档模型"""
    id: str
    content: str
    doc_type: DocumentType = DocumentType.MESSAGE
    conversation_id: Optional[str] = None
    message_id: Optional[str] = None
    created_at: float = field(default_factory=lambda: datetime.now().timestamp())
    updated_at: float = field(default_factory=lambda: datetime.now().timestamp())
    embedding: Optional[List[float]] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def update_content(self, new_content: str):
        """更新内容"""
        self.content = new_content
        self.updated_at = datetime.now().timestamp()
        # 清除嵌入，需要重新生成
        self.embedding = None

    def add_metadata(self, key: str, value: Any):
        """添加元数据"""
        self.metadata[key] = value
        self.updated_at = datetime.now().timestamp()

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "id": self.id,
            "content": self.content,
            "doc_type": self.doc_type.value,
            "conversation_id": self.conversation_id,
            "message_id": self.message_id,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "embedding": self.embedding,
            "metadata": self.metadata
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Document":
        """从字典创建"""
        return cls(
            id=data["id"],
            content=data["content"],
            doc_type=DocumentType(data.get("doc_type", DocumentType.MESSAGE.value)),
            conversation_id=data.get("conversation_id"),
            message_id=data.get("message_id"),
            created_at=data.get("created_at", datetime.now().timestamp()),
            updated_at=data.get("updated_at", datetime.now().timestamp()),
            embedding=data.get("embedding"),
            metadata=data.get("metadata", {})
        )
