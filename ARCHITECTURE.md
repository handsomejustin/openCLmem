# Claude Code 项目长效记忆插件 - 技术架构文档

## 1. 系统架构图

```mermaid
graph TB
    subgraph "Claude Code 插件层"
        CLI[CLI Interface]
        Plugin[OpenClMem Plugin]
    end

    subgraph "应用层 (Application Layer)"
        Orchestrator[Conversation Orchestrator<br/>对话编排器]
        Retriever[Retrieval Engine<br/>检索引擎]
        Indexer[Indexing Service<br/>索引服务]
    end

    subgraph "领域层 (Domain Layer)"
        Conversation[Conversation Manager<br/>对话管理器]
        Memory[Memory Context Builder<br/>记忆上下文构建器]
        Chunker[Document Chunker<br/>文档切片器]
    end

    subgraph "基础设施层 (Infrastructure Layer)"
        Embedding[Embedding Service<br/>嵌入服务]
        VectorDB[(Vector Database<br/>向量数据库)]
        Storage[Local Storage<br/>本地存储]
        Ollama[Ollama API<br/>本地模型]
    end

    CLI --> Plugin
    Plugin --> Orchestrator
    Orchestrator --> Retriever
    Orchestrator --> Indexer
    Retriever --> Conversation
    Retriever --> Memory
    Indexer --> Chunker
    Indexer --> Embedding
    Retriever --> Embedding
    Conversation --> VectorDB
    Memory --> VectorDB
    Chunker --> Storage
    Embedding --> Ollama
```

## 2. 目录结构设计

```
openclmem/
├── src/
│   ├── __init__.py
│   ├── main.py                      # CLI 入口
│   │
│   ├── application/                 # 应用层
│   │   ├── __init__.py
│   │   ├── orchestrator.py          # 对话编排器
│   │   ├── retrieval_service.py     # 检索服务
│   │   └── indexing_service.py      # 索引服务
│   │
│   ├── domain/                      # 领域层
│   │   ├── __init__.py
│   │   ├── models/                  # 领域模型
│   │   │   ├── __init__.py
│   │   │   ├── conversation.py      # 对话模型
│   │   │   ├── message.py           # 消息模型
│   │   │   ├── document.py          # 文档模型
│   │   │   └── memory.py            # 记忆模型
│   │   ├── services/                # 领域服务
│   │   │   ├── __init__.py
│   │   │   ├── conversation_manager.py
│   │   │   ├── context_builder.py
│   │   │   └── chunker.py
│   │   └── repositories/            # 仓储接口
│   │       ├── __init__.py
│   │       ├── conversation_repo.py
│   │       └── memory_repo.py
│   │
│   ├── infrastructure/              # 基础设施层
│   │   ├── __init__.py
│   │   ├── embeddings/              # 嵌入服务
│   │   │   ├── __init__.py
│   │   │   ├── base.py              # 抽象基类
│   │   │   ├── ollama.py            # Ollama 实现
│   │   │   └── cache.py             # 嵌入缓存
│   │   ├── vector_db/               # 向量数据库
│   │   │   ├── __init__.py
│   │   │   ├── base.py              # 抽象基类
│   │   │   ├── chroma.py            # ChromaDB 实现
│   │   │   └── lancedb.py           # LanceDB 实现
│   │   ├── ollama/                  # Ollama API 客户端
│   │   │   ├── __init__.py
│   │   │   ├── client.py            # HTTP 客户端
│   │   │   └── models.py            # 模型配置
│   │   └── storage/                 # 本地存储
│   │       ├── __init__.py
│   │       ├── local_file.py
│   │       └── config.py
│   │
│   └── interfaces/                  # 接口适配器
│       ├── __init__.py
│       ├── cli.py                   # CLI 命令
│       └── plugin.py                # Claude Code 插件接口
│
├── tests/                           # 测试
│   ├── __init__.py
│   ├── unit/
│   ├── integration/
│   └── fixtures/
│
├── config/                          # 配置
│   ├── default.yaml
│   └── models.yaml
│
├── data/                            # 数据目录
│   ├── vector_db/                   # 向量数据库存储
│   ├── conversations/               # 对话历史
│   └── cache/                       # 缓存
│
├── docs/                            # 文档
│   └── api.md
│
├── pyproject.toml                   # 项目配置
├── requirements.txt
└── README.md
```

## 3. 核心类/模块设计

### 3.1 Embedding 服务封装

