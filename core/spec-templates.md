# spec文档模板

**ID**: spec-templates  
**Layer**: L1 领域框架层  
**用途**: Loop执行协议的3种spec文档模板。复制到 `.yunshu/` 目录，替换占位符。  
**版本**: V2.0（2026-07-02 升级为原子级精细度，对齐原子开发文档11节 + RFC/PEP/KEP/IEEE 830 需求规格骨架）  
**设计原则**: 规格层（是什么）+ 计划层（做什么）+ 验收层（如何验）三属性共存

---

## 设计哲学

> [FP] 第一性原理推导：spec 文档链的本质是"跨上下文记忆脊椎"——在 TRAE Auto Compaction 后，下一轮模型只能从 spec 文档恢复上下文。当前 spec-0.md 只有"任务计划"属性，缺少"规格说明"属性。原子文档11节中"模块概述/架构设计/能力详情/状态规范"承担规格属性，"任务分解/进度标记"承担计划属性，两者不冲突可共存。本升级在保留计划层基础上，为三文档注入规格层属性。

> **三文档职责分工**：
> - **任务卡**（1-clarify 产出）= 需求规格源头
> - **spec-0.md**（2-plan 产出）= 总规划 + 规格说明 + 验收标准
> - **round-N-plan.md**（Loop 阶段2 产出）= 轮次计划 + 任务实例化
> - **round-N-actual.md**（Loop 阶段4 产出）= 轮次交接（保持轻量，不升级为规格文档）

> **done_contract 七要素规范定义集中在本文件"模板1 第3.2节"**，任务卡和 round-N-plan 中需实例化填具体值（禁止写"参考 spec-0"）。

---

## 模板1：spec-0.md（总规划文档 v2.0）

> 写入时机：Loop阶段1（总规划）完成后 → `.yunshu/spec-0.md`  
> 属性：规格层 + 计划层 + 验收层（三属性共存）  
> 行数预算：≤300行

