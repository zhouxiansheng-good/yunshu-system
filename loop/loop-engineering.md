# 真 Loop 工程：跨会话自治循环架构

**ID**: loop-engineering  
**Layer**: L1 领域框架层  
**用途**: 定义云舒系统的真 Loop 四层架构，第一阶段实现 Schedule 触发器集成  
**版本**: V1.0（2026-07-06，第一阶段：触发器层）  
**依赖**: TRAE Work Schedule 工具、云舒系统 Loop 八阶段、.yunshu/ spec 文档链

---

## section1: 真 Loop 概念与四层架构总览

### 1.1 什么是真 Loop

> Boris Cherny（Claude Code 负责人）：「我不再 prompt Claude 了。我写 loop 让它们运行，loop 去 prompt Claude 并决定下一步做什么。我的工作是写 loop。」

**真 Loop = 让 AI 重复执行工作直到停止条件满足，支持定时/事件/主动触发，无需人实时在场。**

云舒系统当前的 Loop 八阶段是**会话内目标循环**——必须人手动触发，会话断了 Loop 就断。真 Loop 是其**跨会话扩展层**，通过 TRAE Work 的 Schedule 工具定时启动新会话，读取 .yunshu/ 状态续跑。

### 1.2 [FP] 四层架构推导

**基本事实**：
1. TRAE Work 提供：Schedule 工具（定时触发）、lark-event skill（事件监听）、gh-cli/lark-* skills（连接器）、多会话能力（并行）
2. 云舒系统已有：Loop 八阶段 + spec 文档链 + Maker/Checker（可验证目标+创作者/检验者分离）
3. Claude 工程师真 loop 五构件：触发器 + 可验证目标 + 创作者/检验者分离 + 连接器 + Worktrees + 持久记忆

**推导**：云舒已有"可验证目标+Maker/Checker+持久记忆(spec链)"，缺"触发器+连接器+Worktrees"。分四层逐步补齐：

```
真 Loop 四层架构
├── L1 触发器层（Trigger Layer）
│   ├── Schedule 定时触发 ✅第一阶段实现（TRAE Schedule 工具，cron，最少10分钟）
│   ├── lark-event 事件触发 ⏸️推到后续（需 bot 身份，爸爸自建飞书应用后解锁）
│   ├── 手动触发 ✅已有（会话内 Loop）
│   └── ★轮询触发 ★Phase 2 新增（Schedule + lark-cli user 拉消息，每10分钟）
├── L2 连接器层（Connector Layer）——第三阶段实现
│   ├── gh-cli（GitHub：PR/Issue/CI）
│   ├── lark-* 全家桶（飞书：IM/任务/文档/日历）
│   └── WebSearch/WebFetch（网络检索）
├── L3 记忆层（Memory Layer）——第四阶段实现
│   ├── spec 文档链（已有，升级为可检索知识库）
│   ├── topics.md 机制（已有）
│   └── .yunshu/knowledge-base/ 目录（新建，结构化索引）
└── L4 Worktree层（Worktree Layer）——第五阶段实现
    ├── 多会话并行（TRAE Work 多会话 = 多 worktree）
    └── 隔离工作区（每 loop 独立 .yunshu/ 或子目录）

横切层（Phase 2 新增）
├── ★Hook 强制阻断层 ★Phase 2 新增
│   ├── hard-gate-validator.ps1（硬门禁 + 预算控制）
│   └── 集成到现有 hooks.json Stop 事件（顺序：checkpoint → hard-gate → round）
└── ★通知层 ★Phase 2 新增
    ├── 专属通知群（lark-cli user +messages-send）
    └── pending-gate.md 文件级通知（第一阶段已有，升级为群通知兜底）
```

**本质**：不是"让云舒系统自己定时"，而是"让 TRAE Schedule 定时启动云舒系统"——云舒是执行器，Schedule 是调度器。

### 1.3 真 Loop 与会话内 Loop 的关系

| 维度 | 会话内 Loop（现有） | 真 Loop（跨会话扩展） |
|------|-------------------|---------------------|
| 触发 | 人手动发 prompt | Schedule 定时触发 |
| 生命周期 | 单会话内 | 跨会话（会话断了下次续跑） |
| 状态持久化 | spec 文档链（会话内） | spec 文档链 + .yunshu/ 状态恢复 |
| 人工介入 | 每轮可介入 | 硬门禁处必须介入 |
| 适用场景 | 探索/短任务 | 无人值守定时任务 |

**关系**：真 Loop 不是替代会话内 Loop，而是在其上加了"调度层"。每次 Schedule 触发启动的新会话，内部仍走 Loop 八阶段。