```python
# src/infrastructure/embeddings/base.py
from abc import ABC, abstractmethod
from typing import List, Union
import numpy as np

class EmbeddingProvider(ABC):
    """嵌入服务抽象基类"""

    @abstractmethod
    async def embed(self, text: str) -> np.ndarray:
        """生成单个文本的嵌入向量"""
        pass

    @abstractmethod
    async def embed_batch(self, texts: List[str], batch_size: int = 32) -> np.ndarray:
        """批量生成嵌入向量"""
        pass

    @abstractmethod
    def get_dimension(self) -> int:
        """获取向量维度"""
        pass

    @abstractmethod
    async def health_check(self) -> bool:
        """健康检查"""
        pass


# src/infrastructure/embeddings/ollama.py
import aiohttp
from typing import List, Optional
import numpy as np

class OllamaEmbedding(EmbeddingProvider):
    """Ollama 嵌入服务实现"""

    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        model: str = "nomic-embed-text",
        timeout: int = 30
    ):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self._dimension: Optional[int] = None
        self._session: Optional[aiohttp.ClientSession] = None

    async def _get_session(self) -> aiohttp.ClientSession:
        """获取或创建 HTTP 会话"""
        if self._session is None or self._session.closed:
            timeout = aiohttp.ClientTimeout(total=self.timeout)
            self._session = aiohttp.ClientSession(timeout=timeout)
        return self._session

    async def embed(self, text: str) -> np.ndarray:
        """生成单个文本的嵌入向量"""
        embeddings = await self.embed_batch([text])
        return embeddings[0]

    async def embed_batch(
        self,
        texts: List[str],
        batch_size: int = 32
    ) -> np.ndarray:
        """批量生成嵌入向量，自动分批处理"""
        all_embeddings = []

        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            batch_embeddings = await self._embed_batch_impl(batch)
            all_embeddings.append(batch_embeddings)

        return np.vstack(all_embeddings) if all_embeddings else np.array([])

    async def _embed_batch_impl(self, texts: List[str]) -> np.ndarray:
        """实际执行批量嵌入的内部方法"""
        session = await self._get_session()

        # 处理中文编码：确保使用 UTF-8
        payload = {
            "model": self.model,
            "input": texts
        }

        url = f"{self.base_url}/api/embed"
        headers = {"Content-Type": "application/json; charset=utf-8"}

        try:
            async with session.post(url, json=payload, headers=headers) as response:
                response.raise_for_status()
                data = await response.json()

                # 缓存向量维度
                if self._dimension is None and data.get("embeddings"):
                    self._dimension = len(data["embeddings"][0])

                return np.array(data["embeddings"])

        except aiohttp.ClientError as e:
            raise EmbeddingError(f"Ollama API 调用失败: {e}")

    def get_dimension(self) -> int:
        """获取向量维度"""
        if self._dimension is None:
            # 默认 nomic-embed-text 的维度
            return 768
        return self._dimension

    async def health_check(self) -> bool:
        """健康检查"""
        try:
            session = await self._get_session()
            url = f"{self.base_url}/api/tags"
            async with session.get(url) as response:
                return response.status == 200
        except Exception:
            return False

    async def close(self):
        """关闭会话"""
        if self._session and not self._session.closed:
            await self._session.close()


# src/infrastructure/embeddings/cache.py
import hashlib
import pickle
from pathlib import Path
from typing import Dict, Optional, Tuple
import numpy as np

class EmbeddingCache:
    """嵌入向量缓存，避免重复计算"""

    def __init__(self, cache_dir: str = "data/cache/embeddings"):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._memory_cache: Dict[str, np.ndarray] = {}

    def _get_cache_key(self, text: str, model: str) -> str:
        """生成缓存键"""
        content = f"{model}:{text}"
        return hashlib.sha256(content.encode("utf-8")).hexdigest()

    def get(self, text: str, model: str) -> Optional[np.ndarray]:
        """获取缓存的嵌入向量"""
        key = self._get_cache_key(text, model)

        # 先查内存缓存
        if key in self._memory_cache:
            return self._memory_cache[key]

        # 再查磁盘缓存
        cache_file = self.cache_dir / f"{key}.pkl"
        if cache_file.exists():
            try:
                with open(cache_file, "rb") as f:
                    embedding = pickle.load(f)
                    self._memory_cache[key] = embedding
                    return embedding
            except Exception:
                # 缓存损坏，删除
                cache_file.unlink(missing_ok=True)

        return None

    def set(self, text: str, model: str, embedding: np.ndarray):
        """设置缓存"""
        key = self._get_cache_key(text, model)

        # 写入内存缓存
        self._memory_cache[key] = embedding

        # 异步写入磁盘（在生产环境可考虑队列）
        cache_file = self.cache_dir / f"{key}.pkl"
        try:
            with open(cache_file, "wb") as f:
                pickle.dump(embedding, f)
        except Exception:
            pass  # 缓存写入失败不影响主流程

    def clear(self):
        """清空缓存"""
        self._memory_cache.clear()
        for cache_file in self.cache_dir.glob("*.pkl"):
            cache_file.unlink()


class CachedEmbeddingService(EmbeddingProvider):
    """带缓存的嵌入服务包装器"""

    def __init__(self, provider: EmbeddingProvider, cache: EmbeddingCache):
        self._provider = provider
        self._cache = cache

    async def embed(self, text: str) -> np.ndarray:
        """生成单个文本的嵌入向量（带缓存）"""
        cached = self._cache.get(text, self._provider.model)
        if cached is not None:
            return cached

        embedding = await self._provider.embed(text)
        self._cache.set(text, self._provider.model, embedding)
        return embedding

    async def embed_batch(self, texts: List[str], batch_size: int = 32) -> np.ndarray:
        """批量生成嵌入向量（带部分缓存）"""
        results = []
        uncached_texts = []
        uncached_indices = []

        # 检查缓存
        for i, text in enumerate(texts):
            cached = self._cache.get(text, self._provider.model)
            if cached is not None:
                results.append((i, cached))
            else:
                uncached_texts.append(text)
                uncached_indices.append(i)

        # 批量处理未缓存的
        if uncached_texts:
            new_embeddings = await self._provider.embed_batch(uncached_texts, batch_size)
            for idx, text, embedding in zip(uncached_indices, uncached_texts, new_embeddings):
                results.append((idx, embedding))
                self._cache.set(text, self._provider.model, embedding)

        # 按原始顺序排序
        results.sort(key=lambda x: x[0])
        return np.array([emb for _, emb in results])

    def get_dimension(self) -> int:
        return self._provider.get_dimension()

    async def health_check(self) -> bool:
        return await self._provider.health_check()
```

### 3.2 向量数据库操作层