```markdown
# spec-0.md：[项目/任务名称]总规划

> 本文档是[项目/任务名称]的总执行计划。
> 所有round-N-plan.md和round-N-actual.md都基于本文档派生。

---

## 0. 文档信息

| 项目 | 内容 |
|------|------|
| 文档名称 | [填写] |
| 模块名称 | [填写] |
| 版本号 | V1.0 |
| 创建人 | [填写] |
| 创建日期 | [YYYY-MM-DD] |
| 适配平台/框架 | [填写] |
| 适配系统版本 | [填写] |
| 修订记录 | V1.0 首版 |

---

## 1. 模块概述

### 1.1 模块定位

[一句话说明定位+所属业务域+核心作用，明确为最小不可拆分基础单元，无业务耦合、可全局复用]

### 1.2 适用场景

- 场景1：[填写]
- 场景2：[填写]
- 禁止使用场景：[填写]

### 1.3 术语与定义

| 术语 | 释义 |
|------|------|
| [术语] | [释义] |

### 1.4 依赖与约束

- 框架依赖：[填写]
- SDK/库版本依赖：[填写]
- 前置依赖模块：[填写]
- 兼容性约束：[填写]

### 1.5 质量指标定义

| 指标 | 本任务目标值 | 量化方式 |
|------|------------|---------|
| 稳定性 | [填写：0=完全对齐，3=严重偏离] | 偏离done_contract的程度 |
| 稳态精度 | [填写：如100%满足率] | done_contract满足项/总项 |
| 过渡过程时间 | [填写：如≤3轮/≤100K token] | 实际消耗/预算 |
| 超调量 | [填写：如≤10%范围外操作] | 范围外文件数/总文件数 |
| 抗扰性 | [填写：如0次Checker退回] | 错误恢复次数 |

**误差预算**：SLO=[填写，如90%满足率]，误差预算=[填写，如10%]。超预算→触发策略调整。

**优先级**：稳定性 > 稳态精度 > 过渡过程时间（指标矛盾时按此优先）。

---

## 2. 整体架构设计

### 2.1 架构分层

[说明模块分层结构（原子层/组合层/业务层），明确当前模块所属层级]

### 2.2 模块结构图

```
[插入结构图/流程图，ASCII 或 mermaid]
```

### 2.3 数据流与调用逻辑

[说明数据输入→内部处理→数据输出→外部调用链路]

### 2.4 生命周期说明

[初始化/更新/销毁/异常回收完整生命周期描述]

---

## 2.5 触发器配置（trigger_config）

> 选填字段。仅当 spec-0 用于真 Loop（跨会话定时/事件触发）时配置。会话内 Loop 不填此字段。
> 详细规范见 `loop/loop-engineering.md`，SKILL.md "真 Loop 执行协议（跨会话扩展）" section。

### 字段定义

| 字段 | 类型 | 必填 | 默认值 | 说明 | 约束 |
|------|------|------|--------|------|------|
| trigger_type | string | schedule必填 | manual | 触发类型：schedule（定时）/event（事件，第二阶段）/manual（手动，默认） | enum |
| cron_expression | string | schedule必填 | - | cron表达式（5字段unix格式：分时日月周） | 最少10分钟间隔 |
| timezone | string | schedule必填 | Asia/Shanghai | 时区（IANA格式） | 如 Asia/Shanghai |
| task_instruction | string | 必填 | - | 任务指令（从用户视角描述目标，写入 Schedule message） | 必须具体可执行 |
| budget_token | number | 选填 | 500000 | 单次会话 token 上限 | 超限写 actual 结束会话 |
| budget_rounds | number | 选填 | 10 | 总轮次上限 | 超限强制结束标注"未完成" |
| max_parallel | number | 选填 | 3 | 同时运行 loop 上限 | 超限排队等待 |
| hard_gates | string[] | 选填 | ["pr_merge","arch_decision","release"] | 启用的硬门禁列表 | 三个固定门禁不可移除 |

### trigger_config 示例（每日9点代码健康检查）

```yaml
trigger_type: schedule
cron_expression: "0 9 * * 1-5"
timezone: "Asia/Shanghai"
task_instruction: "每日9点检查代码健康：扫描 .yunshu/ 状态、跑测试、检查 lint、生成报告"
budget_token: 500000
budget_rounds: 10
max_parallel: 3
hard_gates: ["pr_merge", "arch_decision", "release"]
```

### 字段说明

- **trigger_type**：手动 Loop（会话内）不填此字段或填 `manual`。真 Loop 必填 `schedule`（第一阶段）或 `event`（第二阶段）。
- **cron_expression**：5 字段 unix cron 格式（分 时 日 月 周）。秒和子分钟不支持。字段3和5默认 `*`。'每日'必须用 `* * *` 不能用 `* * 1`。同时设日和周时是 OR 不是 AND。
- **task_instruction**：会原样写入 Schedule 工具的 message 字段，必须从用户视角描述清楚目标（不是技术实现细节）。
- **budget_***：防跑飞的硬上限，任一超限立即写 round-N-actual.md 结束会话。
- **hard_gates**：三个门禁（PR合并/架构决策/对外发布）固定启用，不可移除，只可追加业务门禁。

### 与 Schedule 工具的映射

| trigger_config 字段 | Schedule 工具参数 |
|---------------------|------------------|
| trigger_type=schedule | action="create" |
| cron_expression | cron_expression |
| timezone | timezone |
| task_instruction | message（拼接状态恢复+硬门禁+预算提醒） |
| name | （由用户指定，建议用任务名） |

---

## 2.6 Phase 2 触发器配置扩展（trigger_config v2.0）

> Phase 2 在 2.5 基础上扩展 trigger_config，新增轮询触发 + Hook 配置 + 通知配置 + Message 模板。
> 详细架构见 `loop/lark-integration.md`，总规划见 `.yunshu/phase-2-spec-0.md`。

### 2.6.1 Phase 2 新增字段

| 字段 | 类型 | 必填 | 默认值 | 说明 | 约束 |
|------|------|------|--------|------|------|
| triggers | object[] | Phase 2 必填 | - | 触发器列表（schedule + poll_lark_group + lark_event[disabled]） | 至少1个 enabled |
| hooks | object | Phase 2 必填 | - | Hook 配置（hard_gate_validator） | event="Stop" |
| notification | object | Phase 2 必填 | - | 通知配置（lark_group） | identity="user" |
| message_templates | object | 选填 | - | Message 模板定义（phase2-default + phase2-poll-lark） | 5步工作流 |

### 2.6.2 Phase 2 trigger_config 完整示例

```yaml
trigger_config:
  phase: 2
  triggers:
    # 第一阶段已有
    - type: schedule
      enabled: true
      cron: "0 */10 * * * *"  # 每10分钟
      message_template: "phase2-default"
    
    # 第二阶段新增：轮询拉消息
    - type: poll_lark_group
      enabled: true
      cron: "0 */10 * * * *"
      chat_id: "oc_8b1e15245bf1ecfbe500e735d86513ea"  # R2-T1 建群后填充
      message_template: "phase2-poll-lark"
      identity: "user"
      timestamp_file: ".yunshu/last-poll-timestamp.json"
      jq_filter: '.[] | select(.create_time > last_poll_timestamp)'
      dedup_method: "message_id"
      first_poll_behavior: "recent_1_hour"
      timestamp_update: "atomic"
      command_prefix: "#云舒"
    
    # 推到后续（需 bot 身份）
    - type: lark_event
      enabled: false
      event_key: "im.message.receive_v1"
      identity: "bot"
      note: "推到 Phase 2.5 或第三阶段，爸爸自建飞书应用后启用"
  
  hooks:
    - type: hard_gate_validator
      event: "Stop"
      blocks: ["pr_merge", "arch_decision", "external_release", "budget_exceed"]
      mode_policy:
        hard_gate: "always_block"
        budget_control: "loop_only"
      self_protection:
        protected_files:
          - ".trae/hooks/hard-gate-validator.ps1"
          - ".trae/hooks/round-validator.ps1"
          - ".trae/hooks/checkpoint-validator.ps1"
          - ".trae/hooks/prompt-analyzer.ps1"
          - ".trae/hooks/session-start.ps1"
          - ".trae/hooks/yunshu-hook-lib.ps1"
          - ".trae/hooks.json"
          - ".trae/skills/yunshu-system/**"
      known_limitations:
        - "AI 工具调用绕过：Hook stdin 只含 last_assistant_message"
        - "Hook 自我保护依赖意图声明：self_protection 检测依赖 last_assistant_message 同时含文件名+意图关键词（200字符内），AI 用 Edit 直接修改受保护文件不声明时不触发（R2-T1 已验证）"
      notification:
        type: "lark_group"
        chat_id: "oc_8b1e15245bf1ecfbe500e735d86513ea"
        identity: "user"
        token_expire_fallback:
          check_method: "lark-cli whoami --json 检查 tokenStatus"
          on_expire: "降级为文件级通知(.yunshu/notification-failed.md) + pending-gate.md 兜底"
  
  notification:
    type: "lark_group"
    chat_id: "oc_8b1e15245bf1ecfbe500e735d86513ea"
    identity: "user"
    triggers:
      - "hard_gate_blocked"
      - "round_completed"
      - "dod_satisfied"
      - "budget_warning"
