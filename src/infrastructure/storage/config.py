"""配置管理模块"""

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
    diversity_penalty: float = 0.0


@dataclass
class CacheConfig:
    """缓存配置"""
    enabled: bool = True
    cache_dir: str = "data/cache"
    memory_ttl: int = 300
    disk_ttl: int = 86400


@dataclass
class LoggingConfig:
    """日志配置"""
    level: str = "INFO"
    file: str = "logs/openclmem.log"
    max_bytes: int = 10485760  # 10MB
    backup_count: int = 3


@dataclass
class AppConfig:
    """应用配置"""
    ollama: OllamaConfig = field(default_factory=OllamaConfig)
    vector_db: VectorDBConfig = field(default_factory=VectorDBConfig)
    chunking: ChunkingConfig = field(default_factory=ChunkingConfig)
    retrieval: RetrievalConfig = field(default_factory=RetrievalConfig)
    cache: CacheConfig = field(default_factory=CacheConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)

    @classmethod
    def from_yaml(cls, config_path: str = "config/default.yaml") -> "AppConfig":
        """从 YAML 文件加载配置

        Args:
            config_path: 配置文件路径

        Returns:
            应用配置对象
        """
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
            cache=CacheConfig(
                enabled=data.get("cache_enabled", True),
                cache_dir=data.get("cache_dir", "data/cache"),
                memory_ttl=data.get("memory_cache_ttl", 300),
                disk_ttl=data.get("disk_cache_ttl", 86400)
            ),
            logging=LoggingConfig(**data.get("logging", {}))
        )

    def to_yaml(self, config_path: str = "config/default.yaml"):
        """保存配置到 YAML 文件

        Args:
            config_path: 配置文件路径
        """
        config_file = Path(config_path)
        config_file.parent.mkdir(parents=True, exist_ok=True)

        # 转换为字典
        data = {
            "ollama": self.ollama.__dict__,
            "vector_db": self.vector_db.__dict__,
            "chunking": self.chunking.__dict__,
            "retrieval": self.retrieval.__dict__,
            "cache_enabled": self.cache.enabled,
            "cache_dir": self.cache.cache_dir,
            "memory_cache_ttl": self.cache.memory_ttl,
            "disk_cache_ttl": self.cache.disk_ttl,
            "logging": self.logging.__dict__
        }

        with open(config_file, "w", encoding="utf-8") as f:
            yaml.dump(data, f, allow_unicode=True)