```python
# src/infrastructure/vector_db/base.py
from abc import ABC, abstractmethod
from typing import List, Optional, Dict, Any, Tuple
from dataclasses import dataclass
import numpy as np

@dataclass
class Document:
    """文档数据类"""
    id: str
    content: str
    embedding: Optional[np.ndarray] = None
    metadata: Optional[Dict[str, Any]] = None
    conversation_id: Optional[str] = None
    timestamp: Optional[float] = None

@dataclass
class SearchResult:
    """搜索结果数据类"""
    document: Document
    score: float


class VectorDatabase(ABC):
    """向量数据库抽象基类"""

    @abstractmethod
    async def add(self, documents: List[Document]) -> List[str]:
        """添加文档"""
        pass

    @abstractmethod
    async def search(
        self,
        query_embedding: np.ndarray,
        top_k: int = 5,
        filters: Optional[Dict[str, Any]] = None
    ) -> List[SearchResult]:
        """相似度搜索"""
        pass

    @abstractmethod
    async def delete(self, document_ids: List[str]) -> bool:
        """删除文档"""
        pass

    @abstractmethod
    async def update(self, document_id: str, document: Document) -> bool:
        """更新文档"""
        pass

    @abstractmethod
    async def get_by_id(self, document_id: str) -> Optional[Document]:
        """根据 ID 获取文档"""
        pass

    @abstractmethod
    async def list_by_conversation(self, conversation_id: str) -> List[Document]:
        """列出对话的所有文档"""
        pass

    @abstractmethod
    async def initialize(self):
        """初始化数据库"""
        pass

    @abstractmethod
    async def close(self):
        """关闭连接"""
        pass


# src/infrastructure/vector_db/chroma.py
import chromadb
from chromadb.config import Settings
from chromadb.utils import embedding_functions
import numpy as np
from typing import List, Optional, Dict, Any
import asyncio
from datetime import datetime

class ChromaVectorDB(VectorDatabase):
    """ChromaDB 向量数据库实现"""

    def __init__(
        self,
        persist_directory: str = "data/vector_db/chroma",
        collection_name: str = "conversations"
    ):
        self.persist_directory = persist_directory
        self.collection_name = collection_name
        self._client: Optional[chromadb.Client] = None
        self._collection: Optional[chromadb.Collection] = None

    async def initialize(self):
        """初始化 ChromaDB 客户端"""
        def _init():
            self._client = chromadb.PersistentClient(
                path=self.persist_directory,
                settings=Settings(
                    anonymized_telemetry=False,
                    allow_reset=True
                )
            )

            # 获取或创建集合
            try:
                self._collection = self._client.get_collection(name=self.collection_name)
            except chromadb.errors.NoSuchCollectionException:
                self._collection = self._client.create_collection(
                    name=self.collection_name,
                    metadata={"hnsw:space": "cosine"}  # 使用余弦相似度
                )

        await asyncio.to_thread(_init)

    async def add(self, documents: List[Document]) -> List[str]:
        """添加文档到集合"""
        if not self._collection:
            raise RuntimeError("数据库未初始化")

        ids = [doc.id for doc in documents]
        embeddings = [doc.embedding.tolist() if doc.embedding is not None else None for doc in documents]
        texts = [doc.content for doc in documents]
        metadatas = [
            {
                **(doc.metadata or {}),
                "conversation_id": doc.conversation_id,
                "timestamp": doc.timestamp or datetime.now().timestamp()
            }
            for doc in documents
        ]

        def _add():
            self._collection.add(
                ids=ids,
                embeddings=embeddings,
                documents=texts,
                metadatas=metadatas
            )

        await asyncio.to_thread(_add)
        return ids

    async def search(
        self,
        query_embedding: np.ndarray,
        top_k: int = 5,
        filters: Optional[Dict[str, Any]] = None
    ) -> List[SearchResult]:
        """相似度搜索"""
        if not self._collection:
            raise RuntimeError("数据库未初始化")

        def _query():
            return self._collection.query(
                query_embeddings=[query_embedding.tolist()],
                n_results=top_k,
                where=filters
            )

        result = await asyncio.to_thread(_query)

        search_results = []
        if result["ids"][0]:
            for i, doc_id in enumerate(result["ids"][0]):
                document = Document(
                    id=doc_id,
                    content=result["documents"][0][i],
                    metadata=result["metadatas"][0][i] if result["metadatas"] else None,
                    conversation_id=result["metadatas"][0][i].get("conversation_id") if result["metadatas"] else None,
                    timestamp=result["metadatas"][0][i].get("timestamp") if result["metadatas"] else None
                )

                # ChromaDB 返回的是距离，需要转换为相似度分数
                distance = result["distances"][0][i]
                score = 1 - distance  # 余弦距离转余弦相似度

                search_results.append(SearchResult(document=document, score=score))

        return search_results

    async def delete(self, document_ids: List[str]) -> bool:
        """删除文档"""
        if not self._collection:
            raise RuntimeError("数据库未初始化")

        def _delete():
            self._collection.delete(ids=document_ids)

        await asyncio.to_thread(_delete)
        return True

    async def update(self, document_id: str, document: Document) -> bool:
        """更新文档"""
        if not self._collection:
            raise RuntimeError("数据库未初始化")

        def _update():
            self._collection.update(
                ids=[document_id],
                embeddings=[document.embedding.tolist()] if document.embedding is not None else None,
                documents=[document.content],
                metadatas=[{
                    **(document.metadata or {}),
                    "conversation_id": document.conversation_id,
                    "timestamp": document.timestamp or datetime.now().timestamp()
                }]
            )

        await asyncio.to_thread(_update)
        return True

    async def get_by_id(self, document_id: str) -> Optional[Document]:
        """根据 ID 获取文档"""
        if not self._collection:
            raise RuntimeError("数据库未初始化")

        def _get():
            return self._collection.get(ids=[document_id])

        result = await asyncio.to_thread(_get)

        if result["ids"]:
            return Document(
                id=result["ids"][0],
                content=result["documents"][0] if result["documents"] else "",
                metadata=result["metadatas"][0] if result["metadatas"] else None,
                conversation_id=result["metadatas"][0].get("conversation_id") if result["metadatas"] else None,
                timestamp=result["metadatas"][0].get("timestamp") if result["metadatas"] else None
            )
        return None

    async def list_by_conversation(self, conversation_id: str) -> List[Document]:
        """列出对话的所有文档"""
        if not self._collection:
            raise RuntimeError("数据库未初始化")

        def _get():
            return self._collection.get(where={"conversation_id": conversation_id})

        result = await asyncio.to_thread(_get)

        documents = []
        for i, doc_id in enumerate(result["ids"]):
            documents.append(Document(
                id=doc_id,
                content=result["documents"][i] if result["documents"] else "",
                metadata=result["metadatas"][i] if result["metadatas"] else None,
                conversation_id=result["metadatas"][i].get("conversation_id") if result["metadatas"] else None,
                timestamp=result["metadatas"][i].get("timestamp") if result["metadatas"] else None
            ))

        return documents

    async def close(self):
        """关闭连接"""
        # ChromaDB 不需要显式关闭
        pass


# src/infrastructure/vector_db/lancedb.py
import lancedb
import pyarrow as pa
import numpy as np
from typing import List, Optional, Dict, Any
import asyncio
from datetime import datetime
import pandas as pd

class LanceVectorDB(VectorDatabase):
    """LanceDB 向量数据库实现"""

    def __init__(
        self,
        db_uri: str = "data/vector_db/lancedb",
        table_name: str = "conversations"
    ):
        self.db_uri = db_uri
        self.table_name = table_name
        self._db: Optional[lancedb.DBConnection] = None
        self._table: Optional[lancedb.table.Table] = None

    async def initialize(self):
        """初始化 LanceDB 客户端"""
        def _init():
            self._db = lancedb.connect(self.db_uri)

            # 定义数据模式
            schema = pa.schema([
                pa.field("id", pa.string()),
                pa.field("content", pa.string()),
                pa.field("embedding", pa.list_(pa.float32())),
                pa.field("conversation_id", pa.string()),
                pa.field("timestamp", pa.float64()),
                pa.field("metadata", pa.string())  # JSON 序列化的元数据
            ])

            # 创建或打开表
            if self.table_name not in self._db.table_names():
                self._table = self._db.create_table(
                    self.table_name,
                    schema=schema
                )
            else:
                self._table = self._db.open_table(self.table_name)

        await asyncio.to_thread(_init)

    async def add(self, documents: List[Document]) -> List[str]:
        """添加文档"""
        if not self._table:
            raise RuntimeError("数据库未初始化")

        import json

        data = {
            "id": [doc.id for doc in documents],
            "content": [doc.content for doc in documents],
            "embedding": [doc.embedding.tolist() for doc in documents if doc.embedding is not None],
            "conversation_id": [doc.conversation_id for doc in documents],
            "timestamp": [doc.timestamp or datetime.now().timestamp() for doc in documents],
            "metadata": [json.dumps(doc.metadata or {}, ensure_ascii=False) for doc in documents]
        }

        def _add():
            self._table.add(pd.DataFrame(data))

        await asyncio.to_thread(_add)
        return [doc.id for doc in documents]

    async def search(
        self,
        query_embedding: np.ndarray,
        top_k: int = 5,
        filters: Optional[Dict[str, Any]] = None
    ) -> List[SearchResult]:
        """相似度搜索"""
        if not self._table:
            raise RuntimeError("数据库未初始化")

        def _search():
            # LanceDB 支持预过滤
            query = self._table.search(query_embedding.tolist()).limit(top_k)

            if filters:
                if "conversation_id" in filters:
                    query = query.where(f"conversation_id = '{filters['conversation_id']}'")

            return query.to_df()

        df = await asyncio.to_thread(_search)

        search_results = []
        import json

        for _, row in df.iterrows():
            document = Document(
                id=row["id"],
                content=row["content"],
                metadata=json.loads(row.get("metadata", "{}")),
                conversation_id=row["conversation_id"],
                timestamp=row["timestamp"]
            )

            # LanceDB 返回的是距离
            distance = row.get("_distance", 0)
            score = 1 - distance  # 转换为相似度

            search_results.append(SearchResult(document=document, score=score))

        return search_results

    async def delete(self, document_ids: List[str]) -> bool:
        """删除文档"""
        if not self._table:
            raise RuntimeError("数据库未初始化")

        def _delete():
            # LanceDB 需要逐个删除或使用批量删除
            for doc_id in document_ids:
                self._table.delete(f"id = '{doc_id}'")

        await asyncio.to_thread(_delete)
        return True

    async def update(self, document_id: str, document: Document) -> bool:
        """更新文档（先删除后添加）"""
        await self.delete([document_id])
        await self.add([document])
        return True

    async def get_by_id(self, document_id: str) -> Optional[Document]:
        """根据 ID 获取文档"""
        if not self._table:
            raise RuntimeError("数据库未初始化")

        def _get():
            return self._table.search(f"id = '{document_id}'").to_df()

        df = await asyncio.to_thread(_get)

        if not df.empty:
            import json
            row = df.iloc[0]
            return Document(
                id=row["id"],
                content=row["content"],
                metadata=json.loads(row.get("metadata", "{}")),
                conversation_id=row["conversation_id"],
                timestamp=row["timestamp"]
            )
        return None

    async def list_by_conversation(self, conversation_id: str) -> List[Document]:
        """列出对话的所有文档"""
        if not self._table:
            raise RuntimeError("数据库未初始化")

        def _get():
            return self._table.search(f"conversation_id = '{conversation_id}'").to_df()

        df = await asyncio.to_thread(_get)

        import json
        documents = []
        for _, row in df.iterrows():
            documents.append(Document(
                id=row["id"],
                content=row["content"],
                metadata=json.loads(row.get("metadata", "{}")),
                conversation_id=row["conversation_id"],
                timestamp=row["timestamp"]
            ))

        return documents

    async def close(self):
        """关闭连接"""
        # LanceDB 会自动管理连接
        pass
```