```

### 2.6.3 Message 模板（TRAE Work 自动化高级能力）

**phase2-default**（默认 Schedule 触发，5段）：
```
[任务指令] 检查 .yunshu/ 状态，如有未完成 Loop 续跑一轮
[状态恢复] 使用云舒系统，固定顺序读取 master_change.md → checkpoint.json → round-N-actual.md → spec-0.md
[硬门禁] PR合并/架构决策/对外发布需人工确认，hard-gate-validator Hook 强制阻断
[预算] 单次会话token≤500K，轮次≤10，同时运行≤3，Hook 强制
[通知] 关键事件推送专属通知群（chat_id: oc_8b1e15245bf1ecfbe500e735d86513ea）
```

**phase2-poll-lark**（轮询拉消息触发，6段）：
```
[任务指令] 读取专属通知群（chat_id: oc_8b1e15245bf1ecfbe500e735d86513ea）的最新消息，检测爸爸的新指令
[状态恢复] 使用云舒系统，读取 .yunshu/ 状态
[消息处理] 1) lark-cli im +chat-messages-list <chat_id> --as user 2) 过滤新消息 3) 解析指令 4) 执行
[硬门禁] PR合并/架构决策/对外发布需人工确认
[预算] 单次会话token≤500K，轮次≤10
[通知] 执行结果推送回专属通知群
```

### 2.6.4 Message 模板5步工作流（TRAE Work 自动化）

TRAE Work 自动化功能的 Message 字段支持自然语言描述，AI 会按描述执行。5步工作流确保 AI 理解完整任务：

| 步骤 | 名称 | 内容 | 对应 Message 段 |
|------|------|------|----------------|
| 1 | 参数配置 | cron / chat_id / 状态恢复路径 | [任务指令] + [状态恢复] |
| 2 | 获取凭证 | lark-cli user_access_token（环境变量已注入） | [消息处理] 第1步 |
| 3 | 数据遍历 | lark-cli im +chat-messages-list 拉取群消息 | [消息处理] 第2步 |
| 4 | 数据汇总 | 解析指令 + 状态恢复 + 执行 Loop | [消息处理] 第3-4步 |
| 5 | 异常处理 | 硬门禁阻断 / 预算超限 / 通知推送 | [硬门禁] + [预算] + [通知] |

**5步工作流设计原则**：
- **参数配置**：所有可变参数集中在第1步，便于修改
- **获取凭证**：明确凭证来源（环境变量注入 vs 手动 auth）
- **数据遍历**：明确数据源和遍历方式（lark-cli 命令）
- **数据汇总**：明确数据处理逻辑（过滤/解析/执行）
- **异常处理**：明确异常场景和降级方案

### 2.6.5 与第一阶段 trigger_config 的关系

| 维度 | 第一阶段（2.5） | Phase 2（2.6） |
|------|---------------|---------------|
| 触发类型 | schedule only | schedule + poll_lark_group + lark_event[disabled] |
| Hook | 无（规则约束） | hard_gate_validator（强制阻断） |
| 通知 | 无（文件级 pending-gate.md） | lark_group（群聊通知）+ 文件级兜底 |
| Message 模板 | 单段 task_instruction | 5段/6段结构化模板 |
| 强制力 | AI 自判 | Hook 强制 |

> Phase 2 的 trigger_config 是第一阶段的超集——第一阶段的字段仍然有效，Phase 2 新增字段为可选扩展。

---

## 3. 基础原子能力详情（核心）

### 3.1 能力清单

| 能力名称 | 能力说明 | 是否必填 | 备注 |
|---------|---------|---------|------|
| [能力] | [说明] | [必填/选填] | [备注] |

### 3.2 done_contract 字段规范（核心约束·集中定义·schema v2.0）

> 此表为 spec 文档链的完成契约规范定义。任务卡和 round-N-plan 中需实例化填具体值（禁止写"参考 spec-0"）。
> 字段名与 explorer.md/manager.md 中的 done_contract 字段名必须保持一致。
> **分级必填原则**：
> - **任务卡阶段（1-clarify，简单任务）**：可只填核心 2 字段（visual_standard + anti_placeholder）
> - **spec-0/round-N-plan 阶段（2-plan 及以后）**：必须填全部 7 必填字段
> - **多媒体任务**：在 7 必填字段基础上，额外填多媒体可选字段

#### 3.2.1 七要素必填字段（spec-0/round-N-plan 阶段全填，任务卡阶段简单任务可只填核心2字段）

| 字段 | 类型 | 默认值 | 必填 | 说明 | 约束 |
|------|------|--------|------|------|------|
| visual_standard | string[] | - | 必填（核心） | 视觉/行为标准，可观察可截图 | 禁止"至少N种"模糊表述，必须具体可验证 |
| observable_evidence | string[] | - | 必填 | 验证证据（CLI输出/截图/测试结果） | 禁止"看起来对"，必须可复现 |
| anti_placeholder | string[] | [] | 必填（核心） | 禁止的占位符形式（如"纯色块冒充角色""缩放闪烁冒充动画"） | 至少1条 |
| fp_derivation | string | - | 必填 | [FP]第一性原理推导记录 | 必须从基本事实推导，非套用类比 |
| ar_review | string | - | 必填 | [AR]对抗式审查清单 | 至少1个攻破点+修复方案 |
| inv_check | string[] | - | 必填 | [INV]逆向预演Top3致死场景 | 至少3个场景，每个含避免方案 |
| 2nd_check | string | - | 必填 | [2nd]二阶追问连锁后果 | 至少2层连锁，识别风险节点 |

#### 3.2.2 多媒体可选字段（仅多媒体任务必填，非多媒体任务可省略）

| 字段 | 类型 | 默认值 | 必填 | 说明 | 约束 |
|------|------|--------|------|------|------|
| animation_standard | string[] | [] | 多媒体任务必填/非多媒体可省略 | 动画标准（如"骨骼动画60fps""状态间过渡0.05-0.2s混合""循环动画首尾帧无缝"） | 多媒体任务至少1条 |
| audio_standard | string[] | [] | 多媒体任务必填/非多媒体可省略 | 音效标准（如"攻击音效在命中帧触发""BGM 44.1kHz无缝循环""音量峰值-3dB"） | 多媒体任务至少1条；SKILL.md 反模式第19项仅适用于多媒体任务 |
| asset_dependency | string[] | [] | 多媒体任务必填/非多媒体可省略 | 依赖的资产ID列表（如['AST-001','AST-003']） | 无资产依赖填[] |

### 3.3 事件回调

| 事件名 | 触发时机 | 回调参数 | 使用场景 |
|--------|---------|---------|---------|
| [事件] | [时机] | [参数] | [场景] |

### 3.4 状态规范

- **默认状态**：[填写，如 drafting/ready/executing/completed]
- **加载状态**：[填写]
- **禁用状态**：[填写，如 blocked]
- **异常状态**：[填写，如 rejected]
- **选中状态**：[填写，如 active/archived]

---

## 4. 总目标 + DoD完成标准

### 总目标

[一句话描述任务总目标]

### DoD完成标准

1. [DoD-1：可检查的完成标准]
2. [DoD-2：可检查的完成标准]
...

---

## 5. 任务分解（五维口径）·[FP]/[AR]

> "怎么做"维度强制 [FP]：方案选型回到基本事实重推，不套用"行业通常这么做"的类比。
> "如何验"维度强制 [AR]：交付前对抗式审查，攻击者视角/边界数据找漏洞。
> 每个任务必须含 done_contract 实例化（填具体值，禁止写"参考 spec-0"）。

### 任务1：[任务名称]
- **做什么**：[一句话描述]
- **为什么**：[对应哪个DoD]
- **怎么做**：[实现路径，含 [FP] 推导]
- **用什么**：[技术选型/工具]
- **如何验**：[验证方式，含 [AR] 对抗式审查]
- **done_contract 实例化**：
  - visual_standard: [具体值]
  - observable_evidence: [具体值]
  - anti_placeholder: [具体值]
  - fp_derivation: [具体值]
  - ar_review: [具体值]
  - inv_check: [具体值]
  - 2nd_check: [具体值]

### 任务2：[任务名称]
- **做什么**：...
- **为什么**：...
- **怎么做**：...
- **用什么**：...
- **如何验**：...
- **done_contract 实例化**：
  - visual_standard: [具体值]
  - observable_evidence: [具体值]
  - anti_placeholder: [具体值]
  - fp_derivation: [具体值]
  - ar_review: [具体值]
  - inv_check: [具体值]
  - 2nd_check: [具体值]

（继续列出所有任务）

---

## 6. 占位符注册表

| ID | 位置 | 描述 | 计划实现轮次 | 状态 |
|----|------|------|------------|------|
| (空) | | | | |

> 每轮round-N-actual.md必须更新此注册表。DoD检查时，所有pending项必须变成done。

---

## 7. 资产注册表

> 触发条件：任务涉及多媒体资产（角色建模/动画/音效/特效/立绘等）时必须维护。无多媒体资产时本节可省略。

| ID | 类型 | 名称 | 规格 | 参考来源 | 生成方式 | 状态 |
|----|------|------|------|---------|---------|------|
| AST-001 | 立绘 | [角色名]立绘 | 1024x1024 PNG透明 | [参考截图URL] | GenerateImage | pending |
| AST-002 | 骨骼动画 | [角色名]Spine | .skel+.atlas+.png | [参考视频URL] | 外购/手工 | pending |
| AST-003 | 帧动画 | [角色名]攻击序列 | 8帧@24fps 512x512 | [参考视频帧] | GenerateImage+代码 | pending |
| AST-004 | 音效 | [技能名]音效 | 44.1kHz WAV ≤1s | [参考音频] | 下载/合成 | pending |
| AST-005 | BGM | [场景名]BGM | OGG+M4A 循环 | [参考音乐] | 下载/AI生成 | pending |
| AST-006 | 特效 | [技能名]粒子 | 32帧序列帧 | [参考视频] | GenerateImage+代码 | pending |

### 资产类型说明

| 类型 | 说明 | 生成方式选项 |
|------|------|-------------|
| 立绘 | 角色静态画像（非战斗界面） | GenerateImage / 手工绘制 / 下载 |
| 骨骼动画 | Spine/DragonBones骨骼动画 | 手工制作 / 外购 / AI辅助 |
| 帧动画 | 逐帧精灵图序列 | GenerateImage+代码 / 手工绘制 |
| 音效 | 短音效（攻击/UI/受击） | 下载 / Web Audio合成 / AI生成 |
| BGM | 背景音乐 | 下载 / AI生成 / 委托制作 |
| 特效 | 粒子/序列帧特效 | 代码生成 / GenerateImage+代码 |
| 3D模型 | 角色/场景3D模型 | AI生成(Meshy/Tripo) / 手工建模 |

### 资产注册表规则

1. **ID命名**：AST-XXX格式，XXX为三位数字，从001开始递增
2. **状态流转**：pending → generating → done / pending → failed
3. **每轮更新**：round-N-actual.md必须更新资产注册表（新增资产、更新状态）
4. **DoD检查**：Loop阶段6检查时，资产注册表中所有pending项必须变成done
5. **规格必填**：每个资产必须有明确规格（分辨率/帧率/格式/时长）
6. **参考来源**：高保真复刻任务（L3-L4）必须填写参考来源
7. **生成方式**：必须明确标注生成方式，不能写"待定"
8. **资产不是占位符**：资产生成后必须替换占位符，不得用占位符长期替代

---

## 8. 预估轮次数 + [2nd] 连锁后果

**[N]轮**。理由：[为什么需要这么多轮]

### [2nd] 二阶追问

- 一阶后果：[填写]
- 二阶后果：[填写]
- 三阶后果：[填写]
- **风险节点**：[填写]
- **缓解**：[填写]

---

## 9. 风险与回滚 + [INV] 致死场景

| 风险 | 概率 | 影响 | 回滚方案 |
|------|------|------|---------|
| [风险1] | [低/中/高] | [低/中/高] | [回滚方案1] |
| [风险2] | [低/中/高] | [低/中/高] | [回滚方案2] |

### [INV] 逆向预演（Top3 致死场景）

- 致死场景1：[场景描述] → 避免：[方案]
- 致死场景2：[场景描述] → 避免：[方案]
- 致死场景3：[场景描述] → 避免：[方案]

---

## 10. 进度标记

- [ ] 任务1：[任务名称]
- [ ] 任务2：[任务名称]
...

---

## 11. 附录

### 参考文档

- [文档1]
- [文档2]

### 依赖库地址

- [库1]

### 更新记录

- V1.0 ([YYYY-MM-DD])：[说明]
```

