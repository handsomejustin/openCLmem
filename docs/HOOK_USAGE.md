# Hook 自动化使用指南

## 概述

OpenCLMem 的 Hook 功能允许与 Claude Code 无缝集成，自动触发记忆的检索和保存操作，无需手动输入命令。

## 配置

### 1. Claude Code Hook 配置

编辑 `.claude/settings.local.json`：

```json
{
  "hooks": {
    "UserPromptSubmit": [
      {
        "matcher": ".*",
        "hooks": [
          {
            "type": "command",
            "command": "python -m openclmem.cli hook retrieve --conversation-id \"$CLAUDE_CONVERSATION_ID\" --message \"$USER_MESSAGE\"",
            "timeout": 5,
            "async": false
          }
        ]
      }
    ]
  }
}
```

### 2. 记忆系统配置

编辑 `config/memory.yaml`：

```yaml
enabled: true

auto_retrieve:
  enabled: true
  strategy: "always"
  top_k: 5
  score_threshold: 0.5

auto_save:
  enabled: true
  strategy: "every_n_messages"
  n_messages: 3
```

## 工作原理

```
用户输入 → Hook 触发 → 检索相关记忆 → 注入上下文 → 模型生成回复 → Hook 触发 → 保存对话
```

### 防护机制

- 最大 Hook 深度限制（默认 2）
- Hook 超时保护（默认 5 秒）
- 跳过短消息和无意义对话

## 使用示例

### 基础使用

1. 启动 Claude Code
2. 开始对话，系统会自动：
   - 检索相关记忆并注入上下文
   - 每隔 N 条消息保存一次对话

### 手动触发

```bash
# 检索记忆
python -m openclmem.cli hook retrieve \
  --conversation-id "conv_123" \
  --message "如何使用 API？"

# 保存对话
python -m openclmem.cli hook save \
  --conversation-id "conv_123" \
  --user-message "如何使用 API？" \
  --agent-response "使用 API 需要..."

# 查看统计
python -m openclmem.cli hook stats
```

## API 接口

### POST /api/hooks/retrieve

检索相关记忆。

**请求体**：
```json
{
  "conversation_id": "conv_123",
  "message": "用户消息",
  "top_k": 5,
  "score_threshold": 0.5
}
```

**响应**：
```json
{
  "success": true,
  "context": "[记忆 1] ...",
  "results_count": 5,
  "execution_time_ms": 123
}
```

### POST /api/hooks/save

保存对话记忆。

**请求体**：
```json
{
  "conversation_id": "conv_123",
  "user_message": "用户消息",
  "agent_response": "模型回复",
  "async_mode": true
}
```

**响应**：
```json
{
  "success": true,
  "conversation_id": "conv_123",
  "async_mode": true
}
```

### GET /api/hooks/stats

获取 Hook 统计信息。

**响应**：
```json
{
  "retrieve_triggered": 156,
  "retrieve_success": 148,
  "save_triggered": 52,
  "save_success": 48,
  "current_hook_depth": 0
}
```

## 策略配置

### 保存策略

- `every_message`: 每条消息都保存
- `every_n_messages`: 每隔 N 条消息保存一次
- `semantic_change`: 话题变化时保存
- `importance`: 基于重要性评分保存

### 检索策略

- `always`: 总是检索
- `keyword`: 关键词匹配时检索
- `confidence`: 置信度低于阈值时检索

## 故障排查

### Hook 未触发

1. 检查 `.claude/settings.local.json` 配置
2. 确认 `config/memory.yaml` 中 `enabled: true`
3. 查看日志文件

### 无限循环

如果遇到无限循环，系统会自动在达到最大深度时停止。可以调整配置：

```yaml
protection:
  max_hook_depth: 2  # 增加/减少深度限制
```

### 性能问题

如果 Hook 响应过慢：

1. 减少 `top_k` 值
2. 提高 `score_threshold`
3. 启用缓存
4. 使用异步模式

## 高级配置

### 智能触发策略

```yaml
smart_strategy:
  enabled: true
  complexity_weight: 0.4
  topic_change_weight: 0.4
  history_weight: 0.2
```

### 自定义跳过规则

```yaml
skip_rules:
  skip_confirmations: true
  confirmation_patterns:
    - "^(好的|嗯|是的)$"
    - "^(谢谢|感谢)$"
```