### 3.3 对话切片器

```python
# src/domain/services/chunker.py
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
        """将文本切分为多个块"""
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
        self.chunker = chunker

    def chunk_message(
        self,
        role: str,
        content: str,
        conversation_id: str,
        message_id: str,
        timestamp: Optional[float] = None
    ) -> List[Chunk]:
        """切分单条消息"""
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
        """切分整个对话"""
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


class SemanticChunker:
    """语义切片器，根据语义相似度进行切片"""

    def __init__(
        self,
        embedding_service,
        similarity_threshold: float = 0.75,
        min_chunk_size: int = 100
    ):
        """
        Args:
            embedding_service: 嵌入服务
            similarity_threshold: 语义相似度阈值
            min_chunk_size: 最小块大小
        """
        self.embedding_service = embedding_service
        self.similarity_threshold = similarity_threshold
        self.min_chunk_size = min_chunk_size

    async def chunk(self, text: str, metadata: Optional[dict] = None) -> List[Chunk]:
        """基于语义相似度切片"""
        # 首先按句子分割
        sentences = re.split(r'(?<=[。！？.!?])\s+', text)
        sentences = [s.strip() for s in sentences if s.strip()]

        if len(sentences) <= 1:
            return [Chunk(content=text, start_index=0, end_index=len(text), metadata=metadata)]

        # 获取句子嵌入
        embeddings = await self.embedding_service.embed_batch(sentences)

        chunks = []
        current_chunk = []
        start_idx = 0

        for i, sentence in enumerate(sentences):
            current_chunk.append(sentence)

            # 检查是否需要开始新块
            if i < len(sentences) - 1:
                # 计算当前句和下一句的相似度
                sim = self._cosine_similarity(embeddings[i], embeddings[i + 1])

                # 如果相似度低于阈值或当前块已足够大
                chunk_text = "".join(current_chunk)
                if sim < self.similarity_threshold and len(chunk_text) >= self.min_chunk_size:
                    chunks.append(Chunk(
                        content=chunk_text,
                        start_index=start_idx,
                        end_index=start_idx + len(chunk_text),
                        metadata=metadata
                    ))
                    current_chunk = []
                    start_idx += len(chunk_text)

        # 添加最后一个块
        if current_chunk:
            chunk_text = "".join(current_chunk)
            chunks.append(Chunk(
                content=chunk_text,
                start_index=start_idx,
                end_index=start_idx + len(chunk_text),
                metadata=metadata
            ))

        return chunks

    def _cosine_similarity(self, vec1: np.ndarray, vec2: np.ndarray) -> float:
        """计算余弦相似度"""
        return np.dot(vec1, vec2) / (np.linalg.norm(vec1) * np.linalg.norm(vec2))
```

### 3.4 检索引擎

```python
# src/application/retrieval_service.py
from typing import List, Optional, Dict, Any
from dataclasses import dataclass
import numpy as np

@dataclass
class RetrievalConfig:
    """检索配置"""
    top_k: int = 5
    score_threshold: float = 0.5
    conversation_filter: Optional[str] = None
    time_decay: bool = True  # 是否启用时间衰减
    decay_factor: float = 0.1  # 时间衰减因子
    diversity_penalty: float = 0.0  # 多样性惩罚


@dataclass
class RetrievalResult:
    """检索结果"""
    content: str
    score: float
    metadata: Optional[Dict[str, Any]] = None
    conversation_id: Optional[str] = None


class RetrievalEngine:
    """检索引擎，支持多种检索策略"""

    def __init__(
        self,
        vector_db,
        embedding_service,
        config: Optional[RetrievalConfig] = None
    ):
        self.vector_db = vector_db
        self.embedding_service = embedding_service
        self.config = config or RetrievalConfig()

    async def retrieve(
        self,
        query: str,
        config: Optional[RetrievalConfig] = None
    ) -> List[RetrievalResult]:
        """检索相关内容"""
        cfg = config or self.config

        # 生成查询嵌入
        query_embedding = await self.embedding_service.embed(query)

        # 构建过滤条件
        filters = {}
        if cfg.conversation_filter:
            filters["conversation_id"] = cfg.conversation_filter

        # 执行向量搜索
        search_results = await self.vector_db.search(
            query_embedding=query_embedding,
            top_k=cfg.top_k * 2,  # 获取更多结果用于重排序
            filters=filters if filters else None
        )

        # 过滤低分结果
        filtered_results = [
            r for r in search_results
            if r.score >= cfg.score_threshold
        ]

        # 时间衰减
        if cfg.time_decay:
            filtered_results = self._apply_time_decay(filtered_results, cfg.decay_factor)

        # 多样性重排序
        if cfg.diversity_penalty > 0:
            filtered_results = self._diversity_rerank(
                filtered_results,
                query_embedding,
                cfg.diversity_penalty
            )

        # 限制返回数量
        results = filtered_results[:cfg.top_k]

        return [
            RetrievalResult(
                content=r.document.content,
                score=r.score,
                metadata=r.document.metadata,
                conversation_id=r.document.conversation_id
            )
            for r in results
        ]

    def _apply_time_decay(
        self,
        results: List[SearchResult],
        decay_factor: float
    ) -> List[SearchResult]:
        """应用时间衰减因子"""
        from datetime import datetime

        now = datetime.now().timestamp()

        for result in results:
            if result.document.timestamp:
                # 计算时间差（天数）
                days_ago = (now - result.document.timestamp) / 86400

                # 应用指数衰减
                decay = np.exp(-decay_factor * days_ago)
                result.score *= decay

        # 重新排序
        return sorted(results, key=lambda x: x.score, reverse=True)

    def _diversity_rerank(
        self,
        results: List[SearchResult],
        query_embedding: np.ndarray,
        penalty: float
    ) -> List[SearchResult]:
        """多样性感知重排序（MMR 算法简化版）"""
        if len(results) <= 1:
            return results

        selected = []
        remaining = results.copy()

        # 选择得分最高的作为第一个
        selected.append(remaining.pop(0))

        while remaining and len(selected) < len(results):
            best_idx = 0
            best_score = -float('inf')

            for i, candidate in enumerate(remaining):
                # 原始相关性得分
                relevance = candidate.score

                # 计算与已选结果的最大相似度（用于惩罚）
                max_similarity = 0
                for sel in selected:
                    if candidate.document.embedding is not None and sel.document.embedding is not None:
                        sim = np.dot(
                            candidate.document.embedding,
                            sel.document.embedding
                        ) / (
                            np.linalg.norm(candidate.document.embedding) *
                            np.linalg.norm(sel.document.embedding)
                        )
                        max_similarity = max(max_similarity, sim)

                # MMR 得分
                mmr_score = penalty * relevance - (1 - penalty) * max_similarity

                if mmr_score > best_score:
                    best_score = mmr_score
                    best_idx = i

            selected.append(remaining.pop(best_idx))

        return selected


class HybridRetrievalEngine:
    """混合检索引擎，结合向量搜索和关键词搜索"""

    def __init__(
        self,
        vector_db,
        embedding_service,
        keyword_search=None  # 可选的关键词搜索模块
    ):
        self.vector_retrieval = RetrievalEngine(vector_db, embedding_service)
        self.keyword_search = keyword_search

    async def retrieve(
        self,
        query: str,
        alpha: float = 0.7,  # 向量搜索权重
        top_k: int = 5
    ) -> List[RetrievalResult]:
        """混合检索"""
        # 向量搜索结果
        vector_results = await self.vector_retrieval.retrieve(query, top_k=top_k * 2)

        # 如果有关键词搜索，进行融合
        if self.keyword_search:
            keyword_results = await self.keyword_search.search(query, top_k=top_k * 2)

            # 结果融合
            return self._fuse_results(vector_results, keyword_results, alpha, top_k)

        return vector_results[:top_k]

    def _fuse_results(
        self,
        vector_results: List[RetrievalResult],
        keyword_results: List[RetrievalResult],
        alpha: float,
        top_k: int
    ) -> List[RetrievalResult]:
        """融合向量搜索和关键词搜索结果"""
        # 构建文档 ID 到结果的映射
        doc_scores = {}

        for result in vector_results:
            doc_id = result.metadata.get("id") if result.metadata else None
            if doc_id:
                doc_scores[doc_id] = alpha * result.score

        for result in keyword_results:
            doc_id = result.metadata.get("id") if result.metadata else None
            if doc_id:
                if doc_id in doc_scores:
                    doc_scores[doc_id] += (1 - alpha) * result.score
                else:
                    doc_scores[doc_id] = (1 - alpha) * result.score

        # 重构结果列表
        fused_results = []
        for result in vector_results + keyword_results:
            doc_id = result.metadata.get("id") if result.metadata else None
            if doc_id and doc_id in doc_scores:
                result.score = doc_scores[doc_id]
                fused_results.append(result)
                del doc_scores[doc_id]

        # 排序并返回
        fused_results.sort(key=lambda x: x.score, reverse=True)
        return fused_results[:top_k]
```

