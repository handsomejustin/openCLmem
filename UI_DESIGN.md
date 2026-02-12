# Claude Code 记忆插件 Web UI 设计文档

## 项目概述

**项目名称**: OpenCLMem - Claude Code 长效记忆管理界面

**设计目标**: 为本地 RAG 记忆系统提供简洁、高效的 Web 管理界面

**核心理念**: 快速检索、直观管理、轻量部署

---

## 1. 整体架构

### 1.1 系统架构图

```
┌─────────────────────────────────────────────────────────────────┐
│                         用户浏览器                                │
├─────────────────────────────────────────────────────────────────┤
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐              │
│  │   主页面     │  │   搜索页    │  │   详情页     │              │
│  │  /index     │  │  /search    │  │  /detail    │              │
│  └─────────────┘  └─────────────┘  └─────────────┘              │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                       后端服务 (FastAPI)                          │
├─────────────────────────────────────────────────────────────────┤
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐              │
│  │ 记忆检索API  │  │ 记忆管理API  │  │  统计API    │              │
│  └─────────────┘  └─────────────┘  └─────────────┘              │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                       数据存储层                                  │
├─────────────────────────────────────────────────────────────────┤
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐              │
│  │ 向量数据库   │  │  元数据存储  │  │  配置文件    │              │
│  │ (Chroma)    │  │  (SQLite)   │  │  (JSON)     │              │
│  └─────────────┘  └─────────────┘  └─────────────┘              │
└─────────────────────────────────────────────────────────────────┘
```

### 1.2 技术栈推荐

| 层级 | 推荐技术 | 说明 |
|------|----------|------|
| 前端框架 | Vue 3 + Vite | 轻量、响应式、组件化 |
| UI 组件库 | Element Plus | 成熟、功能完整 |
| 状态管理 | Pinia | Vue 官方推荐 |
| 样式方案 | Tailwind CSS | 快速开发、响应式 |
| 图表库 | ECharts | 功能强大的统计图表 |
| 后端框架 | FastAPI | 现代、异步、自动文档 |
| 通信协议 | REST API + SSE | 标准化 + 实时更新 |

**备选方案**:
- 极简方案: 纯 HTML + HTMX + Jinja2 模板
- 重度方案: React + Next.js

---

## 2. 页面结构设计

### 2.1 页面导航图

```mermaid
graph TD
    A[首页 /] --> B[搜索页 /search]
    A --> C[统计页 /stats]
    A --> D[设置页 /settings]
    A --> H[Hook监控页 /hooks]

    B --> E[详情页 /detail/:id]
    C --> E
    H --> E

    A --> |点击记忆卡片| E
    E --> |返回| A
    E --> |相关记忆| B
    H --> |Hook事件详情| E
```

### 2.2 页面布局

#### 2.2.1 全局布局

```
┌────────────────────────────────────────────────────────────┐
│  ┌──────┐  OpenCLMem         🔍 📊 ⚙️          👤        │  ← 顶部导航栏
│  │ Logo │  ─────────────────────────────────────          │
│  └──────┘                                                    │
├────────────────────────────────────────────────────────────┤
│                                                            │
│                        主内容区域                            │
│                                                            │
│                                                            │
└────────────────────────────────────────────────────────────┘
│  首页  |  搜索  |  统计  |  Hooks  |  设置                          │  ← 底部/侧边导航
└────────────────────────────────────────────────────────────┘
```

#### 2.2.2 首页布局 (/)

```
┌────────────────────────────────────────────────────────────┐
│  首页                                    [筛选: ▼全部项目]   │
├────────────────────────────────────────────────────────────┤
│  ┌──────────────────────────────────────────────────────┐  │
│  │ 📊 快速统计                                            │  │
│  │ ┌─────┐ ┌─────┐ ┌─────┐ ┌─────┐                    │  │
│  │ │128  │ │ 3.2M│ │ 15  │ │ 89% │                    │  │
│  │ │记忆数│ │大小 │ │项目 │ │健康 │                    │  │
│  │ └─────┘ └─────┘ └─────┘ └─────┘                    │  │
│  └──────────────────────────────────────────────────────┘  │
│                                                            │
│  ┌──────────────────────────────────────────────────────┐  │
│  │ ⏱️ 时间线视图                                          │  │
│  │                                                       │  │
│  │  2024-01-15 ──────────────────────────────────────    │  │
│  │  ┌─────────────────────────────────────────────┐     │  │
│  │  │ 📁 my-project │ 14:23 │ Claude/用户对话      │     │  │
│  │  │ ─────────────────────────────────────────   │     │  │
│  │  │ 讨论了 API 集成问题，涉及认证流程设计...      │     │  │
│  │  │ [标签: api, auth] [查看详情 →]              │     │  │
│  │  └─────────────────────────────────────────────┘     │  │
│  │                                                       │  │
│  │  2024-01-14 ──────────────────────────────────────    │  │
│  │  ┌─────────────────────────────────────────────┐     │  │
│  │  │ 📁 blog-generator │ 09:15 │ 架构设计讨论    │     │  │
│  │  │ ─────────────────────────────────────────   │     │  │
│  │  │ 确定了使用 FastAPI + Vue 的技术栈...         │     │  │
│  │  │ [标签: architecture, vue] [查看详情 →]      │     │  │
│  │  └─────────────────────────────────────────────┘     │  │
│  │                                                       │  │
│  └──────────────────────────────────────────────────────┘  │
└────────────────────────────────────────────────────────────┘
```

#### 2.2.3 搜索页布局 (/search)

