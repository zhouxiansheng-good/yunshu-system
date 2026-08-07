# Lark 集成：User 身份轮询 + 群聊通知（Phase 2）

**ID**: lark-integration  
**Layer**: L1 领域框架层  
**用途**: 定义云舒系统 Phase 2 的 lark-cli user 身份集成——轮询拉消息触发 + 群聊主动通知  
**版本**: V1.0（2026-07-06，Phase 2：Hook 强制阻断 + lark user 集成）  
**依赖**: lark-cli user 身份、TRAE Work Schedule 工具、hard-gate-validator.ps1、专属通知群

---

## section1: User 身份约束（strict-mode = "user"）

### 1.1 环境根本约束

TRAE Work 环境只注入 `LARKSUITE_CLI_USER_ACCESS_TOKEN`，**没有** `LARKSUITE_CLI_APP_SECRET`。这导致：

| 能力 | user 身份 | bot 身份 |
|------|----------|---------|
| 拉取群消息（+chat-messages-list） | ✅ 可用 | ✅ 可用（但需 app_secret） |
| 发送群消息（+messages-send） | ✅ 可用（以爸爸名义） | ✅ 可用（以机器人名义，但需 app_secret） |
| 建群（+chat-create） | ✅ 可用 | ✅ 可用（但需 app_secret） |
| **im.message.receive_v1 事件订阅** | ❌ 不支持 | ✅ 可用（但需 app_secret） |
| **lark-event 全部事件** | ❌ 大部分不支持 | ✅ 可用（但需 app_secret） |

**结论**：当前环境下 bot 身份**完全不可用**，Phase 2 只能用 user 身份能做的事。

### 1.2 路径B 调整说明

**原计划**：lark-event 事件触发 + lark-im 机器人通知（需 bot 身份）  
**调整后**：Schedule 定时轮询拉消息（user 身份）+ user 身份群聊通知

**调整原因**：im.message.receive_v1 事件订阅只能 bot 身份，故改用轮询。

**推到后续**：IM 事件触发 + 以"云舒机器人"名义通知 → 爸爸自建飞书应用获取 app_secret 后补 bot 身份能力（Phase 2.5 或第三阶段）。

### 1.3 User 身份的操作特征

- **操作者**：所有 lark-cli 命令以爸爸（周先生）名义执行，非机器人名义
- **可见性**：只能操作爸爸有权限的资源（爸爸加入的群、爸爸能访问的消息）
- **凭证**：`LARKSUITE_CLI_USER_ACCESS_TOKEN` 环境变量注入，无需手动 auth login
- **过期风险**：user_access_token 有过期时间，需启动时检查（详见 section5）

---

## section2: 轮询拉消息流程

### 2.1 触发链路

```
TRAE Work Schedule 到点（cron: 每10分钟）
    │
    ▼
启动新会话，message 模板 = phase2-poll-lark
    │
    ▼
云舒系统启动 → 1-clarify 探测 .yunshu/ 状态
    │
    ▼
读取 .yunshu/last-poll-timestamp.json 获取上次拉取时间戳
    │
    ├─ 文件存在 → last_poll_timestamp = 文件中的值
    └─ 文件不存在 → 首次轮询，last_poll_timestamp = 当前时间 - 1小时
    │
    ▼
lark-cli im +chat-messages-list <chat_id> --as user
    │
    ▼
jq 过滤：.[] | select(.create_time > last_poll_timestamp)
    │
    ▼
message_id 去重（与已处理列表比对）
    │
    ▼
解析指令（必须 #云舒 开头，带空格分隔参数）
    │
    ├─ 是指令 → 执行 Loop（按 message 模板的 [任务指令] 处理）
    └─ 非指令 → 忽略，不处理
    │
    ▼
更新 .yunshu/last-poll-timestamp.json（原子写入：临时文件 + rename）
```

### 2.2 命令规范

```bash
# 拉取群消息（user 身份）
lark-cli im +chat-messages-list --chat-id <chat_id> --as user

# 首次轮询（拉取最近1小时）
lark-cli im +chat-messages-list --chat-id <chat_id> --as user --start-time $(date -d '1 hour ago' +%s)000
```

### 2.3 时间戳文件格式