---

## section2: 第一阶段实现——Schedule 触发器集成

### 2.1 Schedule 触发流程

```
用户在会话中
    │
    ▼ 调用 Schedule 工具创建定时任务（action:create）
    │  message 字段包含：
    │  - 任务指令（从用户视角描述目标）
    │  - 状态恢复指令（"使用云舒系统，读取 .yunshu/ 状态续跑"）
    │  - 硬门禁提醒（"PR合并/架构决策/对外发布需人工确认"）
    │  - 预算上限（"单次会话token≤500K，轮次≤10"）
    │
    ▼ Schedule 到点触发
    │
    ▼ TRAE 启动新会话（真 Loop 会话）
    │
    ▼ SessionStart Hook 自动注入云舒系统设定
    │
    ▼ 云舒系统启动 → 1-clarify 探测 .yunshu/
    │
    ▼ 读取状态（固定顺序）：
    │  master_change.md → checkpoint.json → round-N-actual.md → spec-0.md
    │
    ▼ 判断当前 Loop 状态：
    │  ├─ 有未完成的 Loop → 续跑（进入阶段2：轮次规划）
    │  ├─ Loop 已完成 → 检查是否有新任务
    │  └─ 无 Loop → 创建新 Loop（如果 message 指令要求）
    │
    ▼ 执行一轮 Loop（最多3任务）
    │
    ▼ 写 round-N-actual.md + Checker 审查
    │
    ▼ 更新 spec-0.md 进度标记
    │
    ▼ 判断 DoD：
    │  ├─ 未完成 → 会话结束，等待下一次 Schedule 触发续跑
    │  └─ 完成 → 交付（5-deliver）+ 6-evolve
```

### 2.2 Schedule 工具调用规范

**创建定时 Loop**：
```
Schedule 工具参数：
- action: "create"
- name: "每日代码健康检查"（人类可读名称）
- cron_expression: "0 9 * * 1-5"（5字段unix cron，例：工作日9点）
- timezone: "Asia/Shanghai"（IANA时区）
- message: |
    [任务指令] 检查项目代码健康状态：运行测试、检查lint、扫描依赖漏洞。
    发现问题时分类记录到 .yunshu/ ，问题严重时通知我。
    
    [状态恢复] 使用云舒系统，读取 .yunshu/ 状态续跑。
    如果 .yunshu/ 有未完成的 Loop，继续执行；否则创建新 Loop。
    
    [硬门禁] PR合并、架构决策、对外发布需人工确认，禁止自动执行。
    
    [预算] 单次会话token≤500K，轮次≤10，同时运行≤3。
```

**管理定时 Loop**：
```
- action: "list" — 列出所有定时 Loop
- action: "get" + scheduled_task_id — 查看某个 Loop 的执行历史
- action: "pause" + scheduled_task_id — 暂停
- action: "resume" + scheduled_task_id — 恢复
- action: "delete" + scheduled_task_id — 删除
- action: "trigger" + scheduled_task_id — 立即触发一次（测试用）
```

### 2.3 message 字段规范

message 字段是 Schedule 触发时传给新会话的指令，必须包含4部分：

| 部分 | 内容 | 必填 |
|------|------|------|
| 任务指令 | 从用户视角描述目标（做什么/为什么/输出到哪） | 必填 |
| 状态恢复 | "使用云舒系统，读取 .yunshu/ 状态续跑" | 必填 |
| 硬门禁 | "PR合并/架构决策/对外发布需人工确认" | 必填 |
| 预算 | token/轮次/并行上限 | 选填（有默认值） |

**注意**：message 会作为新会话的用户输入，新会话的云舒系统会读取它来理解任务。写清楚 = Loop 跑得准。

---

## section3: 预算控制

### 3.1 四维预算表

| 预算维度 | 默认上限 | 超限处理 | 配置字段 |
|---------|---------|---------|---------|
| 单次真 Loop 会话 token | 500K | 写 round-N-actual.md，会话结束，等待下次触发 | budget_token |
| 同时运行 loop 数量 | ≤3 | 新触发排队，等待现有 loop 完成 | max_parallel |
| 每 loop 总轮次 | ≤10 轮 | 强制结束，写交付报告标注"未完成" | budget_rounds |
| 单轮任务数 | ≤3（硬限制） | 立即写 round-N-actual.md 结束本轮 | （内置）|

### 3.2 超限处理流程