```
┌────────────────────────────────────────────────────────────┐
│  🔍 搜索                                        [高级筛选 ▼]│
├────────────────────────────────────────────────────────────┤
│  ┌──────────────────────────────────────────────────────┐  │
│  │ 🔎 [输入关键词...]                    [搜索按钮]      │  │
│  └──────────────────────────────────────────────────────┘  │
│                                                            │
│  筛选条件:                                                  │
│  ┌─────┐ ┌─────┐ ┌─────┐ ┌──────────┐                   │
│  │项目 │ │类型 │ │时间 │ │  标签    │                   │
│  │全部▼│ │全部▼│ │全部▼│ │ [add+]   │                   │
│  └─────┘ └─────┘ └─────┘ └──────────┘                   │
│                                                            │
│  排序: [相关度 ▼] 时间 ↑                                   │
│                                                            │
│  ┌──────────────────────────────────────────────────────┐  │
│  │ 搜索结果 (共 23 条)                      [列表/卡片▼] │  │
│  │                                                       │  │
│  │  ┌─────────────────────────────────────────────┐     │  │
│  │  │ 🟢 相关度: 95%                               │     │  │
│  │  │ 2024-01-15 │ my-project │ 3 条关联          │     │  │
│  │  │                                      │     │  │
│  │  │ 在讨论 API 认证时，我们确定使用 JWT 方案... │     │  │
│  │  │ [api, auth, jwt] [查看详情 →]              │     │  │
│  │  └─────────────────────────────────────────────┘     │  │
│  │                                                       │  │
│  │  ┌─────────────────────────────────────────────┐     │  │
│  │  │ 🟡 相关度: 87%                               │     │  │
│  │  │ 2024-01-10 │ backend-api │ 5 条关联         │     │  │
│  │  │                                       │     │  │
│  │  │ 之前的 OAuth 实现有安全漏洞，需要修复...    │     │  │
│  │  │ [oauth, security] [查看详情 →]             │     │  │
│  │  └─────────────────────────────────────────────┘     │  │
│  │                                                       │  │
│  └──────────────────────────────────────────────────────┘  │
└────────────────────────────────────────────────────────────┘
```

#### 2.2.4 详情页布局 (/detail/:id)

```
┌────────────────────────────────────────────────────────────┐
│  ← 返回                      记忆详情          [编辑] [删除]│
├────────────────────────────────────────────────────────────┤
│  ┌──────────────────────────────────────────────────────┐  │
│  │ 元信息                                                 │  │
│  │ ─────────────────────────────────────────────────     │  │
│  │ 📁 项目: my-project                                   │  │
│  │ 📅 时间: 2024-01-15 14:23:45                          │  │
│  │ 🏷️ 标签: api, auth, jwt, security                    │  │
│  │ 🔗 ID: mem_abc123xyz                                  │  │
│  └──────────────────────────────────────────────────────┘  │
│                                                            │
│  ┌──────────────────────────────────────────────────────┐  │
│  │ 对话内容                                               │  │
│  │ ─────────────────────────────────────────────────     │  │
│  │                                                       │  │
│  │ 👤 用户:                                               │  │
│  │ 我们应该如何设计 API 认证系统？                         │  │
│  │                                                       │  │
│  │ 🤖 Claude:                                             │  │
│  │ 对于 API 认证，我建议使用 JWT (JSON Web Token)...      │  │
│  │ 详细说明了 JWT 的结构、优势、实现方案...                │  │
│  │                                                       │  │
│  │ 👤 用户:                                               │  │
│  │ 那关于 token 刷新呢？                                   │  │
│  │                                                       │  │
│  │ 🤖 Claude:                                             │  │
│  │ Token 刷新可以使用 refresh token 机制...               │  │
│  │                                                       │  │
│  └──────────────────────────────────────────────────────┘  │
│                                                            │
│  ┌──────────────────────────────────────────────────────┐  │
│  │ 向量信息                                               │  │
│  │ ─────────────────────────────────────────────────     │  │
│  │ 📊 维度: 1536 │ 模型: text-embedding-ada-002          │  │
│  │ [显示向量预览] [查看相似记忆]                          │  │
│  └──────────────────────────────────────────────────────┘  │
│                                                            │
│  ┌──────────────────────────────────────────────────────┐  │
│  │ 相关记忆                                               │  │
│  │ ─────────────────────────────────────────────────     │  │
│  │                                                       │  │
│  │  🔗 OAuth 实现问题讨论 (相关度: 92%)                   │  │
│  │  2024-01-10 │ backend-api                            │  │
│  │                                                       │  │
│  │  🔗 Session 管理方案 (相关度: 85%)                     │  │
│  │  2024-01-08 │ auth-service                           │  │
│  │                                                       │  │
│  └──────────────────────────────────────────────────────┘  │
└────────────────────────────────────────────────────────────┘
```

#### 2.2.5 Hook 监控页布局 (/hooks)