## 4. 接口设计

### 4.1 Ollama API 调用接口

```python
# src/infrastructure/ollama/client.py
import aiohttp
from typing import List, Dict, Any, Optional, AsyncIterator
import json

class OllamaClient:
    """Ollama API 客户端"""

    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        timeout: int = 120
    ):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._session: Optional[aiohttp.ClientSession] = None

    async def _get_session(self) -> aiohttp.ClientSession:
        """获取或创建 HTTP 会话"""
        if self._session is None or self._session.closed:
            timeout = aiohttp.ClientTimeout(total=self.timeout)
            self._session = aiohttp.ClientSession(timeout=timeout)
        return self._session

    # ========== 模型管理 ==========

    async def list_models(self) -> List[Dict[str, Any]]:
        """列出所有可用模型"""
        session = await self._get_session()
        url = f"{self.base_url}/api/tags"

        async with session.get(url) as response:
            response.raise_for_status()
            data = await response.json()
            return data.get("models", [])

    async def pull_model(self, model: str) -> AsyncIterator[Dict[str, Any]]:
        """拉取新模型（流式）"""
        session = await self._get_session()
        url = f"{self.base_url}/api/pull"

        async with session.post(url, json={"name": model}) as response:
            response.raise_for_status()
            async for line in response.content:
                if line:
                    yield json.loads(line)

    async def delete_model(self, model: str) -> bool:
        """删除模型"""
        session = await self._get_session()
        url = f"{self.base_url}/api/delete"

        async with session.delete(url, json={"name": model}) as response:
            return response.status == 200

    # ========== 嵌入生成 ==========

    async def embed(
        self,
        model: str,
        input: str | List[str]
    ) -> Dict[str, Any]:
        """生成嵌入向量"""
        session = await self._get_session()
        url = f"{self.base_url}/api/embed"

        payload = {
            "model": model,
            "input": input
        }

        async with session.post(url, json=payload) as response:
            response.raise_for_status()
            return await response.json()

    # ========== 聊天补全 ==========

    async def chat(
        self,
        model: str,
        messages: List[Dict[str, str]],
        stream: bool = False,
        options: Optional[Dict[str, Any]] = None
    ) -> AsyncIterator[Dict[str, Any]] | Dict[str, Any]:
        """聊天补全"""
        session = await self._get_session()
        url = f"{self.base_url}/api/chat"

        payload = {
            "model": model,
            "messages": messages,
            "stream": stream
        }

        if options:
            payload["options"] = options

        async with session.post(url, json=payload) as response:
            response.raise_for_status()

            if stream:
                async for line in response.content:
                    if line:
                        yield json.loads(line)
            else:
                return await response.json()

    # ========== 文本补全 ==========

    async def generate(
        self,
        model: str,
        prompt: str,
        stream: bool = False,
        options: Optional[Dict[str, Any]] = None
    ) -> AsyncIterator[str] | str:
        """文本补全"""
        session = await self._get_session()
        url = f"{self.base_url}/api/generate"

        payload = {
            "model": model,
            "prompt": prompt,
            "stream": stream
        }

        if options:
            payload["options"] = options

        async with session.post(url, json=payload) as response:
            response.raise_for_status()

            if stream:
                async for line in response.content:
                    if line:
                        data = json.loads(line)
                        yield data.get("response", "")
            else:
                data = await response.json()
                return data.get("response", "")

    # ========== 健康检查 ==========

    async def health_check(self) -> bool:
        """检查 Ollama 服务是否可用"""
        try:
            session = await self._get_session()
            url = f"{self.base_url}/api/tags"
            async with session.get(url) as response:
                return response.status == 200
        except Exception:
            return False

    # ========== 关闭 ==========

    async def close(self):
        """关闭会话"""
        if self._session and not self._session.closed:
            await self._session.close()
```

### 4.2 向量数据库 CRUD 接口