---

## 模板2：round-N-plan.md（轮次计划文档 v2.0）

> 写入时机：Loop阶段2（轮次规划）完成后 → `.yunshu/round-N-plan.md`（N替换为轮次号）  
> 属性：规格层（轮次元数据+衔接）+ 计划层（任务实例化）+ 验收层（完成标准）  
> 行数预算：≤150行  
> done_contract 七要素规范定义见 spec-0.md 第3.2节，本模板中实例化填具体值

```markdown
# round-N-plan.md：第[N]轮计划

> 基于spec-0.md和round-(N-1)-actual.md（如有）规划

---

## 0. 文档信息

| 项目 | 内容 |
|------|------|
| 轮次 | 第[N]轮 |
| 版本号 | V1.0 |
| 创建日期 | [YYYY-MM-DD] |
| 前置轮次 | [无（首轮）/ round-(N-1)-actual.md] |
| 总规划 | spec-0.md |

---

## 1. 与上轮衔接

> N=1 时填"无，首轮"。N>1 时从 round-(N-1)-actual.md 提取关键信息。

- 上轮完成：[填写]
- 上轮遗留：[填写]
- 上轮发现的风险：[填写]
- 下一轮需要知道的关键信息：[填写]

---

## 2. 本轮目标 + 非目标

### 本轮目标

[本轮要完成spec-0.md中的哪些任务/子任务]

### 本轮非目标

- [排除项1]：原因[XXX]，留到第[M]轮
- [排除项2]：原因[XXX]

---

## 3. 上下文预算评估

- 当前上下文状态：[充足/紧张/不足]
- 本轮规划任务数：[X]个（最多3个）
- 预计上下文消耗：[估算]

---

## 4. 任务清单

> 每个任务含 done_contract 实例化（填具体值，禁止写"参考 spec-0"）。
> done_contract 七要素规范定义见 spec-0.md 第3.2节。

### 任务A：[任务名称]
- **做什么**：[详细描述]
- **怎么做**：[详细步骤，含 [FP] 推导]
- **复现标准**：[对照 done_contract.visual_standard]
- **观察方式**：[如何验证——浏览器截图/CLI输出/测试结果]
- **占位符声明**：[如有]"本轮先做占位符[PH-XXX]，第[M]轮完整实现"
- **完成标准**：[可验证的标准，对照 done_contract.anti_placeholder]
- **测试编排预声明** [可选，复杂任务必填]：[预识别的风险点和边界值，供 round-N-actual 的"风险驱动测试编排"section 使用。如："风险点=空输入/超大输入；边界值=0/负数/最大值"]
- **done_contract 实例化**：
  - visual_standard: [具体值]
  - observable_evidence: [具体值]
  - anti_placeholder: [具体值]
  - fp_derivation: [具体值]
  - ar_review: [具体值]
  - inv_check: [具体值]
  - 2nd_check: [具体值]

### 任务B：[任务名称]
- **做什么**：...
- **怎么做**：...
- **复现标准**：...
- **观察方式**：...
- **占位符声明**：...
- **完成标准**：...
- **done_contract 实例化**：
  - visual_standard: [具体值]
  - observable_evidence: [具体值]
  - anti_placeholder: [具体值]
  - fp_derivation: [具体值]
  - ar_review: [具体值]
  - inv_check: [具体值]
  - 2nd_check: [具体值]

---

## 5. 本轮不做哪些（明确排除）

- [排除项1]：原因[XXX]，留到第[M]轮
- [排除项2]：原因[XXX]

---

## 6. 本轮完成标准

1. [标准1]
2. [标准2]

---

## 7. 风险与回滚（轮次级）

| 风险 | 概率 | 影响 | 回滚方案 |
|------|------|------|---------|
| [风险] | [低/中/高] | [低/中/高] | [方案] |

---

## 8. 附录（可选）

- 参考文档：[填写]
- 与上轮 actual 的衔接说明：[填写]
```