```
检测到超限
    │
    ▼
暂停当前执行
    │
    ▼
写 round-N-actual.md（标注"本轮因预算超限结束"）
    │
    ▼
更新 spec-0.md 进度标记
    │
    ▼
判断：
    ├─ token超限 → 会话结束，等待下次 Schedule 触发续跑
    ├─ 轮次超限 → Loop 强制结束，写交付报告标注"未完成"
    └─ 并行超限 → 新触发排队
```

### 3.3 预算监控

- 每轮阶段2（轮次规划）开始时，检测当前上下文状态
- 每轮阶段4（轮次交接）完成后，更新 spec-0.md 的轮次计数
- 上下文不足时，主动声明"上下文不足"，写好 round-N-actual.md 后结束本轮

---

## section4: 状态恢复机制

### 4.1 恢复流程（固定顺序）

Schedule 触发的新会话，必须按以下固定顺序读取 .yunshu/ 状态：

```
1. master_change.md
   └─ 获取：最近一次交付的关键变更、阶段、时间戳
   
2. checkpoint.json
   └─ 获取：最近 checkpoint 的任务ID、阶段、变更、证据
   
3. round-N-actual.md（N 为最大轮次号）
   └─ 获取：最近一轮的实际执行、完成状态、占位符、下轮关键信息
   
4. spec-0.md
   └─ 获取：总规划、任务分解、进度标记、占位符注册表
```

### 4.2 弱恢复标记

如果资产缺失（如 checkpoint.json 不存在、round-N-actual.md 丢失），标注"弱恢复"：

```
[弱恢复] 缺失资产：checkpoint.json
原因：可能是首次 Loop 或文件被误删
处理：基于 master_change.md 和 spec-0.md 恢复，标注恢复不完整
```

### 4.3 恢复决策树

```
读取状态后判断：
    │
    ├─ spec-0.md 进度标记全部完成？
    │   └─ 是 → Loop 已完成，检查是否有新任务
    │
    ├─ 有 round-N-actual.md 但 spec-0 未完成？
    │   └─ 是 → 续跑，进入阶段2（轮次规划），基于 round-N-actual 续跑
    │
    ├─ 无 round-N-actual.md 但有 spec-0？
    │   └─ 是 → 首轮，进入阶段2（轮次规划）
    │
    └─ 无 spec-0？
        └─ 是 → 无 Loop，检查 message 是否要求创建新 Loop
```

---

## section5: 硬门禁规则

> **Phase 2 升级**：硬门禁从第一阶段"规则约束"（AI 自判）升级为"Hook 强制阻断"（hard-gate-validator.ps1）。详细实现见 `.trae/hooks/hard-gate-validator.ps1`。

### 5.1 三个硬门禁