```python
# src/domain/repositories/memory_repo.py
from abc import ABC, abstractmethod
from typing import List, Optional
import numpy as np

class MemoryRepository(ABC):
    """记忆仓储接口"""

    @abstractmethod
    async def save_conversation_memory(
        self,
        conversation_id: str,
        messages: List[dict],
        embedding_service
    ) -> bool:
        """保存对话记忆"""
        pass

    @abstractmethod
    async def search_memory(
        self,
        query: str,
        conversation_id: Optional[str] = None,
        top_k: int = 5,
        embedding_service
    ) -> List[dict]:
        """搜索相关记忆"""
        pass

    @abstractmethod
    async def delete_conversation_memory(self, conversation_id: str) -> bool:
        """删除对话记忆"""
        pass

    @abstractmethod
    async def get_conversation_memory(self, conversation_id: str) -> List[dict]:
        """获取对话的所有记忆"""
        pass

    @abstractmethod
    async def update_memory_metadata(
        self,
        conversation_id: str,
        metadata: dict
    ) -> bool:
        """更新记忆元数据"""
        pass
```

### 4.3 检索查询接口

```python
# src/application/retrieval_service.py (扩展)

class RetrievalService:
    """高级检索服务"""

    def __init__(
        self,
        engine: RetrievalEngine,
        context_builder
    ):
        self.engine = engine
        self.context_builder = context_builder

    async def query_with_context(
        self,
        query: str,
        conversation_id: Optional[str] = None,
        max_context_length: int = 2000
    ) -> dict:
        """带上下文的查询"""
        # 配置检索
        config = RetrievalConfig(
            top_k=5,
            conversation_filter=conversation_id,
            time_decay=True
        )

        # 执行检索
        results = await self.engine.retrieve(query, config)

        # 构建上下文
        context = self.context_builder.build_context(results, max_length=max_context_length)

        return {
            "query": query,
            "context": context,
            "sources": [
                {
                    "content": r.content,
                    "score": r.score,
                    "conversation_id": r.conversation_id
                }
                for r in results
            ]
        }

    async def multi_turn_retrieve(
        self,
        queries: List[str],
        conversation_id: str,
        top_k: int = 3
    ) -> List[dict]:
        """多轮对话检索"""
        all_results = []

        for query in queries:
            config = RetrievalConfig(
                top_k=top_k,
                conversation_filter=conversation_id
            )
            results = await self.engine.retrieve(query, config)
            all_results.extend(results)

        # 去重和重排序
        unique_results = self._deduplicate_results(all_results)
        return unique_results[:top_k]

    def _deduplicate_results(self, results: List[RetrievalResult]) -> List[RetrievalResult]:
        """去重检索结果"""
        seen = set()
        unique = []

        for result in results:
            # 使用内容的哈希值去重
            content_hash = hash(result.content)
            if content_hash not in seen:
                seen.add(content_hash)
                unique.append(result)

        return unique
```

## 5. 性能考虑

### 5.1 批量嵌入优化

```python
# src/infrastructure/embeddings/batch_optimizer.py
import asyncio
from typing import List, Callable, Any
import numpy as np

class BatchOptimizer:
    """批量处理优化器"""

    def __init__(
        self,
        batch_size: int = 32,
        max_concurrent: int = 4,
        timeout: float = 30.0
    ):
        self.batch_size = batch_size
        self.max_concurrent = max_concurrent
        self.timeout = timeout

    async def process_batch(
        self,
        items: List[Any],
        process_func: Callable[[List[Any]], Any]
    ) -> List[Any]:
        """批量处理项目"""
        if not items:
            return []

        # 创建批次
        batches = [
            items[i:i + self.batch_size]
            for i in range(0, len(items), self.batch_size)
        ]

        # 并发处理批次
        semaphore = asyncio.Semaphore(self.max_concurrent)

        async def process_with_limit(batch):
            async with semaphore:
                return await asyncio.wait_for(
                    process_func(batch),
                    timeout=self.timeout
                )

        results = await asyncio.gather(
            *[process_with_limit(batch) for batch in batches],
            return_exceptions=True
        )

        # 处理异常并合并结果
        final_results = []
        for result in results:
            if isinstance(result, Exception):
                # 记录错误但继续处理
                continue
            final_results.extend(result if isinstance(result, list) else [result])

        return final_results


# 使用示例
class OptimizedEmbeddingService(EmbeddingProvider):
    """优化的嵌入服务"""

    def __init__(
        self,
        provider: EmbeddingProvider,
        batch_size: int = 32,
        max_concurrent: int = 4
    ):
        self._provider = provider
        self._optimizer = BatchOptimizer(batch_size, max_concurrent)

    async def embed_batch(self, texts: List[str], batch_size: int = 32) -> np.ndarray:
        """优化的批量嵌入"""
        async def process_batch(batch: List[str]) -> np.ndarray:
            return await self._provider.embed_batch(batch, batch_size)

        results = await self._optimizer.process_batch(texts, process_batch)
        return np.vstack(results) if results else np.array([])

    async def embed(self, text: str) -> np.ndarray:
        """单个文本嵌入"""
        return await self._provider.embed(text)

    def get_dimension(self) -> int:
        return self._provider.get_dimension()

    async def health_check(self) -> bool:
        return await self._provider.health_check()
```

### 5.2 索引策略

```python
# src/infrastructure/vector_db/index_strategy.py
from enum import Enum
from typing import Optional
from dataclasses import dataclass

class IndexType(Enum):
    """索引类型"""
    HNSW = "hnsw"           # 层次化可导航小世界图
    IVF = "ivf"             # 倒排文件
    FLAT = "flat"           # 精确搜索
    DISKANN = "diskann"     # 磁盘优化索引

@dataclass
class IndexConfig:
    """索引配置"""
    index_type: IndexType
    metric: str = "cosine"  # cosine, euclidean, dot
    ef_construction: int = 200  # HNSW 构建参数
    m: int = 16             # HNSW 连接数

class IndexManager:
    """索引管理器"""

    def __init__(self, vector_db):
        self.vector_db = vector_db

    async def create_index(self, config: IndexConfig):
        """创建索引"""
        # 根据数据库类型实现不同的索引创建逻辑
        pass

    async def optimize_index(self):
        """优化索引"""
        pass

    async def get_index_stats(self) -> dict:
        """获取索引统计信息"""
        return {
            "total_vectors": 0,
            "index_size_mb": 0,
            "avg_query_time_ms": 0
        }
```

### 5.3 缓存机制

