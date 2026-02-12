"""文档切片服务"""

import re
from typing import List, Optional
from dataclasses import dataclass
from datetime import datetime


@dataclass
class Chunk:
    """文档切片"""
    content: str
    start_index: int
    end_index: int
    metadata: Optional[dict] = None


class DocumentChunker:
    """文档切片器，支持多种切片策略"""

    def __init__(
        self,
        chunk_size: int = 500,
        chunk_overlap: int = 50,
        separator: str = "\n\n"
    ):
        """
        Args:
            chunk_size: 每个切片的最大字符数
            chunk_overlap: 切片之间的重叠字符数
            separator: 切片分隔符
        """
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.separator = separator

    def chunk(self, text: str, metadata: Optional[dict] = None) -> List[Chunk]:
        """将文本切分为多个块

        Args:
            text: 输入文本
            metadata: 可选的元数据

        Returns:
            切片列表
        """
        if not text:
            return []

        # 先按分隔符分割
        splits = re.split(rf"{re.escape(self.separator)}", text)
        splits = [s.strip() for s in splits if s.strip()]

        chunks = []
        current_chunk = ""
        start_idx = 0

        for split in splits:
            # 如果当前块加上新分割后超过大小限制
            if len(current_chunk) + len(split) > self.chunk_size and current_chunk:
                # 保存当前块
                chunks.append(Chunk(
                    content=current_chunk.strip(),
                    start_index=start_idx,
                    end_index=start_idx + len(current_chunk),
                    metadata=metadata
                ))

                # 开始新块，保留重叠部分
                overlap_text = current_chunk[-self.chunk_overlap:] if self.chunk_overlap > 0 else ""
                current_chunk = overlap_text + self.separator + split
                start_idx += len(current_chunk) - len(overlap_text) - len(split)
            else:
                if current_chunk:
                    current_chunk += self.separator + split
                else:
                    current_chunk = split
                    start_idx = 0

        # 添加最后一个块
        if current_chunk.strip():
            chunks.append(Chunk(
                content=current_chunk.strip(),
                start_index=start_idx,
                end_index=start_idx + len(current_chunk),
                metadata=metadata
            ))

        return chunks


class ConversationMessageChunker:
    """专门处理对话消息的切片器"""

    def __init__(self, chunker: DocumentChunker):
        """
        Args:
            chunker: 底层文档切片器
        """
        self.chunker = chunker

    def chunk_message(
        self,
        role: str,
        content: str,
        conversation_id: str,
        message_id: str,
        timestamp: Optional[float] = None
    ) -> List[Chunk]:
        """切分单条消息

        Args:
            role: 角色（user/assistant）
            content: 消息内容
            conversation_id: 对话 ID
            message_id: 消息 ID
            timestamp: 时间戳

        Returns:
            切片列表
        """
        # 为消息添加上下文元数据
        metadata = {
            "role": role,
            "conversation_id": conversation_id,
            "message_id": message_id,
            "timestamp": timestamp or datetime.now().timestamp(),
            "chunk_type": "message"
        }

        # 对消息内容进行切片
        chunks = self.chunker.chunk(content, metadata=metadata)

        # 确保每个块都有必要的上下文信息
        for chunk in chunks:
            if not chunk.content.startswith(f"[{role}]:"):
                chunk.content = f"[{role}]: {chunk.content}"

        return chunks

    def chunk_conversation(
        self,
        messages: List[dict],
        conversation_id: str
    ) -> List[Chunk]:
        """切分整个对话

        Args:
            messages: 消息列表
            conversation_id: 对话 ID

        Returns:
            切片列表
        """
        all_chunks = []

        for msg in messages:
            chunks = self.chunk_message(
                role=msg.get("role", "user"),
                content=msg.get("content", ""),
                conversation_id=conversation_id,
                message_id=msg.get("id", ""),
                timestamp=msg.get("timestamp")
            )
            all_chunks.extend(chunks)

        return all_chunks
