# 连接器层规范（Phase 3）

**ID**: connectors  
**Layer**: L2 连接器层  
**用途**: 定义云舒系统与外部工具的集成接口——gh-cli / lark-cli / WebSearch  
**版本**: V1.0（2026-07-06，Phase 3：连接器层）  
**依赖**: gh-cli、lark-cli、TRAE WebSearch 工具

---

## section1: 设计原则

### 1.1 连接器层定位

连接器层是真 Loop 四层架构的 **L2 层**，位于触发器层（L1）之上，记忆层（L3）之下。

```
L1 触发器层（已完成）：Schedule 定时 + 手动触发
    ↓ 调用
L2 连接器层（本阶段）：gh-cli / lark-cli / WebSearch
    ↓ 读写
L3 记忆层（Phase 4）：spec 链 + knowledge-base/
    ↓ 隔离
L4 Worktree层（Phase 5）：多会话并行 + 隔离工作区
```

### 1.2 设计目标

1. **统一接口**：所有外部工具调用走统一的 `Invoke-YunshuConnector` 接口
2. **错误隔离**：单个连接器失败不影响其他连接器
3. **凭证安全**：不硬编码凭证，从环境变量或配置文件读取
4. **可扩展**：新增连接器只需实现 `IConnector` 接口
5. **可观测**：所有连接器调用记录到 `.yunshu/connector-log.jsonl`

### 1.3 连接器清单

| 连接器 | 用途 | 凭证来源 | 状态 |
|--------|------|---------|------|
| `gh-cli` | GitHub 操作（PR/Issue/Action/Release） | gh auth login | ✅ 可用 |
| `lark-cli` | 飞书操作（消息/日历/任务/文档） | TRAE Work 注入 | ✅ user 身份 |
| `websearch` | 网络搜索（实时信息） | TRAE 内置 | ✅ 可用 |
| `webfetch` | 网页抓取（文档/规范） | TRAE 内置 | ✅ 可用 |

---

## section2: GitHub 连接器（gh-cli）

### 2.1 前置条件

```powershell
# 检查 gh-cli 是否已安装
gh --version

# 检查是否已登录
gh auth status
```

### 2.2 支持的操作

| 操作 | 命令 | 说明 |
|------|------|------|
| 查看 PR | `gh pr view <number>` | 获取 PR 详情 |
| 列出 PR | `gh pr list --state open` | 列出开放的 PR |
| 创建 PR | `gh pr create --title <t> --body <b>` | 🛑 硬门禁：需人工确认 |
| 合并 PR | `gh pr merge <number>` | 🛑 硬门禁：需人工确认 |
| 查看 Issue | `gh issue view <number>` | 获取 Issue 详情 |
| 列出 Issue | `gh issue list --state open` | 列出开放的 Issue |
| 创建 Issue | `gh issue create --title <t> --body <b>` | 创建 Issue |
| 查看 Release | `gh release list` | 列出 Release |
| 创建 Release | `gh release create <tag>` | 🛑 硬门禁：需人工确认 |
| 触发 Action | `gh workflow run <workflow>` | 🛑 硬门禁：需人工确认 |

### 2.3 调用示例

```powershell
# 列出当前仓库的开放 PR
gh pr list --state open --json number,title,author,updatedAt

# 查看 PR 详情
gh pr view 42 --json title,body,reviews,statusCheckRollup
```

---

## section3: Lark 连接器（lark-cli）

### 3.1 前置条件

```powershell
# 检查 lark-cli 是否可用
lark-cli whoami
```

### 3.2 支持的操作（user 身份）

| 操作 | 命令 | 说明 |
|------|------|------|
| 发送消息 | `lark-cli im +messages-send --chat-id <id> --text <msg>` | 以爸爸名义发送 |
| 拉取群消息 | `lark-cli im +chat-messages-list --chat-id <id>` | 轮询拉取 |
| 查看群成员 | `lark-cli im +chat-members-list --chat-id <id>` | 查询群成员 |
| 创建群 | `lark-cli im +chat-create --name <n>` | 创建新群 |
| 查询日历 | `lark-cli calendar +list` | 列出日历 |
| 查询日程 | `lark-cli calendar +events-list --calendar-id <id>` | 列出日程 |
| 查询任务 | `lark-cli task +list` | 列出任务 |
| 创建任务 | `lark-cli task +create --title <t>` | 创建任务 |

### 3.3 已知限制

- **凭证锁定**：TRAE Work 环境下 lark-cli 凭证外部注入，不能切换 strict mode
- **token 过期**：user_access_token 会过期，需启动时 whoami 检查
- **bot 身份不可用**：跨租户问题（详见永久记忆第11条）

---

## section4: WebSearch 连接器

### 4.1 支持的操作

| 操作 | 工具 | 说明 |
|------|------|------|
| 网络搜索 | `WebSearch` | TRAE 内置工具，搜索实时信息 |
| 网页抓取 | `WebFetch` | TRAE 内置工具，抓取网页内容 |

### 4.2 调用规范

- 搜索时使用最新年份（当前 2026 年）
- 抓取后必须验证内容相关性
- 搜索结果需在响应中包含 Sources 部分

---

## section5: 统一调用接口

### 5.1 Invoke-YunshuConnector 函数

```powershell
function Invoke-YunshuConnector {
    param(
        [Parameter(Mandatory=$true)]
        [ValidateSet("gh-cli", "lark-cli", "websearch", "webfetch")]
        [string]$Connector,

        [Parameter(Mandatory=$true)]
        [string]$Operation,

        [Parameter(Mandatory=$false)]
        [hashtable]$Params = @{},

        [Parameter(Mandatory=$false)]
        [switch]$DryRun
    )

    # 1. 检查连接器可用性
    # 2. 检查硬门禁
    # 3. 执行操作
    # 4. 记录日志
    # 5. 返回结果
}
```

### 5.2 日志格式

```json
{
  "timestamp": "2026-07-06T21:00:00",
  "connector": "gh-cli",
  "operation": "pr-list",
  "params": {"state": "open"},
  "status": "success",
  "duration_ms": 1234,
  "result_summary": "3 open PRs"
}
```

---

## section6: 硬门禁集成

以下连接器操作触发硬门禁（hard-gate-validator.ps1 阻断）：

| 连接器 | 操作 | 门禁类型 |
|--------|------|---------|
| gh-cli | pr merge / pr close | PR_MERGE |
| gh-cli | release create | EXTERNAL_RELEASE |
| gh-cli | workflow run | EXTERNAL_RELEASE |
| gh-cli | git push | PR_MERGE |
| lark-cli | messages-send（群通知） | 无门禁（通知操作） |

---

## section7: 错误处理

### 7.1 错误分级

| 级别 | 说明 | 处理 |
|------|------|------|
| P0 | 凭证失效（gh auth / lark token） | 立即停止，写 pending-gate.md |
| P1 | 网络错误（超时/DNS） | 重试 3 次，仍失败则降级 |
| P2 | 权限不足 | 记录日志，跳过操作 |
| P3 | 参数错误 | 记录日志，返回错误 |

### 7.2 降级策略

- gh-cli 失败 → 记录到 `.yunshu/connector-failed.md`
- lark-cli 失败 → 记录到 `.yunshu/connector-failed.md`
- WebSearch 失败 → 记录到 `.yunshu/connector-failed.md`
- 所有失败不阻断主流程（除非是硬门禁操作）

---

文档结束