---

## 模板3：round-N-actual.md（轮次交接文档·保持轻量不升级）

> 写入时机：Loop阶段4（轮次交接）完成后 → `.yunshu/round-N-actual.md`（N替换为轮次号）  
> 执行者写初稿，验证者审查后确认  
> **设计决策**：交接文档保持轻量，不升级为规格文档（避免交接负担过重）

```markdown
# round-N-actual.md：第[N]轮实际执行交接

> 对照round-N-plan.md逐任务记录实际执行情况

## 本轮实际做了什么

### 任务A：[任务名称]
- **计划**：[从plan中复制]
- **实际执行**：[实际做了什么]
- **状态**：[完成/部分完成/未完成]
- **证据**：[文件路径/测试结果/截图等]

### 任务B：[任务名称]
- **计划**：[从plan中复制]
- **实际执行**：[实际做了什么]
- **状态**：[完成/部分完成/未完成]
- **证据**：[文件路径/测试结果/截图等]

## 新建/修改的文件列表

| 文件路径 | 操作 | 说明 |
|----------|------|------|
| [路径] | 新建/修改/删除 | [说明] |

## 占位符更新

| ID | 位置 | 描述 | 计划实现轮次 | 状态变更 |
|----|------|------|------------|---------|
| [PH-XXX] | [位置] | [描述] | 第[M]轮 | pending→done / 新增pending |

> 同时更新spec-0.md中的占位符注册表

## 4.5 质量指标实测

> 对照spec-0.md中"1.5 质量指标定义"的目标值，实测本轮质量。

| 指标 | 目标值 | 实测值 | 达标？ |
|------|--------|--------|--------|
| 稳定性 | [填] | [填] | ✅/❌ |
| 稳态精度 | [填] | [填] | ✅/❌ |
| 过渡过程时间 | [填] | [填] | ✅/❌ |
| 超调量 | [填] | [填] | ✅/❌ |
| 抗扰性 | [填] | [填] | ✅/❌ |

**误差预算消耗**：本轮消耗[填]%，累计消耗[填]%，剩余[填]%。
**稳定性裕度**：上下文裕度[填]% / 轮次裕度[填]% / 预算裕度[填]% / Checker退回率[填]%。
**自镇定触发**：[无 / 触发了什么动作 / 调整了什么参数]

## 遇到的问题和解决方案

| 问题 | 解决方案 | 是否需要下轮跟进 |
|------|----------|----------------|
| [问题1] | [解决方案1] | 是/否 |

## 风险驱动测试编排（Risk-Driven Test Orchestration）

> AI 基于本轮产出自主编排测试，但必须对照 done_contract 逐条覆盖。
> 分层自主原则：预期层固定（done_contract）+ 编排层自主（AI 决定怎么测）+ 对抗层独立（[AR] 子 Agent）。
> 行数预算：≤30行。本 section 与下方"对抗式审查结论[AR]"分工——本节收集证据，[AR]节找漏洞。

### 测试编排 checklist（5 题必答）

1. **本轮产出最可能在哪里崩？** [基于产出的风险点，至少 1 个]
2. **哪些字段是 anti_placeholder 禁止的？** [对照 done_contract.anti_placeholder 逐条列出]
3. **边界值是什么？** [0/负数/最大值/空值/超长字符串/未来时间戳等，至少 2 个]
4. **用什么工具验证？** [CLI 命令/截图/测试用例/浏览器 DevTools，必须具体]
5. **测几次？** [每个 visual_standard 至少 1 次 + 每个风险点至少 1 次，硬上限 10 次]

### 测试计划

| # | 测试目标 | 对应 done_contract 字段 | 测试方法 | 预期证据 | 实际结果 |
|---|---------|----------------------|---------|---------|---------|
| 1 | [风险点1描述] | visual_standard / anti_placeholder / ... | [具体方法] | [可复现证据] | PASS/FAIL |
| 2 | [边界值1描述] | anti_placeholder | [具体方法] | [可复现证据] | PASS/FAIL |

### 测试执行结果

[逐条记录测试结果，附证据。禁止只写"测试通过"——必须有可复现证据：CLI 输出/截图路径/测试日志]

> 硬规则：测试计划表中"对应 done_contract 字段"列禁止为空。无对应字段的测试不算覆盖。无证据的 PASS 等同 FAIL。

## 对抗式审查结论[AR]（本轮自审·对抗式视角）

> 注意：本节是 [AR] 对抗式审查（找漏洞），与上方"风险驱动测试编排"（收集证据）分工不同。测试编排收集正面证据，[AR] 从攻击者视角找漏洞。两者都不可省略。

- 攻击点1：[从对立面视角找本轮产出的可攻破点] → 状态：已修复/残留风险
- 攻击2：[...] → ...
- 残留风险：[如有]

## 下一轮需要知道的关键信息

1. [关键信息1]
2. [关键信息2]
3. [关键信息3]

## spec-0.md进度更新

- [x] 任务1（本轮完成）
- [ ] 任务2（下轮继续）
...

## Checker 审查

> 此 section 由 Checker 子 Agent 审查后追加，Hook 强制检查此 section 存在且结果为"通过"。

[Checker 审查结果]
```