```python
# src/infrastructure/cache/multi_level_cache.py
from typing import Optional, Any, Dict
import asyncio
import time

class MultiLevelCache:
    """多级缓存：内存缓存 + 磁盘缓存"""

    def __init__(
        self,
        memory_ttl: int = 300,      # 内存缓存 TTL（秒）
        disk_ttl: int = 86400,      # 磁盘缓存 TTL（秒）
        max_memory_items: int = 1000
    ):
        self.memory_ttl = memory_ttl
        self.disk_ttl = disk_ttl
        self.max_memory_items = max_memory_items
        self._memory_cache: Dict[str, tuple] = {}  # {key: (value, expiry)}
        self._lock = asyncio.Lock()

    async def get(self, key: str) -> Optional[Any]:
        """获取缓存值"""
        async with self._lock:
            # 检查内存缓存
            if key in self._memory_cache:
                value, expiry = self._memory_cache[key]
                if time.time() < expiry:
                    return value
                del self._memory_cache[key]

            # 检查磁盘缓存
            return await self._get_from_disk(key)

    async def set(self, key: str, value: Any):
        """设置缓存值"""
        async with self._lock:
            # 设置内存缓存
            expiry = time.time() + self.memory_ttl
            self._memory_cache[key] = (value, expiry)

            # LRU 淘汰
            if len(self._memory_cache) > self.max_memory_items:
                self._evict_lru()

            # 异步写入磁盘
            asyncio.create_task(self._set_to_disk(key, value, self.disk_ttl))

    async def invalidate(self, key: str):
        """使缓存失效"""
        async with self._lock:
            self._memory_cache.pop(key, None)
            await self._invalidate_disk(key)

    def _evict_lru(self):
        """LRU 淘汰策略"""
        # 简单实现：删除最早添加的项
        if self._memory_cache:
            oldest_key = next(iter(self._memory_cache))
            del self._memory_cache[oldest_key]

    async def _get_from_disk(self, key: str) -> Optional[Any]:
        """从磁盘获取缓存"""
        # 实现磁盘缓存读取
        pass

    async def _set_to_disk(self, key: str, value: Any, ttl: int):
        """写入磁盘缓存"""
        # 实现磁盘缓存写入
        pass

    async def _invalidate_disk(self, key: str):
        """使磁盘缓存失效"""
        # 实现磁盘缓存失效
        pass
```

## 6. 错误处理

### 6.1 Ollama 服务不可用

```python
# src/infrastructure/ollama/error_handler.py
import asyncio
import logging
from typing import Optional, Callable

logger = logging.getLogger(__name__)

class OllamaUnavailableError(Exception):
    """Ollama 服务不可用错误"""
    pass


class OllamaErrorHandler:
    """Ollama 错误处理器"""

    def __init__(
        self,
        max_retries: int = 3,
        retry_delay: float = 1.0,
        fallback_cache: Optional[Callable] = None
    ):
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self.fallback_cache = fallback_cache

    async def with_retry(
        self,
        func: Callable,
        *args,
        **kwargs
    ):
        """带重试的执行"""
        last_error = None

        for attempt in range(self.max_retries):
            try:
                return await func(*args, **kwargs)
            except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                last_error = e
                logger.warning(
                    f"Ollama 请求失败 (尝试 {attempt + 1}/{self.max_retries}): {e}"
                )

                if attempt < self.max_retries - 1:
                    await asyncio.sleep(self.retry_delay * (2 ** attempt))  # 指数退避

        # 所有重试都失败
        if self.fallback_cache:
            # 尝试使用缓存
            cached_result = await self.fallback_cache(*args, **kwargs)
            if cached_result is not None:
                logger.info("使用缓存结果作为回退")
                return cached_result

        raise OllamaUnavailableError(
            f"Ollama 服务不可用，已重试 {self.max_retries} 次"
        ) from last_error

    async def health_check_with_fallback(self, client: OllamaClient) -> bool:
        """带回退的健康检查"""
        try:
            return await client.health_check()
        except Exception as e:
            logger.error(f"Ollama 健康检查失败: {e}")
            return False
```

### 6.2 中文编码问题

```python
# src/infrastructure/encoding/utf8_handler.py
import chardet
from typing import Optional

class EncodingHandler:
    """编码处理器，专门处理中文编码问题"""

    @staticmethod
    def ensure_utf8(text: str) -> str:
        """确保文本是正确的 UTF-8 编码"""
        if isinstance(text, str):
            # 已经是 Unicode 字符串，直接返回
            return text

        # 检测编码
        detected = chardet.detect(text)
        encoding = detected.get('encoding', 'utf-8')

        try:
            # 解码为 Unicode
            return text.decode(encoding if encoding else 'utf-8')
        except (UnicodeDecodeError, LookupError):
            # 尝试常见编码
            for enc in ['utf-8', 'gbk', 'gb2312', 'big5']:
                try:
                    return text.decode(enc)
                except UnicodeDecodeError:
                    continue

            # 最后尝试忽略错误
            return text.decode('utf-8', errors='ignore')

    @staticmethod
    def safe_encode(text: str, encoding: str = 'utf-8') -> bytes:
        """安全编码文本"""
        try:
            return text.encode(encoding)
        except UnicodeEncodeError:
            # 对于无法编码的字符，使用替代策略
            return text.encode(encoding, errors='replace')

    @staticmethod
    def validate_chinese(text: str) -> bool:
        """验证是否包含有效的中文字符"""
        try:
            # 尝试编码和解码
            encoded = text.encode('utf-8')
            decoded = encoded.decode('utf-8')
            return text == decoded
        except UnicodeError:
            return False

    @staticmethod
    def clean_invalid_chars(text: str) -> str:
        """清理无效字符"""
        # 移除控制字符（保留换行和制表符）
        cleaned = ''.join(
            c for c in text
            if c.isprintable() or c in '\n\t\r'
        )

        # 确保是有效的 UTF-8
        try:
            cleaned.encode('utf-8')
        except UnicodeEncodeError:
            # 替换无效字符
            cleaned = cleaned.encode('utf-8', errors='replace').decode('utf-8')

        return cleaned
```

### 6.3 数据库损坏恢复