```
┌────────────────────────────────────────────────────────────┐
│  🔗 Hook 监控                              [启用全部] [清空]│
├────────────────────────────────────────────────────────────┤
│  ┌──────────────────────────────────────────────────────┐  │
│  │ 🔌 Hook 服务器状态                                   │  │
│  │ ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐     │  │
│  │ │ 🟢 运行中│ │127.0.0.1│ │  8765   │ │ 4/4 Hook│     │  │
│  │ │ 服务器  │ │  地址   │ │  端口   │ │  已启用 │     │  │
│  │ └─────────┘ └─────────┘ └─────────┘ └─────────┘     │  │
│  │ ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐     │  │
│  │ │  2,456  │ │   12    │ │  98.5%  │ │  平均45ms│     │  │
│  │ │ 总触发数 │ │ 阻止数  │ │ 成功率  │ │  执行耗时│     │  │
│  │ └─────────┘ └─────────┘ └─────────┘ └─────────┘     │  │
│  └──────────────────────────────────────────────────────┘  │
│                                                            │
│  ┌──────────────────────────────────────────────────────┐  │
│  │ 🎛️ Hook 配置                                          │  │
│  │                                                       │  │
│  │  ┌──────────────────────────────────────────────┐    │  │
│  │  │ 🟢 on_conversation_start (对话开始 Hook)      │    │  │
│  │  │ ─────────────────────────────────────────     │    │  │
│  │  │ 触发时机: 对话开始时                             │    │  │
│  │  │ 功能: 初始化对话缓冲区                           │    │  │
│  │  │ 最后触发: 5分钟前 │ 触发: 45 │ 成功: 45        │    │  │
│  │  │ [暂停] [配置] [查看日志]                       │    │  │
│  │  └──────────────────────────────────────────────┘    │  │
│  │                                                       │  │
│  │  ┌──────────────────────────────────────────────┐    │  │
│  │  │ 🟢 on_before_prompt (提示词前 Hook)           │    │  │
│  │  │ ─────────────────────────────────────────     │    │  │
│  │  │ 触发时机: 用户提问前                             │    │  │
│  │  │ 功能: 检索记忆 → 注入提示词                     │    │  │
│  │  │ 最后触发: 2分钟前 │ 触发: 1234 │ 成功: 1200     │    │  │
│  │  │ [暂停] [配置] [查看日志]                       │    │  │
│  │  │                                                  │    │  │
│  │  │ 配置: autoRetrieve=true │ minSimilarity=0.5     │    │  │
│  │  │       maxContextLength=2000 │ position=before   │    │  │
│  │  └──────────────────────────────────────────────┘    │  │
│  │                                                       │  │
│  │  ┌──────────────────────────────────────────────┐    │  │
│  │  │ 🟢 on_after_response (响应后 Hook)             │    │  │
│  │  │ ─────────────────────────────────────────     │    │  │
│  │  │ 触发时机: AI 回答后                              │    │  │
│  │  │ 功能: 缓存消息 → 满足条件时保存                 │    │  │
│  │  │ 最后触发: 2分钟前 │ 触发: 1234 │ 缓冲: 8条     │    │  │
│  │  │ [暂停] [配置] [查看日志]                       │    │  │
│  │  │                                                  │    │  │
│  │  │ 配置: autoSave=true │ minMessages=2              │    │  │
│  │  │       debounceSeconds=1.0                       │    │  │
│  │  └──────────────────────────────────────────────┘    │  │
│  │                                                       │  │
│  │  ┌──────────────────────────────────────────────┐    │  │
│  │  │ 🟢 on_conversation_end (对话结束 Hook)         │    │  │
│  │  │ ─────────────────────────────────────────     │    │  │
│  │  │ 触发时机: 对话结束时                             │    │  │
│  │  │ 功能: 保存所有缓冲消息                           │    │  │
│  │  │ 最后触发: 1小时前 │ 触发: 45 │ 成功: 45         │    │  │
│  │  │ [暂停] [配置] [查看日志]                       │    │  │
│  │  └──────────────────────────────────────────────┘    │  │
│  └──────────────────────────────────────────────────────┘  │
│                                                            │
│  ┌──────────────────────────────────────────────────────┐  │
│  │ 📋 实时事件流 (SSE)                          [暂停滚动]│  │
│  │ ─────────────────────────────────────────────────     │  │
│  │                                                       │  │
│  │  ✅ [14:23:45] on_before_prompt                     │  │
│  │     对话: conv-abc123 │ 上下文ID: ctx-uuid-001     │  │
│  │     检索到 3 条相关记忆 (最高相关度: 0.92)          │  │
│  │     注入上下文长度: 234 字符                         │  │
│  │     [查看详情]                                       │  │
│  │                                                       │  │
│  │  ✅ [14:23:48] on_after_response                     │  │
│  │     对话: conv-abc123 │ 上下文ID: ctx-uuid-001     │  │
│  │     已缓冲 2 条消息 (user, assistant)              │  │
│  │     [查看详情]                                       │  │
│  │                                                       │  │
│  │  ✅ [14:25:12] on_conversation_end                   │  │
│  │     对话: conv-def456                               │  │
│  │     已保存 8 条缓冲消息                             │  │
│  │     [查看详情]                                       │  │
│  │                                                       │  │
│  │  ⚠️  [14:26:30] on_before_prompt                     │  │
│  │     对话: conv-xyz789                               │  │
│  │     被守卫阻止 (递归深度已达上限)                   │  │
│  │     递归深度: 3 │ parentContextId: ctx-uuid-002     │  │
│  │     [查看详情]                                       │  │
│  │                                                       │  │
│  └──────────────────────────────────────────────────────┘  │
│                                                            │
│  ┌──────────────────────────────────────────────────────┐  │
│  │ 🛡️ HookGuard 状态                                    │  │
│  │ ─────────────────────────────────────────────────     │  │
│  │  活跃对话: 3 │ 最大递归深度: 3 │ 当前未超过限制       │  │
│  └──────────────────────────────────────────────────────┘  │
└────────────────────────────────────────────────────────────┘
```

#### 2.2.6 统计页布局 (/stats)

```
┌────────────────────────────────────────────────────────────┐
│  📊 统计                                       [刷新] [导出]│
├────────────────────────────────────────────────────────────┤
│  ┌──────────────────────────────────────────────────────┐  │
│  │ 总览指标                                               │  │
│  │ ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐     │  │
│  │ │   128   │ │  3.2MB  │ │    15   │ │   45天   │     │  │
│  │ │ 总记忆数 │ │ 存储大小 │ │  项目数 │ │ 使用天数 │     │  │
│  │ └─────────┘ └─────────┘ └─────────┘ └─────────┘     │  │
│  └──────────────────────────────────────────────────────┘  │
│                                                            │
│  ┌───────────────────────────────────────┐ ┌────────────┐ │
│  │ 记忆增长趋势 (30天)                    │ │ 项目分布   │ │
│  │ ┌─────────────────────────────────┐   │ │            │ │
│  │ │     ╱╲                          │   │ │ my-project │ │
│  │ │    ╱  ╲    ╱╲                   │   │ │ ████████  │ │
│  │ │   ╱    ╲  ╱  ╲    ╱╲            │   │ │ blog-gen  │ │
│  │ │  ╱      ╲╱    ╲  ╱  ╲           │   │ │ ████      │ │
│  │ │ ╱              ╲╱    ╲    ╱╲    │   │ │ api       │ │
│  │ │────────────────────────────────│   │ │ ██        │ │
│  │ │ 1/1  1/8  1/15  1/22  1/29     │   │ │ ...        │ │
│  │ └─────────────────────────────────┘   │ └────────────┘ │
│  └───────────────────────────────────────┘               │
│                                                            │
│  ┌───────────────────────────────────────┐ ┌────────────┐ │
│  │ 热门话题 (Top 10)                      │ │ 活跃时段   │ │
│  │ ┌─────────────────────────────────┐   │ │            │ │
│  │ │ API 设计        ████████████ 32 │   │ │  9-12点    │ │
│  │ │ 架构讨论        ████████░░░░░ 24 │   │ │ ████████  │ │
│  │ │ Bug 修复        ██████░░░░░░░░ 18 │   │ │ 14-18点   │ │
│  │ │ 代码审查        ████░░░░░░░░░░ 12 │   │ │ ██████░░  │ │
│  │ │ 需求分析        ██░░░░░░░░░░░░  8 │   │ │ ...       │ │
│  │ └─────────────────────────────────┘   │ └────────────┘ │
│  └───────────────────────────────────────┘               │
│                                                            │
│  ┌──────────────────────────────────────────────────────┐  │
│  │ 存储健康度                                             │  │
│  │ ┌────────────────────────────────────────────────┐   │  │
│  │ │ 向量数据库: 🟢 正常 │ 备份: 🟢 已更新          │   │  │
│  │ │ 索引状态: 🟢 优化完成 │ 压缩: 🟢 足够空间      │   │  │
│  │ └────────────────────────────────────────────────┘   │  │
│  └──────────────────────────────────────────────────────┘  │
└────────────────────────────────────────────────────────────┘
```