`.yunshu/last-poll-timestamp.json`：
```json
{
  "last_poll_timestamp": "1783315200000",
  "last_poll_time": "2026-07-06 20:40:00",
  "last_message_id": "om_xxxxxxx",
  "poll_count": 1
}
```

**原子更新**：先写 `.tmp` 临时文件，再 `Move-Item -Force` rename，防崩溃损坏。

### 2.4 指令前缀约定

- **必须** `#云舒` 开头（带空格分隔参数）
- 示例：`#云舒 检查代码健康` / `#云舒 续跑 Loop` / `#云舒 状态报告`
- 非 `#云舒` 开头的消息**不处理**，避免群被无关消息污染

### 2.5 去重策略

- **主去重**：message_id（每条消息唯一 ID）
- **辅助**：create_time > last_poll_timestamp（时间戳过滤）
- **去重列表**：维护 `.yunshu/processed-messages.json`（最近100条已处理 message_id）
- **首次轮询**：拉取最近1小时消息，避免历史消息洪水

---

## section3: 群聊通知流程

### 3.1 通知触发时机

| 触发事件 | 通知内容 | 优先级 |
|---------|---------|--------|
| 硬门禁阻断 | 🛑 门禁类型 + 触发时间 + 等待确认 | 高 |
| 轮次完成 | ✅ 第N轮完成 + 关键产出 | 中 |
| DoD 满足 | 🎉 Loop 全部完成 + 交付报告 | 高 |
| 预算警告 | ⚠️ 预算超限 + 当前消耗 | 中 |
| 通知失败 | ❌ 通知发送失败 + 降级原因 | 低 |

### 3.2 命令规范

```bash
# 发送群通知（user 身份，以爸爸名义）
lark-cli im +messages-send --chat-id <chat_id> --as user --text "通知内容"
```

### 3.3 消息格式标准

**门禁通知**：
```
🛑 硬门禁触发

时间：2026-07-06 20:40:00
类型：PR_MERGE: 检测到 PR 合并操作
状态：等待人工确认
详情：见 .yunshu/pending-gate.md
```

**轮次完成通知**：
```
✅ 第N轮完成

项目：xxx
完成任务：T1/T2/T3
关键产出：xxx
下轮计划：xxx
```

**DoD 满足通知**：
```
🎉 Loop 全部完成

项目：xxx
总轮次：N
交付报告：.yunshu/master_change.md
```

### 3.4 通知失败降级

- **chat_id 占位符**（R2-T1 建群前）：直接降级为文件级通知（.yunshu/notification-failed.md）
- **token 过期**：降级为文件级通知 + pending-gate.md 兜底
- **网络超时**：命令加 --timeout 15，超时降级为文件级通知
- **群解散/chat_id 错误**：降级为文件级通知 + 提醒爸爸更新配置

---

## section4: 专属群管理

### 4.1 建群流程（R2-T1 执行）

```bash
# 建群（user 身份）
lark-cli im +chat-create --as user --chat-mode group --name "云舒系统通知群" --description "云舒系统 Phase 2 专属通知群"
```

建群后获取 `chat_id`（oc_xxx），填充到：
- `.trae/hooks/hard-gate-validator.ps1` 的 `$chatId` 变量
- `.yunshu/phase-2-spec-0.md` 的 trigger_config.chat_id
- Message 模板的 chat_id 占位符

### 4.2 群成员管理

- **爸爸**：群主（建群者），发指令
- **云舒**：以 user 身份（爸爸名义）发通知，不是群成员实体
- **无需邀请机器人**：bot 身份不可用，云舒借爸爸身份操作

### 4.3 指令前缀约定

- **指令格式**：`#云舒 <指令内容>`
- **示例**：
  - `#云舒 检查代码健康` → 触发代码健康检查 Loop
  - `#云舒 续跑 Loop` → 续跑未完成的 Loop
  - `#云舒 状态报告` → 输出当前 .yunshu/ 状态
  - `#云舒 暂停 Loop` → 暂停当前 Loop（写 round-N-actual.md 结束本轮）
- **非指令消息**：不以 `#云舒` 开头的消息不处理，避免群被污染

### 4.4 message_id 去重