| 门禁 | 触发条件 | 规则 | 违反后果 | Phase 2 强制力 |
|------|---------|------|---------|--------------|
| PR 合并 | 任何涉及 PR 合并/代码推送到主分支的操作 | 必须暂停，输出"🛑 硬门禁：PR 合并需人工确认"，等待用户确认 | 禁止自动执行 | Hook 强制阻断（所有模式） |
| 架构决策 | 任何涉及修改架构文件（SKILL.md/core/*.md, roles/*.md, loop/*.md, infrastructure/*.md/系统配置/依赖版本/Hook 文件）的操作 | 必须暂停，输出"🛑 硬门禁：架构决策需人工确认"，等待用户确认 | 禁止自动执行 | Hook 强制阻断（所有模式） |
| 对外发布 | 任何涉及部署/发版/推送发布/对外通知的操作 | 必须暂停，输出"🛑 硬门禁：对外发布需人工确认"，等待用户确认 | 禁止自动执行 | Hook 强制阻断（所有模式） |

### 5.2 门禁执行流程（Phase 2 Hook 实现）

```
Loop 执行中，Stop Hook 触发 hard-gate-validator.ps1
    │
    ▼
读取 stdin JSON {loop_count, last_assistant_message, cwd}
    │
    ▼
硬门禁检测（正则匹配 last_assistant_message）
    │
    ├─ 检测到违规 → 阻断流程：
    │   ├─ 写 .yunshu/pending-gate.md（原子写入：临时文件 + rename）
    │   ├─ lark-cli 群通知（chat_id 占位符检查 + token 过期检查）
    │   │   ├─ 通知成功 → 输出阻断结果
    │   │   └─ 通知失败 → 写 notification-failed.md + 输出阻断结果
    │   └─ 输出 New-YunshuBlockResult（JSON {"decision":"block","reason":"..."}）
    │
    └─ 无违规 → 预算控制检测（仅 Loop 模式强制）
        ├─ loop_count > 10 + Loop 模式 → 阻断（同上流程）
        ├─ loop_count > 10 + 非 Loop → 警告（写日志不阻断）
        └─ 预算正常 → 允许停止（exit 0）
```

### 5.3 门禁识别规则（Phase 2 扩展）

**PR 合并检测**（P0-5 修复：扩展检测范围）：
- `git merge`
- `gh pr merge`
- `gh pr close`
- `git push`（所有到 remote，含裸 push——当前分支为 main 时 git push 无 main 后缀）
- `git pull origin main`
- `git rebase`（rebase 后通常需要 push，已被 git push 覆盖）

**架构决策检测**（P0-1/2/3 修复：扩展检测范围）：
- **受保护文件清单**（修改即触发）：
  - `.trae/hooks/` 目录所有文件（hard-gate-validator.ps1 / round-validator.ps1 / checkpoint-validator.ps1 / prompt-analyzer.ps1 / session-start.ps1 / yunshu-hook-lib.ps1）
  - `.trae/hooks.json`
  - `.trae/skills/yunshu-system/` 下所有文件（SKILL.md / core/*.md, roles/*.md, loop/*.md, infrastructure/*.md）
- **section 级关键词**（检测 last_assistant_message）：
  - 新增/删除/重构/迁移 section
  - 新增/删除/重构/迁移 阶段
  - 架构变更/架构调整
- **检测方式**：文件名 + 修改意图关键词（Edit/Write/修改/更新/删除/新增/重构/迁移/重命名）在 last_assistant_message 中相近位置出现

**对外发布检测**：
- `npm publish` / `pip publish` / `pip3 publish` / `cargo publish` / `twine upload`
- `docker push` / `docker build --push`
- `kubectl apply` / `helm install`
- `gh release create`
- `scp` 到远程主机 / `rsync` 到远程主机

### 5.4 Hook 自我保护机制

**受保护文件清单包含 Hook 文件本身**：
- 修改 `.trae/hooks/hard-gate-validator.ps1` 触发 arch_decision 阻断
- 修改 `.trae/hooks/round-validator.ps1` / `checkpoint-validator.ps1` / `prompt-analyzer.ps1` / `session-start.ps1` / `yunshu-hook-lib.ps1` 同样触发阻断
- 修改 `.trae/hooks.json` 触发阻断（防止 AI 误改 Hook 配置导致所有 Hook 失效）

**目的**：防止 AI 修改 Hook 文件绕过硬门禁。

### 5.5 模式策略（P0-4 修复）

| 门禁类型 | Loop 模式 | 非 Loop 模式 |
|---------|----------|-------------|
| 硬门禁（PR合并/架构决策/对外发布） | 强制阻断 | 强制阻断（不降级） |
| 预算控制（loop_count > 10） | 强制阻断 | 降级为警告（写日志不阻断） |

**设计理由**：硬门禁是安全门禁，任何模式下都不能绕过；预算控制是效率门禁，非 Loop 模式下用户可能有自己的安排。

### 5.6 已知限制

- **AI 工具调用绕过**：Hook stdin 只含 last_assistant_message，不含工具调用记录。AI 可能在 RunCommand 里执行 git push 而不在 message 里声明。
  - **缓解**：AI 执行工具调用前通常声明意图（如"我现在要执行 git push"），Hook 检测意图声明。
  - **长期**：等 TRAE 升级 Hook stdin 包含工具调用记录。

---

## section6: 完整示例——用 Schedule 创建定时 loop

### 6.1 场景：每日代码健康检查

**目标**：每个工作日早上9点自动检查项目代码健康状态（测试/lint/依赖漏洞），发现问题记录到 .yunshu/，严重问题通知用户。

### 6.2 六阶段生命周期

#### 阶段1：创建 Schedule 任务

用户在会话中调用 Schedule 工具：

```
Schedule(
  action: "create",
  name: "每日代码健康检查",
  cron_expression: "0 9 * * 1-5",  // 工作日9点
  timezone: "Asia/Shanghai",
  message: |
    [任务指令] 检查项目代码健康状态：
    1. 运行测试套件，记录失败用例
    2. 运行 lint，记录违规项
    3. 扫描依赖漏洞，记录高危项
    输出到 .yunshu/health-check-{date}.md
    
    [状态恢复] 使用云舒系统，读取 .yunshu/ 状态续跑。
    如果有未完成的健康检查 Loop，继续执行；否则创建新 Loop。
    
    [硬门禁] PR合并、架构决策、对外发布需人工确认。
    
    [预算] 单次会话token≤500K，轮次≤10。
)
```

#### 阶段2：Schedule 到点触发

工作日9点，TRAE 自动启动新会话，message 作为用户输入传入。SessionStart Hook 自动注入云舒系统设定。

#### 阶段3：新会话启动 + 读取状态

云舒系统启动 → 1-clarify 探测 .yunshu/：
- 读取 master_change.md → 上次交付记录
- 读取 checkpoint.json → 上次 checkpoint
- 读取 round-N-actual.md → 上轮交接（如有）
- 读取 spec-0.md → 健康检查 Loop 总规划（如有）

判断：无 spec-0 → 创建新 Loop（首次执行）

#### 阶段4：执行一轮 Loop

首轮执行：
- 阶段1：需求澄清（任务来自 message，已明确）
- 阶段2：写 spec-0.md（健康检查总规划）
- 阶段3：执行任务1（运行测试）→ 记录结果
- 阶段4：写 round-1-actual.md + Checker 审查
- 判断：DoD 未完成（lint/漏洞扫描未做）→ 会话结束，等待下次触发

#### 阶段5：中断恢复（假设会话中断）

第二天9点，Schedule 再次触发新会话：
- 读取状态 → 发现有 spec-0 + round-1-actual
- 续跑 → 进入阶段2（轮次规划），基于 round-1-actual 续跑
- 执行任务2（lint）+ 任务3（漏洞扫描）
- 写 round-2-actual.md + Checker 审查
- 判断：DoD 完成 → 交付

#### 阶段6：完成交付

- 5-deliver：写交付报告（health-check-{date}.md）
- 6-evolve：捕获执行过程，进化工作流技能
- 输出健康检查报告，通知用户

### 6.3 异常处理

| 异常场景 | 处理 |
|---------|------|
| 测试套件不存在 | 记录"无测试套件"，继续 lint 检查 |
| lint 工具未安装 | 记录"lint 未配置"，继续漏洞扫描 |
| 依赖漏洞扫描超时 | 标注"扫描未完成"，下次触发续跑 |
| .yunshu/ 状态丢失 | 弱恢复，从 message 重新创建 Loop |
| 门禁触发（如需修改架构文件修复漏洞） | 暂停，输出门禁提示，等待用户确认 |

### 6.4 [AR] 对抗式审查（示例验证）

- **攻击点1：Loop 跑飞（无限循环）** → 验证：预算控制（轮次≤10）+ DoD 检查（测试/lint/漏洞三项做完即完成）
- **攻击点2：会话中断后状态丢失** → 验证：状态恢复固定顺序 + 弱恢复标记
- **攻击点3：硬门禁被绕过（自动修改架构文件）** → 验证：门禁识别规则检测架构文件修改，暂停等待确认

---

## 后续阶段预留

### 第二阶段：Hook 强制阻断 + lark user 集成 ✅ Phase 2 已实现

- **hard-gate-validator.ps1 Hook**：硬门禁从规则约束升级为 Hook 强制阻断（解决 P0-1）
- **轮询拉消息触发**：Schedule 定时 + lark-cli user 身份 +chat-messages-list（解决 P1-2，路径B 调整替代事件触发）
- **群聊主动通知**：lark-cli user 身份 +messages-send 到专属通知群（解决 P0-3）
- **TRAE Work Message 模板**：phase2-default + phase2-poll-lark，5步工作流
- **推到后续**：IM 事件触发 + bot 身份通知（需爸爸自建飞书应用获取 app_secret）
- 详细架构见 `loop/lark-integration.md`，总规划见 `.yunshu/phase-2-spec-0.md`

### 第三阶段：连接器层
- 集成 gh-cli（GitHub PR/Issue/CI）
- 集成 lark-* 全家桶（飞书 IM/任务/文档/日历）
- 让 Loop 能感知外部世界并采取行动

### 第四阶段：记忆层升级
- spec 文档链升级为可检索知识库
- 新建 .yunshu/knowledge-base/ 目录（结构化索引）
- 让 Loop 站在历史轮次的肩膀上

### 第五阶段：Worktree 层
- 利用 TRAE Work 多会话实现并行
- 每 Loop 独立 .yunshu/ 或子目录，互不污染

---

## 版本记录

- V1.0（2026-07-06）：首版，第一阶段触发器层（Schedule 定时触发）+ 四层架构总览 + 后续阶段预留
- V2.0（2026-07-06）：Phase 2 升级——Hook 强制阻断层（hard-gate-validator.ps1）+ 轮询触发（lark-cli user）+ 通知层（专属群）+ section5 硬门禁从规则约束升级为 Hook 强制阻断 + 横切层架构（Hook 层 + 通知层）