---

## 3. 核心组件设计

### 3.1 时间线组件 (Timeline)

**功能**: 按时间顺序展示记忆记录

**交互**:
- 滚动加载更多
- 点击日期折叠/展开当天记录
- 记录卡片悬停显示快捷操作

**状态**:
```typescript
interface TimelineState {
  records: MemoryRecord[]
  loading: boolean
  hasMore: boolean
  dateGroups: Map<string, MemoryRecord[]>
}
```

**事件**:
- `onRecordClick(id: string)` - 跳转详情
- `onLoadMore()` - 加载更多
- `onDateToggle(date: string)` - 折叠/展开

### 3.2 搜索框组件 (SearchBox)

**功能**: 实时搜索与筛选

**交互**:
- 输入防抖 (300ms)
- 快捷键支持 (Ctrl+K 聚焦)
- 语音输入 (可选)

**高级筛选**:
```typescript
interface SearchFilters {
  keyword: string
  projects: string[]
  types: ('conversation' | 'decision' | 'code')[]
  dateRange: [Date, Date] | null
  tags: string[]
  minSimilarity?: number
}
```

### 3.3 记忆卡片组件 (MemoryCard)

**布局**: 头部信息 + 摘要内容 + 底部操作

**内容结构**:
```
┌────────────────────────────────────────┐
│ 🟦 项目名  │  2024-01-15 14:23  │  ⋮   │ ← 头部
├────────────────────────────────────────┤
│ 讨论了 API 集成问题，涉及认证流程...     │ ← 摘要
│ 用户: 如何设计认证系统？                │   (2-3行)
│ Claude: 建议使用 JWT...                │
├────────────────────────────────────────┤
│ 🏷️ api, auth  │  🔗 3条关联  │  查看→ │ ← 底部
└────────────────────────────────────────┘
```

**交互**:
- 悬停显示相关度 (搜索结果)
- 点击卡片跳转详情
- 长按显示快捷菜单

### 3.4 统计图表组件 (StatsChart)

**类型**:
1. 折线图 - 记忆增长趋势
2. 饼图 - 项目/话题分布
3. 柱状图 - 活跃时段/热门话题
4. 仪表盘 - 存储健康度

**配置**:
```typescript
interface ChartConfig {
  type: 'line' | 'pie' | 'bar' | 'gauge'
  data: any
  options: {
    responsive: true
    animation: boolean
    theme: 'light' | 'dark'
  }
}
```

### 3.5 标签选择器 (TagSelector)

**功能**: 标签筛选与输入

**交互**:
- 点击已有标签进行筛选
- 输入新标签创建
- X 删除标签
- 支持标签分组

### 3.6 Hook 状态卡片 (HookStatusCard)

**功能**: 显示单个 Hook 的运行状态

**状态指示**:
- 🟢 绿色 - 运行中
- 🟡 黄色 - 暂停
- 🔴 红色 - 错误
- ⚪ 灰色 - 禁用

**交互**:
- 点击卡片展开详细配置
- 暂停/恢复按钮
- 查看日志按钮
- 配置编辑按钮

### 3.7 实时事件流 (EventStream)

**功能**: 实时显示 Hook 触发事件

**事件类型**:
- ✅ 成功事件
- ⚠️ 警告事件
- ❌ 错误事件
- ℹ️ 信息事件

**交互**:
- 自动滚动到最新事件
- 可暂停滚动
- 点击事件查看详情
- 筛选事件类型

---

## 4. API 设计

### 4.1 记忆检索 API

#### GET /api/memories
获取记忆列表

**Query 参数**:
```typescript
{
  page?: number        // 页码，默认 1
  limit?: number       // 每页数量，默认 20
  project?: string     // 项目筛选
  startDate?: string   // 起始日期 ISO 8601
  endDate?: string     // 结束日期 ISO 8601
  tags?: string[]      // 标签筛选
  sort?: '-date' | '+date' | '-relevance'  // 排序
}
```

**响应**:
```json
{
  "success": true,
  "data": {
    "items": [
      {
        "id": "mem_abc123",
        "project": "my-project",
        "timestamp": "2024-01-15T14:23:45Z",
        "summary": "讨论了 API 认证问题...",
        "tags": ["api", "auth"],
        "metadata": {
          "message_count": 8,
          "tokens": 1234
        }
      }
    ],
    "pagination": {
      "page": 1,
      "limit": 20,
      "total": 128,
      "totalPages": 7
    }
  }
}
```

#### GET /api/memories/:id
获取记忆详情