---

## 占位符注册表规则

1. **新增占位符**：在round-N-actual.md的"占位符更新"表格中新增行，同时在spec-0.md的占位符注册表中新增
2. **更新状态**：占位符实现后，状态从pending改为done，在round-N-actual.md和spec-0.md中同步更新
3. **DoD检查**：Loop阶段6检查时，spec-0.md占位符注册表中所有pending项必须变成done，否则Loop不结束
4. **ID命名**：PH-XXX格式，XXX为三位数字，从001开始递增
5. **占位符不是逃避**：每个占位符必须有明确的"计划实现轮次"，不能写"待定"

---

## 版本演进记录

- V1.0：首版，3模板（spec-0/round-N-plan/round-N-actual），偏任务计划型
- V2.0（2026-07-02）：升级为原子级精细度
  - spec-0 模板从8节扩展为11节（新增文档信息/模块概述/架构设计/能力详情含done_contract七要素规范/事件回调/状态规范/附录）
  - round-N-plan 模板从7节扩展为8节（新增文档信息/与上轮衔接/任务级done_contract实例化/轮次级风险回滚/附录）
  - round-N-actual 模板保持不变（交接文档轻量属性）
  - done_contract 从3字段升级为7字段（新增 fp_derivation/ar_review/inv_check/2nd_check，对齐 [FP]/[AR]/[INV]/[2nd] 四元准则）
  - 设计哲学新增 [FP] 推导 section
  - 三文档职责分工明确化