- 维护 `.yunshu/processed-messages.json`（最近100条已处理 message_id）
- 每次轮询拉取后，与去重列表比对，跳过已处理的
- 去重列表满100条时，FIFO 淘汰最旧的

### 4.5 原子时间戳更新

```powershell
# 原子更新 last-poll-timestamp.json
$tempPath = "$timestampPath.tmp"
Set-Content -Path $tempPath -Value $newContent -Encoding UTF8
Move-Item -Path $tempPath -Destination $timestampPath -Force
```

**为什么原子**：防止 Hook 执行中途中断（如 TRAE 会话超时）导致时间戳文件损坏，下次轮询重复处理已处理消息。

---

## section5: Token 过期预防 + 降级方案

### 5.1 Token 过期检测

**检测时机**：每次需要发 lark 通知时（硬门禁触发后）

**检测命令**：
```bash
lark-cli whoami --json
```

**检测逻辑**：
- 输出含 `"tokenStatus": "expired"` → token 过期
- 输出含 `"verified": false` → 未验证
- 命令失败/超时 → 视为不可用

### 5.2 降级方案

| 场景 | 降级动作 |
|------|---------|
| token 过期 | 跳过 lark 通知，写 .yunshu/notification-failed.md |
| lark-cli 不可用 | 同上 |
| 网络超时 | 同上 |
| chat_id 占位符 | 同上（R2-T1 建群前） |

### 5.3 兜底机制

- **pending-gate.md**：硬门禁触发时必写（不依赖 lark 通知）
- **下次会话 1-clarify**：先检查 .yunshu/pending-gate.md，有 pending 则优先提醒爸爸
- **notification-failed.md**：记录通知失败原因，供下次会话诊断

### 5.4 长期方案

- 爸爸自建飞书应用获取 app_secret → bot 身份可用 → token 自动刷新
- 或 TRAE Work 升级 user_access_token 自动刷新机制

---

## section6: 推到后续的能力（需 bot 身份）

### 6.1 推到后续的能力清单

| 能力 | 阻塞原因 | 解锁条件 |
|------|---------|---------|
| im.message.receive_v1 事件订阅 | auth_types: ["bot"] only | 爸爸自建飞书应用，获取 app_secret |
| 以"云舒机器人"名义发通知 | 需 bot tenant_access_token | 同上 |
| lark-event 全部事件 | 大部分需 bot 身份 | 同上 |
| 实时事件触发（替代轮询） | 事件订阅需 bot 身份 | 同上 |

### 6.2 解锁后的升级路径

**Phase 2.5 或第三阶段**（爸爸自建飞书应用后）：

1. **事件触发替代轮询**：
   - 用 `lark-cli event consume im.message.receive_v1 --as bot` 实时监听
   - 替代 Schedule 每10分钟轮询
   - 响应延迟从 ≤10分钟 降到 ≤10秒

2. **机器人名义通知**：
   - 用 `lark-cli im +messages-send --as bot` 以"云舒机器人"名义发通知
   - 爸爸收到的通知显示"云舒机器人"而非"周先生"
   - 更清晰地区分爸爸发的消息 vs 云舒发的通知

3. **事件驱动架构**：
   - IM 消息事件 → 触发 Loop
   - Task 更新事件 → 触发任务处理
   - VC 会议事件 → 触发会议纪要生成
   - Whiteboard 更新事件 → 触发画板处理

### 6.3 当前 Phase 2 的能力边界

**能做**：
- ✅ Schedule 定时轮询拉消息（user 身份，每10分钟）
- ✅ 群聊主动通知（user 身份，以爸爸名义）
- ✅ 建群 + 群管理（user 身份）
- ✅ Hook 强制阻断 + 文件级通知兜底

**不能做**（推到后续）：
- ❌ 实时事件触发（需 bot 身份）
- ❌ 机器人名义通知（需 bot 身份）
- ❌ 事件驱动架构（需 bot 身份）

---

## 版本记录

- V1.0（2026-07-06）：首版，Phase 2 lark user 身份集成——轮询拉消息 + 群聊通知 + token 过期预防 + 推到后续的 bot 能力

---

> 本文档为 Phase 2 lark 集成的架构定义，与 hard-gate-validator.ps1（Hook 实现）+ spec-templates.md（trigger_config + Message 模板）配套使用。