**响应**:
```json
{
  "success": true,
  "data": {
    "id": "mem_abc123",
    "project": "my-project",
    "timestamp": "2024-01-15T14:23:45Z",
    "tags": ["api", "auth", "jwt"],
    "conversation": [
      {
        "role": "user",
        "content": "如何设计 API 认证？"
      },
      {
        "role": "assistant",
        "content": "我建议使用 JWT..."
      }
    ],
    "vector": {
      "id": "vec_xyz789",
      "dimension": 1536,
      "model": "text-embedding-ada-002"
    },
    "related": [
      {"id": "mem_def456", "similarity": 0.92}
    ]
  }
}
```

### 4.2 搜索 API

#### POST /api/search
语义搜索

**请求体**:
```json
{
  "query": "API 认证方案",
  "filters": {
    "projects": ["my-project"],
    "tags": ["api"],
    "dateRange": ["2024-01-01", "2024-01-31"]
  },
  "limit": 20,
  "threshold": 0.7  // 相似度阈值
}
```

**响应**:
```json
{
  "success": true,
  "data": {
    "query": "API 认证方案",
    "results": [
      {
        "id": "mem_abc123",
        "similarity": 0.95,
        "highlights": [
          "建议使用 <mark>JWT</mark> 进行 <mark>API 认证</mark>..."
        ],
        "record": { /* MemoryRecord */ }
      }
    ],
    "suggestions": ["OAuth 2.0", "Session 管理"]
  }
}
```

### 4.3 记忆管理 API

#### PUT /api/memories/:id
更新记忆

**请求体**:
```json
{
  "tags": ["api", "auth", "security"],
  "summary": "讨论了 API 认证与安全问题..."
}
```

#### DELETE /api/memories/:id
删除记忆

**响应**:
```json
{
  "success": true,
  "data": {
    "deleted": "mem_abc123",
    "timestamp": "2024-01-15T15:00:00Z"
  }
}
```

#### POST /api/memories/:id/archive
归档记忆

**响应**: 同 DELETE，但数据保留在归档中

### 4.4 统计 API

#### GET /api/stats
获取统计概览

**响应**:
```json
{
  "success": true,
  "data": {
    "overview": {
      "totalMemories": 128,
      "storageSize": 3355444,
      "projectCount": 15,
      "daysActive": 45
    },
    "trend": {
      "daily": [
        {"date": "2024-01-01", "count": 5},
        {"date": "2024-01-02", "count": 8}
      ]
    },
    "projects": [
      {"name": "my-project", "count": 32},
      {"name": "blog-generator", "count": 24}
    ],
    "topics": [
      {"name": "API 设计", "count": 32},
      {"name": "架构讨论", "count": 24}
    ],
    "health": {
      "vectorDb": "healthy",
      "backup": "current",
      "indexStatus": "optimized"
    }
  }
}
```

#### GET /api/stats/export
导出统计数据

**Query**: `format=json` | `format=csv`

### 4.5 实时更新 (SSE)

#### GET /api/stream
Server-Sent Events 流

**事件类型**:
```typescript
type StreamEvent =
  | { type: 'memory_added', data: MemoryRecord }
  | { type: 'memory_updated', data: MemoryRecord }
  | { type: 'memory_deleted', data: { id: string } }
  | { type: 'stats_updated', data: StatsOverview }
  | { type: 'hook_triggered', data: HookEvent }
  | { type: 'hook_error', data: HookError }
```

### 4.6 Hook 管理 API

#### GET /api/hooks
获取所有 Hook 状态

**响应**:
```json
{
  "success": true,
  "data": {
    "hooks": [
      {
        "id": "on_user_prompt",
        "name": "用户输入 Hook (上下文注入)",
        "description": "用户输入时自动检索相关记忆并注入上下文",
        "enabled": true,
        "config": {
          "autoRetrieve": true,
          "retrieveTopK": 5,
          "retrieveScoreThreshold": 0.5,
          "retrieveMaxTokens": 1000,
          "injectMode": "system",
          "injectPosition": "before"
        },
        "stats": {
          "retrieveTriggered": 1234,
          "retrieveSuccess": 1200,
          "retrieveFailed": 34,
          "lastTriggered": "2024-01-15T14:23:45Z"
        }
      },
      {
        "id": "on_agent_response",
        "name": "模型输出 Hook (自动保存)",
        "description": "模型回复后自动保存对话到记忆库",
        "enabled": true,
        "config": {
          "autoSave": true,
          "saveThreshold": 3,
          "skipShortMessages": true,
          "minMessageLength": 10
        },
        "stats": {
          "saveTriggered": 456,
          "saveSuccess": 450,
          "saveSkipped": 234,
          "lastTriggered": "2024-01-15T14:23:48Z"
        }
      },
      {
        "id": "on_conversation_end",
        "name": "对话结束 Hook",
        "description": "对话结束时执行清理和总结",
        "enabled": true,
        "config": {},
        "stats": {}
      }
    ],
    "summary": {
      "totalHooks": 3,
      "enabledHooks": 3,
      "totalTriggers": 1690,
      "totalErrors": 34
    }
  }
}
```

#### PUT /api/hooks/:id
更新 Hook 配置

**请求体**:
```json
{
  "enabled": true,
  "config": {
    "autoRetrieve": true,
    "retrieveTopK": 5,
    "retrieveScoreThreshold": 0.6,
    "retrieveMaxTokens": 1500,
    "injectMode": "system"
  }
}
```

#### GET /api/hooks/:id/logs
获取 Hook 执行日志

**Query 参数**:
- `limit`: 返回条数 (默认 50)
- `level`: 日志级别 (all/info/warn/error)
- `offset`: 分页偏移量

**响应**:
```json
{
  "success": true,
  "data": {
    "logs": [
      {
        "timestamp": "2024-01-15T14:23:45Z",
        "level": "info",
        "message": "检索到 3 条相关记忆",
        "details": {
          "conversationId": "conv-abc123",
          "hookChainId": "uuid-123",
          "results": [
            {"content": "...", "score": 0.92},
            {"content": "...", "score": 0.87},
            {"content": "...", "score": 0.78}
          ]
        }
      },
      {
        "timestamp": "2024-01-15T14:23:48Z",
        "level": "info",
        "message": "已保存对话记忆",
        "details": {
          "conversationId": "conv-abc123",
          "hookChainId": "uuid-123",
          "messageCount": 8
        }
      }
    ],
    "pagination": {
      "total": 1234,
      "limit": 50,
      "offset": 0
    }
  }
}
```

