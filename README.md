# OpenClMem

Claude Code 项目长效记忆插件 - 本地化 RAG 系统

## 简介

OpenClMem 是一个完全本地化的 RAG（检索增强生成）系统，为 Claude Code 提供持久化对话记忆功能。所有数据存储在本地，通过 Ollama API 调用本地模型，无需任何外部 API 调用。

## 特性

- **完全本地化**：数据不出本地，隐私安全
- **向量检索**：基于 ChromaDB 或 LanceDB 的语义搜索
- **中文优化**：专门的中文编码处理，确保正确显示
- **容错恢复**：自动重试、缓存回退、数据库备份恢复
- **高性能**：批量嵌入优化、多级缓存、异步处理
- **可扩展**：清晰的分层架构，接口抽象
- **Hook 自动化**：与 Claude Code Hook 无缝集成，自动触发记忆检索和保存

## 技术栈

- Python 3.11+
- Ollama API（本地）
- ChromaDB / LanceDB（向量数据库）
- aiohttp（异步 HTTP）

## 安装

```bash
# 安装依赖
pip install -r requirements.txt

# 或使用 pip 安装
pip install -e .
```

## 配置

1. 确保 Ollama 服务运行在 `http://localhost:11434`

2. 拉取所需的模型：
```bash
ollama pull nomic-embed-text
ollama pull llama3.1
```

3. 根据需要修改 `config/default.yaml`

## 使用方法

### Hook 自动化（推荐）

配置 Claude Code Hook 实现全自动记忆管理：

```bash
# 1. 配置 Hook（编辑 .claude/settings.local.json）
{
  "hooks": {
    "UserPromptSubmit": [{
      "matcher": ".*",
      "hooks": [{
        "type": "command",
        "command": "python -m openclmem.cli hook retrieve --conversation-id \"$CLAUDE_CONVERSATION_ID\" --message \"$USER_MESSAGE\"",
        "timeout": 5
      }]
    }]
  }
}

# 2. 配置记忆策略（编辑 config/memory.yaml）
auto_retrieve:
  enabled: true
  top_k: 5

auto_save:
  enabled: true
  n_messages: 3
```

详细配置请参考 [Hook 使用指南](docs/HOOK_USAGE.md)

### 程序化使用

```python
from src.application import Orchestrator
from src.infrastructure.storage.config import AppConfig

# 加载配置
config = AppConfig.from_yaml()

# 创建编排器
orchestrator = Orchestrator(config)

# 存储对话
await orchestrator.store_conversation(
    conversation_id="conv-123",
    messages=[
        {"role": "user", "content": "你好"},
        {"role": "assistant", "content": "你好！有什么可以帮助你的？"}
    ]
)

# 检索相关记忆
results = await orchestrator.retrieve_memory(
    query="我们之前聊了什么？",
    conversation_id="conv-123"
)
```

## 项目结构

```
openclmem/
├── src/
│   ├── application/         # 应用层
│   ├── domain/              # 领域层
│   │   └── hooks/          # Hook 策略引擎
│   ├── infrastructure/      # 基础设施层
│   ├── interfaces/          # 接口适配器
│   │   ├── hooks.py        # Hook 集成层
│   │   └── api/            # Hook API 端点
│   └── cli/                # 命令行接口
├── config/                  # 配置文件
│   ├── default.yaml
│   └── memory.yaml         # Hook 配置
├── data/                    # 数据目录
├── tests/                   # 测试
└── docs/                    # 文档
    └── HOOK_USAGE.md       # Hook 使用指南
```

详细架构说明请参考 [ARCHITECTURE.md](ARCHITECTURE.md)

## Hook 集成

### 工作流程

```
用户输入 → Hook 触发 → 检索相关记忆 → 注入上下文 → 模型回复 → Hook 触发 → 保存对话
```

### 安全防护

- 最大 Hook 深度限制（防止无限循环）
- Hook 超时保护
- 智能跳过无意义对话

### API 端点

- `POST /api/hooks/retrieve` - 检索记忆
- `POST /api/hooks/save` - 保存对话
- `GET /api/hooks/stats` - 获取统计
- `GET /api/hooks/config` - 配置管理

详见 [Hook 使用指南](docs/HOOK_USAGE.md)

## 开发

```bash
# 运行测试
pytest

# 运行单元测试
pytest tests/unit/

# 代码格式化
black src/
ruff check src/

# 类型检查
mypy src/
```

## 启动服务

### 启动 Hook HTTP 服务器

```bash
python scripts/start_server.py
```

服务器将启动在 `http://127.0.0.1:8765`，提供以下端点：

- `POST /hooks/on_user_prompt` - 用户输入 Hook
- `POST /hooks/on_agent_response` - 模型响应 Hook
- `POST /hooks/on_conversation_end` - 对话结束 Hook
- `GET /health` - 健康检查
- `GET /stats` - 统计信息

### 运行 CLI 命令

```bash
# 检索记忆
python -m src.cli hook retrieve --conversation-id "conv_123" --message "测试消息"

# 保存对话
python -m src.cli hook save --conversation-id "conv_123" --user-message "问题" --agent-response "回答"

# 查看统计
python -m src.cli hook stats
```

## 测试

### 单元测试

```bash
pytest tests/unit/ -v
```

### 集成测试

```bash
pytest tests/integration/ -v
```

## License

MIT