```python
# src/infrastructure/vector_db/recovery.py
import shutil
from pathlib import Path
from typing import Optional
import logging

logger = logging.getLogger(__name__)

class DatabaseRecoveryManager:
    """数据库恢复管理器"""

    def __init__(
        self,
        db_path: str,
        backup_path: str = "data/vector_db/backups"
    ):
        self.db_path = Path(db_path)
        self.backup_path = Path(backup_path)
        self.backup_path.mkdir(parents=True, exist_ok=True)

    async def create_backup(self, name: Optional[str] = None) -> Path:
        """创建数据库备份"""
        if not name:
            from datetime import datetime
            name = f"backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        backup_location = self.backup_path / name
        backup_location.mkdir(parents=True, exist_ok=True)

        try:
            if self.db_path.exists():
                shutil.copytree(self.db_path, backup_location / self.db_path.name)
                logger.info(f"数据库备份创建成功: {backup_location}")
            else:
                logger.warning(f"数据库路径不存在: {self.db_path}")

            return backup_location
        except Exception as e:
            logger.error(f"备份创建失败: {e}")
            raise

    async def restore_from_backup(self, backup_name: str) -> bool:
        """从备份恢复数据库"""
        backup_location = self.backup_path / backup_name

        if not backup_location.exists():
            logger.error(f"备份不存在: {backup_location}")
            return False

        try:
            # 备份当前数据
            if self.db_path.exists():
                current_backup = await self.create_backup("before_restore")
                shutil.rmtree(self.db_path)

            # 恢复备份
            shutil.copytree(
                backup_location / self.db_path.name,
                self.db_path
            )

            logger.info(f"数据库从备份恢复成功: {backup_name}")
            return True
        except Exception as e:
            logger.error(f"恢复失败: {e}")
            return False

    async def verify_integrity(self) -> bool:
        """验证数据库完整性"""
        try:
            # 根据不同的数据库类型实现完整性检查
            if not self.db_path.exists():
                return False

            # 检查关键文件是否存在
            required_files = self._get_required_files()
            for file in required_files:
                if not (self.db_path / file).exists():
                    logger.error(f"关键文件缺失: {file}")
                    return False

            return True
        except Exception as e:
            logger.error(f"完整性检查失败: {e}")
            return False

    def _get_required_files(self) -> list:
        """获取必需文件列表"""
        # 根据数据库类型返回不同的文件列表
        if "chroma" in str(self.db_path).lower():
            return ["chroma.sqlite3"]
        elif "lance" in str(self.db_path).lower():
            return ["_versions"]
        return []

    async def auto_recovery(self) -> bool:
        """自动恢复"""
        logger.info("尝试自动恢复数据库...")

        # 验证完整性
        if await self.verify_integrity():
            logger.info("数据库完整性检查通过")
            return True

        # 查找最新备份
        latest_backup = self._find_latest_backup()
        if latest_backup:
            logger.info(f"找到最新备份: {latest_backup}")
            return await self.restore_from_backup(latest_backup)

        logger.error("没有可用的备份")
        return False

    def _find_latest_backup(self) -> Optional[str]:
        """查找最新的备份"""
        if not self.backup_path.exists():
            return None

        backups = sorted(
            [d for d in self.backup_path.iterdir() if d.is_dir()],
            key=lambda x: x.stat().st_mtime,
            reverse=True
        )

        return backups[0].name if backups else None

    async def cleanup_old_backups(self, keep_count: int = 5):
        """清理旧备份"""
        backups = sorted(
            [d for d in self.backup_path.iterdir() if d.is_dir()],
            key=lambda x: x.stat().st_mtime,
            reverse=True
        )

        for old_backup in backups[keep_count:]:
            try:
                shutil.rmtree(old_backup)
                logger.info(f"已删除旧备份: {old_backup.name}")
            except Exception as e:
                logger.error(f"删除备份失败 {old_backup.name}: {e}")


# 装饰器模式：自动恢复包装器
class AutoRecoveringVectorDB:
    """带自动恢复的向量数据库包装器"""

    def __init__(self, vector_db, recovery_manager: DatabaseRecoveryManager):
        self._db = vector_db
        self._recovery = recovery_manager
        self._initialized = False

    async def _ensure_initialized(self):
        """确保数据库已初始化"""
        if not self._initialized:
            # 尝试初始化
            try:
                await self._db.initialize()
                self._initialized = True
            except Exception as e:
                logger.error(f"数据库初始化失败: {e}")

                # 尝试自动恢复
                if await self._recovery.auto_recovery():
                    await self._db.initialize()
                    self._initialized = True
                else:
                    raise

    async def search(self, *args, **kwargs):
        await self._ensure_initialized()
        try:
            return await self._db.search(*args, **kwargs)
        except Exception as e:
            logger.error(f"搜索失败，尝试恢复: {e}")
            self._initialized = False
            await self._ensure_initialized()
            return await self._db.search(*args, **kwargs)

    # 其他方法类似包装...
```

## 7. 配置管理

```python
# src/infrastructure/storage/config.py
from dataclasses import dataclass, field
from typing import Optional
import yaml
from pathlib import Path

@dataclass
class OllamaConfig:
    """Ollama 配置"""
    base_url: str = "http://localhost:11434"
    embedding_model: str = "nomic-embed-text"
    chat_model: str = "llama3.1"
    timeout: int = 120
    max_retries: int = 3


@dataclass
class VectorDBConfig:
    """向量数据库配置"""
    provider: str = "chroma"  # chroma or lancedb
    persist_directory: str = "data/vector_db"
    collection_name: str = "conversations"
    index_type: str = "hnsw"


@dataclass
class ChunkingConfig:
    """切片配置"""
    chunk_size: int = 500
    chunk_overlap: int = 50
    separator: str = "\n\n"


@dataclass
class RetrievalConfig:
    """检索配置"""
    top_k: int = 5
    score_threshold: float = 0.5
    enable_time_decay: bool = True
    decay_factor: float = 0.1


@dataclass
class AppConfig:
    """应用配置"""
    ollama: OllamaConfig = field(default_factory=OllamaConfig)
    vector_db: VectorDBConfig = field(default_factory=VectorDBConfig)
    chunking: ChunkingConfig = field(default_factory=ChunkingConfig)
    retrieval: RetrievalConfig = field(default_factory=RetrievalConfig)
    cache_enabled: bool = True
    cache_dir: str = "data/cache"

    @classmethod
    def from_yaml(cls, config_path: str = "config/default.yaml") -> "AppConfig":
        """从 YAML 文件加载配置"""
        config_file = Path(config_path)
        if not config_file.exists():
            return cls()

        with open(config_file, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)

        return cls(
            ollama=OllamaConfig(**data.get("ollama", {})),
            vector_db=VectorDBConfig(**data.get("vector_db", {})),
            chunking=ChunkingConfig(**data.get("chunking", {})),
            retrieval=RetrievalConfig(**data.get("retrieval", {})),
            cache_enabled=data.get("cache_enabled", True),
            cache_dir=data.get("cache_dir", "data/cache")
        )

    def to_yaml(self, config_path: str = "config/default.yaml"):
        """保存配置到 YAML 文件"""
        config_file = Path(config_path)
        config_file.parent.mkdir(parents=True, exist_ok=True)

        with open(config_file, "w", encoding="utf-8") as f:
            yaml.dump(self.__dict__, f, allow_unicode=True)
```

## 8. 依赖注入容器

```python
# src/application/container.py
from dependency_injector import containers, providers
from dependency_injector.wiring import Provide

class Container(containers.DeclarativeContainer):
    """依赖注入容器"""

    config = providers.Configuration()

    # 基础设施层
    ollama_client = providers.Singleton(
        OllamaClient,
        base_url=config.ollama.base_url,
        timeout=config.ollama.timeout
    )

    embedding_service = providers.Singleton(
        CachedEmbeddingService,
        provider=providers.Singleton(
            OllamaEmbedding,
            base_url=config.ollama.base_url,
            model=config.ollama.embedding_model,
            timeout=config.ollama.timeout
        ),
        cache=providers.Singleton(
            EmbeddingCache,
            cache_dir=config.cache_dir
        )
    )

    vector_database = providers.Singleton(
        ChromaVectorDB if config.vector_db.provider == "chroma" else LanceVectorDB,
        persist_directory=config.vector_db.persist_directory,
        collection_name=config.vector_db.collection_name
    )

    # 应用层
    retrieval_engine = providers.Singleton(
        RetrievalEngine,
        vector_db=vector_database,
        embedding_service=embedding_service,
        config=providers.Singleton(
            RetrievalConfig,
            top_k=config.retrieval.top_k,
            score_threshold=config.retrieval.score_threshold,
            time_decay=config.retrieval.enable_time_decay
        )
    )

    chunker = providers.Singleton(
        DocumentChunker,
        chunk_size=config.chunking.chunk_size,
        chunk_overlap=config.chunking.chunk_overlap,
        separator=config.chunking.separator
    )
```

---

## 总结

本架构文档描述了一个完整的本地化 RAG 系统设计，包括：

1. **分层架构**：应用层、领域层、基础设施层清晰分离
2. **模块化设计**：每个组件职责单一，易于测试和维护
3. **异步优化**：全面使用 async/await 提升性能
4. **错误恢复**：多层次的错误处理和自动恢复机制
5. **中文支持**：专门的编码处理确保中文正确显示
6. **可扩展性**：接口抽象，支持多种实现切换

根据此架构，可以开始实现各个模块。