#### POST /api/hooks/test/:id
测试 Hook 触发

**请求体**:
```json
{
  "conversationId": "test-conv",
  "userMessage": "测试消息"
}
```

**响应**:
```json
{
  "success": true,
  "data": {
    "testResult": "passed",
    "duration": 245,
    "output": "Hook执行成功",
    "retrieved": [
      {"content": "...", "score": 0.92}
    ]
  }
}
```

#### GET /api/hooks/stats
获取 Hook 统计概览

**响应**:
```json
{
  "success": true,
  "data": {
    "overview": {
      "totalTriggers": 1690,
      "successCount": 1650,
      "errorCount": 34,
      "skipCount": 234,
      "successRate": 0.976
    },
    "byHook": {
      "on_user_prompt": {
        "retrieveTriggered": 1234,
        "retrieveSuccess": 1200,
        "retrieveFailed": 34
      },
      "on_agent_response": {
        "saveTriggered": 456,
        "saveSuccess": 450,
        "saveSkipped": 234
      }
    },
    "recentActivity": [
      {"timestamp": "2024-01-15T14:23:48Z", "hook": "on_agent_response", "status": "success"},
      {"timestamp": "2024-01-15T14:23:45Z", "hook": "on_user_prompt", "status": "success"}
    ]
  }
}
```

---

## 5. 视觉设计规范

### 5.1 色彩系统

| 用途 | 主色 | 十六进制 | 说明 |
|------|------|----------|------|
| 主色 | Primary | `#409EFF` | 品牌色，用于按钮、链接 |
| 成功 | Success | `#67C23A` | 正常状态、完成标记 |
| 警告 | Warning | `#E6A23C` | 注意事项 |
| 危险 | Danger | `#F56C6C` | 删除、错误 |
| 信息 | Info | `#909399` | 次要信息 |

**背景色**:
- 主背景: `#FFFFFF` / `#1A1A1A` (暗色)
- 次级背景: `#F5F7FA` / `#2C2C2C`
- 卡片背景: `#FFFFFF` / `#252525`

**文字色**:
- 主文字: `#303133` / `#E5EAF3`
- 次要文字: `#606266` / `#A3A6AD`
- 占位文字: `#C0C4CC` / `#6C6E72`

### 5.2 字体规范

```css
/* 基础字体 */
font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto,
             'Helvetica Neue', Arial, 'Noto Sans', sans-serif;

/* 代码字体 */
font-family: 'Fira Code', 'Consolas', 'Monaco', monospace;

/* 字号 */
--font-size-xs: 12px;
--font-size-sm: 13px;
--font-size-base: 14px;
--font-size-md: 16px;
--font-size-lg: 18px;
--font-size-xl: 20px;
```

### 5.3 间距规范

```css
--spacing-xs: 4px;
--spacing-sm: 8px;
--spacing-md: 16px;
--spacing-lg: 24px;
--spacing-xl: 32px;
--spacing-xxl: 48px;
```

### 5.4 圆角与阴影

```css
/* 圆角 */
--radius-sm: 4px;
--radius-md: 8px;
--radius-lg: 12px;
--radius-full: 9999px;

/* 阴影 */
--shadow-sm: 0 1px 2px rgba(0, 0, 0, 0.05);
--shadow-md: 0 4px 6px rgba(0, 0, 0, 0.07);
--shadow-lg: 0 10px 15px rgba(0, 0, 0, 0.1);
```

### 5.5 动画规范

```css
/* 过渡时间 */
--transition-fast: 150ms;
--transition-base: 300ms;
--transition-slow: 500ms;

/* 缓动函数 */
--ease-in-out: cubic-bezier(0.4, 0, 0.2, 1);
```

---

## 6. 交互流程

### 6.1 浏览记忆流程

```mermaid
sequenceDiagram
    participant U as 用户
    participant F as 前端
    participant B as 后端

    U->>F: 打开首页
    F->>B: GET /api/memories?limit=20
    B-->>F: 返回记忆列表
    F-->>U: 展示时间线

    U->>F: 滚动到底部
    F->>B: GET /api/memories?page=2
    B-->>F: 返回更多记忆
    F-->>U: 追加展示

    U->>F: 点击记忆卡片
    F->>B: GET /api/memories/:id
    B-->>F: 返回详情
    F-->>U: 展示详情页
```

### 6.2 搜索记忆流程

```mermaid
sequenceDiagram
    participant U as 用户
    participant F as 前端
    participant B as 后端

    U->>F: 输入搜索关键词
    F->>F: 防抖 300ms
    F->>B: POST /api/search {query}
    B-->>F: 返回搜索结果
    F-->>U: 展示结果列表

    U->>F: 点击筛选条件
    F->>B: POST /api/search {query, filters}
    B-->>F: 返回筛选结果
    F-->>U: 更新结果列表
```

### 6.3 管理记忆流程

```mermaid
sequenceDiagram
    participant U as 用户
    participant F as 前端
    participant B as 后端

    U->>F: 打开记忆详情
    F->>B: GET /api/memories/:id
    B-->>F: 返回详情
    F-->>U: 展示详情

    U->>F: 点击编辑按钮
    F-->>U: 显示编辑表单

    U->>F: 修改标签、摘要
    U->>F: 保存修改
    F->>B: PUT /api/memories/:id
    B-->>F: 更新成功
    F-->>U: 显示成功提示

    U->>F: 点击删除按钮
    F-->>U: 显示确认对话框
    U->>F: 确认删除
    F->>B: DELETE /api/memories/:id
    B-->>F: 删除成功
    F-->>U: 返回列表页
```

---

## 7. 响应式设计

### 7.1 断点定义

```css
/* 断点 */
--breakpoint-sm: 640px;   /* 手机横屏 */
--breakpoint-md: 768px;   /* 平板 */
--breakpoint-lg: 1024px;  /* 小笔记本 */
--breakpoint-xl: 1280px;  /* 大屏幕 */
```

### 7.2 响应式适配

| 组件 | <768px | 768-1024px | >1024px |
|------|--------|-----------|---------|
| 导航栏 | 底部 Tab | 侧边栏 | 顶部导航 |
| 时间线 | 紧凑卡片 | 标准卡片 | 完整卡片 |
| 搜索结果 | 单列 | 单列 | 双列 |
| 统计图表 | 堆叠 | 2x2 网格 | 4x2 网格 |

---

## 8. 快捷键

| 快捷键 | 功能 |
|--------|------|
| `Ctrl/Cmd + K` | 聚焦搜索框 |
| `Ctrl/Cmd + /` | 显示快捷键帮助 |
| `Escape` | 关闭模态框/清除搜索 |
| `N` | 新建记忆 (如支持) |
| `J` / `K` | 上一条/下一条记忆 |
| `Enter` | 打开选中记忆详情 |
| `Ctrl/Cmd + D` | 删除当前记忆 |
| `Ctrl/Cmd + E` | 编辑当前记忆 |

---

## 9. 实现建议

### 9.1 开发阶段

1. **Phase 1: 基础功能** (1-2周)
   - 首页时间线
   - 记忆列表展示
   - 详情页

2. **Phase 2: 搜索功能** (1周)
   - 语义搜索
   - 高级筛选
   - 搜索结果

3. **Phase 3: 管理功能** (1周)
   - 编辑标签
   - 删除记忆
   - 归档功能

4. **Phase 4: 统计面板** (1周)
   - 数据可视化
   - 导出功能

5. **Phase 5: 优化打磨** (持续)
   - 性能优化
   - 用户体验
   - 响应式适配

### 9.2 文件结构建议

```
web-ui/
├── index.html
├── package.json
├── vite.config.ts
├── tailwind.config.js
├── src/
│   ├── main.ts                    # 入口
│   ├── App.vue                    # 根组件
│   ├── api/                       # API 客户端
│   │   ├── client.ts
│   │   ├── memories.ts
│   │   ├── search.ts
│   │   ├── hooks.ts               # Hook API
│   │   └── stats.ts
│   ├── components/                # 通用组件
│   │   ├── Timeline.vue
│   │   ├── MemoryCard.vue
│   │   ├── SearchBox.vue
│   │   ├── TagSelector.vue
│   │   ├── StatsChart.vue
│   │   ├── HookStatusCard.vue     # Hook 状态卡片
│   │   └── EventStream.vue        # 实时事件流
│   ├── views/                     # 页面组件
│   │   ├── Home.vue
│   │   ├── Search.vue
│   │   ├── Detail.vue
│   │   ├── Stats.vue
│   │   ├── Hooks.vue              # Hook 监控页
│   │   └── Settings.vue
│   ├── stores/                    # 状态管理
│   │   ├── memories.ts
│   │   ├── search.ts
│   │   ├── stats.ts
│   │   └── hooks.ts               # Hook 状态
│   ├── router/                    # 路由
│   │   └── index.ts
│   ├── types/                     # 类型定义
│   │   ├── index.ts
│   │   ├── hooks.ts               # Hook 类型
│   │   └── memory.ts
│   └── assets/                    # 静态资源
│       └── styles/
│           └── main.css
└── backend/                       # FastAPI 后端
    ├── main.py
    ├── api/
    │   ├── memories.py
    │   ├── search.py
    │   ├── stats.py
    │   └── hooks.py               # Hook API 端点
    └── models/
        └── schemas.py
```

### 9.3 性能优化

1. **虚拟滚动**: 时间线使用虚拟列表
2. **防抖节流**: 搜索输入防抖 300ms
3. **懒加载**: 图片、详情按需加载
4. **缓存策略**: 使用 localStorage 缓存元数据
5. **代码分割**: 路由级别的代码分割

---

## 10. Hook 自动化设计

### 10.1 Hook 机制概述

系统通过 Claude Code 的 Hook 机制实现自动化记忆功能，无需手动触发。

**内置 Hook** (与 `ARCHITECTURE_HOOK.md` 对齐):

| Hook ID | 名称 | 触发时机 | 功能 |
|---------|------|----------|------|
| `on_conversation_start` | 对话开始 Hook | 对话开始时 | 初始化缓冲区 |
| `on_before_prompt` | 提示词前 Hook | 用户提问前 | 检索记忆 → 注入提示词 |
| `on_after_response` | 响应后 Hook | AI 回答后 | 缓存消息 → 满足条件时保存 |
| `on_conversation_end` | 对话结束 Hook | 对话结束时 | 保存所有缓冲消息 |

### 10.2 Hook 防护机制 (HookGuard)

**循环避免机制**:
- 防止 Hook 无限递归调用
- 使用 `contextvars` 追踪 Hook 调用栈
- 递归深度限制 (默认: 3)
- 按对话 ID 追踪活跃 Hook

**配置项**:
```typescript
interface HookGuardConfig {
  maxRecursionDepth: number     // 最大递归深度 (默认: 3)
  enabledHooks: string[]        // 启用的 Hook 列表
  disabledHooks: string[]       // 禁用的 Hook 列表
}
```

### 10.3 Hook 触发配置 (HookTriggerConfig)

**自动保存配置**:
```typescript
interface AutoSaveConfig {
  enabled: boolean              // 是否启用 (默认: true)
  minMessages: number           // 最少消息数才保存 (默认: 2)
  debounceSeconds: number       // 去抖延迟 (默认: 1.0)
}
```

**自动检索配置**:
```typescript
interface AutoRetrieveConfig {
  enabled: boolean              // 是否启用 (默认: true)
  minSimilarity: number         // 最低相似度 (默认: 0.5)
  maxContextLength: number      // 最大上下文长度 (默认: 2000)
}
```

**对话生命周期配置**:
```typescript
interface ConversationLifecycleConfig {
  autoCreateConversation: boolean   // 自动创建对话 (默认: true)
  conversationTimeoutSeconds: number // 对话超时 (默认: 1800)
}
```

### 10.4 Hook 状态监控

**全局状态指标**:
- Hook 启用数量 / 总数 (4个内置 Hook)
- Hook 服务器状态 (健康检查)
- 总触发次数
- 被守卫阻止的调用次数

**单 Hook 状态**:
- 启用状态 (启用/暂停)
- 最后触发时间
- 平均执行耗时
- 触发频率统计

### 10.5 Hook 上下文注入 (ContextInjector)

**注入位置**:
```typescript
enum InjectPosition {
  BEFORE = "before",      // 在原提示词前注入
  AFTER = "after",        // 在原提示词后注入
  REPLACE = "replace"     // 替换原提示词
}
```

**注入模板**:
```typescript
interface InjectTemplate {
  prefix: string           // 前缀 (默认: "--- 相关记忆 ---\n")
  suffix: string           // 后缀 (默认: "\n--- 基于以上记忆，请回答 ---\n")
  formatItem: string       // 单条记忆格式 (默认: "- {content}\n")
}
```

**注入效果示例**:
```
原始提示词: "我们之前聊过什么？"

↓ [on_before_prompt Hook 检索记忆]

检索结果: "你提到过喜欢 Python 编程..."

↓ [ContextInjector 注入]

增强后提示词:
--- 相关记忆 ---
- 你提到过喜欢 Python 编程...
--- 基于以上记忆，请回答 ---
我们之前聊过什么？
```

### 10.6 Hook 事件类型

**事件级别**:
- `info` - 正常执行信息
- `warn` - 警告 (如: Hook 被守卫阻止)
- `error` - 错误 (如: Hook 执行失败)

**事件结构** (与 `HookContext` 对齐):
```typescript
interface HookEvent {
  id: string                    // 事件ID
  hookName: string              // Hook 名称
  conversationId: string        // 对话 ID
  contextId: string             // 上下文 ID (UUID)
  timestamp: string             // 时间戳
  level: 'info' | 'warn' | 'error'
  message: string               // 事件消息
  details?: {                   // 详细信息
    input?: string              // 输入内容
    output?: string             // 输出内容
    parentContextId?: string    // 父上下文 ID
    recursionDepth?: number     // 递归深度
    duration?: number           // 执行耗时
    error?: string
    // on_before_prompt 专用
    retrievedCount?: number     // 检索到的记忆数量
    contextLength?: number      // 注入的上下文长度
    // on_after_response 专用
    bufferedMessages?: number   // 缓冲的消息数
    saved?: boolean             // 是否已保存
  }
}
```

### 10.7 Hook 与 UI 集成

**首页集成**:
- 顶部显示 Hook 服务器状态指示器
- 新增记忆显示 "通过 Hook 自动保存" 标记
- 显示注入的上下文摘要

**详情页集成**:
- 显示是通过哪个 Hook 保存的
- 显示 Hook 执行详情 (contextId, recursionDepth, duration)
- 显示注入的上下文内容

**Hook 监控页**:
- 完整的 Hook 配置管理界面
- 实时事件流展示 (SSE)
- Hook 统计数据和图表
- HookGuard 状态可视化 (调用栈深度、活跃对话)

---

## 11. 扩展功能 (可选)
```typescript
interface HookEvent {
  id: string                    // 事件ID
  hookId: string                // Hook ID: on_user_prompt/on_agent_response
  timestamp: string             // 时间戳
  level: 'info' | 'warn' | 'error'
  message: string               // 事件消息
  details?: {                   // 详细信息
    conversationId?: string     // 对话 ID
    hookChainId?: string        // Hook 链 ID
    results?: Array<{           // 检索结果 (on_user_prompt)
      content: string
      score: number
    }>
    messageCount?: number       // 消息数 (on_agent_response)
    error?: string
    duration?: number
  }
}
```

### 10.6 Hook 与 UI 集成

**首页集成**:
- 顶部显示 Hook 全局状态指示器
- 新增记忆显示 "通过 Hook 自动保存" 标记

**详情页集成**:
- 显示是通过哪个 Hook 保存的
- 显示 Hook 执行详情 (耗时、提取的标签等)

**Hook 监控页**:
- 完整的 Hook 配置管理界面
- 实时事件流展示 (SSE)
- Hook 统计数据

---

## 11. 扩展功能 (可选)

| 功能 | 描述 | 优先级 |
|------|------|--------|
| 暗色主题 | 支持暗色/亮色切换 | 中 |
| 多语言 | i18n 国际化 | 低 |
| 导出功能 | 导出为 Markdown/JSON | 中 |
| 标签管理 | 标签重命名、合并、删除 | 低 |
| 记忆合并 | 手动合并相似记忆 | 低 |
| 全文搜索 | 结合语义和关键词搜索 | 高 |
| 语音搜索 | 语音输入搜索 | 低 |
| PWA 支持 | 离线访问、桌面应用 | 中 |
| 自定义 Hook | 用户自定义 Hook 脚本 | 高 |
| Hook 市场 | 分享/下载社区 Hook | 低 |

---

## 附录: 设计资源

- **图标**: Lucide Icons / Heroicons
- **配色**: Tailwind CSS 色板
- **组件参考**: Element Plus / Shadcn UI
- **图表**: ECharts / Chart.js
- **动画**: Framer Motion / GSAP

---

*文档版本: 2.2*
*创建日期: 2024-01-15*
*更新日期: 2024-01-15*
*设计师: Agent C - Web UI 设计师*

---

## 版本历史

| 版本 | 日期 | 变更说明 |
|------|------|----------|
| 2.2 | 2024-01-15 | 与 Hook 自动触发架构对齐 (4个Hook点) |
| 2.1 | 2024-01-15 | 与后端架构对齐 (Hook API) |
| 2.0 | 2024-01-15 | 新增 Hook 监控设计 |
| 1.0 | 2024-01-15 | 初始版本 |

---

## 版本历史

| 版本 | 日期 | 变更说明 |
|------|------|----------|
| 2.0 | 2024-01-15 | 新增 Hook 自动化监控相关设计 |
| 1.0 | 2024-01-15 | 初始版本 |
