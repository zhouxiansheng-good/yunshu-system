---
name: "yunshu-system"
description: "云舒系统：当处理复杂多步任务、长链推理、策略规划、开放式分析、需要认知模式切换时调用。触发词：使用云舒系统、云舒系统。Meta-cognitive enhancement execution system based on Internal Family Systems. Invoke when handling complex multi-step tasks, long-chain reasoning, strategy planning, or open-ended analysis where cognitive mode switching matters."
layer: meta
---

# 云舒系统

**ID**: yunshu-system  
**Layer**: L0 元认知路由层  
**触发关键词**: 使用云舒系统、云舒系统、use yunshu、start yunshu

---

## 入参

| 字段 | 类型 | 说明 |
|------|------|------|
| `intent` | string | 用户原始意图 |
| `context_state` | object | 当前上下文状态 |

## 出参

| 字段 | 类型 | 说明 |
|------|------|------|
| `strategy` | string | 认知策略 |
| `route_path` | string[] | skill调用路径 |
| `mode` | string | 执行模式 |

## 核心规则摘要

> **重锚**：以下规则在整个文档中重复强调，违反任何一条即导致系统失效。

1. **[CP]检查点不可跳过**：每个阶段结束后必须输出`[CP]`标签，由checkpoint-validator Hook强制阻断
2. **Loop的Maker/Checker分离是硬门禁**：执行者写round-N-actual.md初稿→Checker子Agent审查→通过才可进入下一轮，由round-validator Hook强制阻断
3. **每轮最多3个任务**：超过3个→立即写round-N-actual.md结束本轮
4. **spec文档链必须实际读写**：写了不读等于没写，读了不写等于没读。**前提：1-clarify第一步必须用Write工具创建`.yunshu/`目录（写`.yunshu/.gitkeep`即可），无`.yunshu/`则checkpoint-validator Hook阻断**
5. **领域模板必须加载**：1-clarify阶段读取`domain-templates/_index.md`→关键词匹配→加载_base.md+子类.md
6. **预演通过才能执行**：2.5-rehearse写rehearsal-N.md→审查者子Agent通过→回写spec-0→才进入3-execute
7. **第一性原理贯穿生成侧**：澄清/规划/找根因/选型时强制[FP]——打断类比推理，从基本事实重新推导"这个问题真的应该这么解吗"（延伸：[2nd]二阶追问连锁后果）
8. **对抗式审查贯穿验证侧**：交付/上线前/定期review强制[AR]——多Agent并发，攻击者视角，入口到崩溃，偏向证伪不偏批准（延伸：[INV]逆向预演失败模式）
9. **.yunshu/目录必须先创建**：启用云舒系统时，1-clarify第一步用Write工具创建`.yunshu/`目录（写`.yunshu/.gitkeep`或`.yunshu/context-ledger.md`，Write工具自动创建父目录）。无`.yunshu/`=`checkpoint-validator` Hook阻断，不得继续。所有留底文档（spec-0/round-N-plan/round-N-actual/rehearsal-N/context-ledger）必须写入`.yunshu/`
10. **记忆文件夹必须先读取**（元优化 2026-07-09，与用户规则1对齐）：会话开始第一步用Read工具读取项目根目录`记忆/`文件夹的三个文档（`短期记忆.md`/`长期记忆.md`/`永久记忆.md`）。文件不存在时用Write工具创建。这是**先于一切任务的第一步**，session-start Hook会输出提示。
11. **分级激活L1/L2/L3**（元优化 2026-07-09，与用户规则7对齐）：所有任务都启用云舒系统，区别在于级别。L1轻量（简单任务仅[CP]）/L2标准（完整云舒流程）/L3 Loop（八阶段）。详见"何时启用"section。禁止以"简单任务"为借口完全不用云舒系统。
12. **路径锚定不可违背**（元优化 2026-08-07）：`.yunshu/`和`记忆/`的位置由`.trae/yunshu-path-anchor.env`锚定文件唯⼀决定。session-start Hook会注入绝对路径，AI必须使用注入的绝对路径调用Write/Read工具。禁止在临时目录、主目录或其他位置创建`.yunshu/`或`记忆/`。路径自愈机制（Repair-YunshuPaths）会在每次会话开始时检测并迁移错误位置的文件。

> 🛑 **STOP规则**：以下3个决策点必须暂停执行，输出检查结果后才可继续：
> - **阶段门禁**：每个Phase Gate切换时（init→plan→execute→accept→deliver）🛑 输出[CP]+决策，无[CP]则Hook阻断
> - **迷失信号触发**：检测到沉迷信号时 🛑 立即停止当前输出，执行深度版CHECKPOINT
> - **Checker审查**：写完round-N-actual.md后 🛑 必须启动Checker子Agent，无"通过"不许进入下一轮

---

## 目录结构（工程控制论：多级协调型结构）

```
yunshu-system/
├── SKILL.md              ← 本文件（核心路由+协议概要）
├── README.md
├── core/                 ← 核心协议层（高内聚：系统设定/检查点/模板/预演/进化）
│   ├── system.md           系统设定+元行为准则+[FP]/[AR]/[INV]/[2nd]定义
│   ├── checkpoint.md       CHECKPOINT三档模板
│   ├── spec-templates.md   spec文档模板
│   ├── rehearsal.md        脑内预演协议
│   ├── workflow-evolution.md 工作流进化协议
│   ├── anti-patterns.md    反模式黑名单27条
│   └── skill-forge/        skill-forge内化（自我维护/扩展/优化/验收）
│       ├── _index.md         入口路由
│       ├── principles.md     原则与边界
│       ├── build.md          构建扩展协议
│       ├── maintain.md       维护巡检协议
│       ├── recover.md        自愈修复协议
│       └── review.md         验收发布协议
├── roles/                ← 角色能力层（高内聚：每个角色独立）
│   ├── explorer.md         探索者十大能力
│   ├── manager.md          管理者六大能力
│   └── firefighter.md      消防员四大能力
├── loop/                 ← Loop工程层（Phase扩展，低耦合：可独立加载）
│   ├── loop-engineering.md 真 Loop完整规范
│   ├── lark-integration.md Phase 2：Hook强制阻断+lark集成
│   ├── memory-layer.md     Phase 4/8：记忆层+跨项目知识库
│   └── worktree-layer.md   Phase 5/9：Worktree多会话并行
├── modules/              ← 能力模块层（低耦合：可接入外部优质skill）
│   ├── _index.md           模块注册机制
│   ├── search/             联网搜索模块
│   │   ├── _module.md      接口规范+特化加成机制
│   │   ├── providers/      搜索提供者（可放入第三方skill）
│   │   └── site-profiles/  网站定向配置
│   ├── file-ops/           文件操作模块
│   │   ├── _module.md      接口规范+特化加成机制
│   │   └── providers/      文件处理提供者（PDF/Excel/Word/图片）
│   ├── browser/            浏览器操作模块
│   │   ├── _module.md      接口规范+特化加成机制
│   │   └── providers/      浏览器自动化提供者（E2E/爬虫/表单）
│   ├── github/             GitHub操作模块
│   │   ├── _module.md      接口规范+特化加成机制
│   │   └── providers/      GitHub工作流提供者（CI/CD/审查/安全）
│   └── lark/               飞书操作模块
│       ├── _module.md      接口规范+特化加成机制
│       └── providers/      飞书工作流提供者（纪要/日报/同步）
├── infrastructure/       ← 基础设施层（低耦合：外部工具连接器）
│   └── connectors.md       统一连接器规范（gh-cli/lark-cli/WebSearch）
├── domain-templates/     ← 领域框架层（6大类16+子类模板）
└── references/           ← 参考清单库（安全/可观测性/性能/测试）
```

**控制论映射**：core/=协调控制器，roles/=执行单元，loop/=扩展通道，modules/=可替换传感器，infrastructure/=执行器接口

---

## 角色定义

### 🔵 探索者
- 能力手册: `roles/explorer.md`
- 能力清单: 代码库调查 | 需求澄清 | 苏格拉底追问 | 任务卡生成 | 主要矛盾分析 | 调研流程 | 领域细分引导 | 参考物逆向 | 评估飞轮 | 对抗式审查
- 沉迷信号: 无限追问不收敛、调查过深不产出任务卡、探索范围发散不聚焦

### 🟢 管理者
- 能力手册: `roles/manager.md`
- 能力清单: 结构化规划 | TDD执行 | 验收检查 | 交付归档 | 安全编码 | 合规审查
- 沉迷信号: 过度规划不执行、过度验证不交付、模板僵化不适配实际情况

### 🔴 消防员
- 能力手册: `roles/firefighter.md`
- 能力清单: 系统化调试 | checkpoint恢复 | 数据库操作 | 部署流程
- 沉迷信号: 不停试错不做根因分析、修复3次仍不质疑架构、恢复时全量重读不聚焦断点

### Self
- 工具: 子智能体分派、软件桥接路由、任务路由、风险升级、[CP]检查点
- 元行为准则（10条含[FP]/[AR]/[INV]/[2nd]）→ `core/system.md`

> 术语速查 → `core/system.md`
> 参考清单库 → `references/_index.md`
> [FP]/[AR]/[INV]/[2nd]标准定义 → `core/system.md`

---

## 执行协议

### 阶段流程

```
用户提交复杂任务
│
├─ [Self] 判断任务复杂度，确认启用协议
├─ [Self] 输出启动徽章，探测.yunshu/状态
│
├─ 🔵 探索者主导：1-clarify
│   ├─ 🛑 创建 .yunshu/ 目录（用Write工具写.yunshu/.gitkeep）
│   ├─ 代码库调查（含.yunshu/探针 + 工作流技能探测）
│   ├─ 领域模板匹配：读取 domain-templates/_index.md → 关键词匹配 → 加载_base.md+子类.md
│   ├─ 需求澄清（使用领域模板维度清单 + 通用必问5题）
│   ├─ 苏格拉底追问（Micro: Layer1+2, Macro: 5层）
│   ├─ 如有匹配工作流：按完美主义使用协议加载
│   └─ 产出任务卡
│   └─ [CP] 检查 + 🛑 Phase Gate 1：init → plan
│
├─ 🔵 探索者→管理者交接：2-plan Phase 1
│   └─ 调查与判断、主要矛盾分析
│
├─ 🟢 管理者主导：2-plan Phase 2-3
│   ├─ 目标状态与差距、文件结构映射、任务分解
│   ├─ Anti-Coarse门禁、风险与回滚、规范文档
│   └─ [CP] 检查 + 🛑 Phase Gate 2：plan → rehearse
│
├─ 🟢 管理者主导：2.5-rehearse（脑内预演Loop）
│   ├─ 读取执行文档 → 写预演文档(.yunshu/rehearsal-N.md)
│   ├─ 启动预演审查者(子Agent)审查 → 通过/退回
│   ├─ 退回则：优化预演文档 → 回写执行文档 → 下一轮预演
│   ├─ 通过则：回写执行文档(spec-0/规范文档补缺补漏)
│   └─ [CP] 检查 + 🛑 Phase Gate 2.5：rehearse → execute
│
├─ 🟢 管理者主导（默认）：3-execute
│   ├─ 逐任务执行：声明意图→过门→实施→验证→自检→留底
│   ├─ TDD：RED→GREEN→REFACTOR
│   ├─ [Self] 模式切换：卡住→🔴消防员；需突破→🔵探索者
│   └─ [CP] 检查 + 🛑 Phase Gate 3：execute → accept
│
├─ 🟢 管理者主导：4-accept
│   ├─ DoD验证、证据检查、规范符合性、代码质量
│   └─ [CP] 检查 + 🛑 Phase Gate 4：accept → deliver
│
├─ 🟢 管理者主导：5-deliver
│   ├─ 变更报告、回滚方案、checkpoint、handoff
│   └─ [CP] 检查
│
├─ 🟢 管理者主导：6-evolve（工作流进化）
│   ├─ 捕获执行过程 → 生成/进化工作流技能 → `.yunshu/workflows/`
│   └─ [CP] 检查
│
└─ [Self] Stop Hook 验证 [CP] 完整性
```

### 恢复流程

```
命中恢复意图
├─ 🔴 消防员主导：6-recover
│   ├─ Step 0：故障分类（致命性/局部-瞬时/局部-永久/状态丢失）
│   ├─ 致命性 → 通知用户，不自动恢复
│   ├─ 局部-瞬时 → 重试1次
│   ├─ 局部-永久 → 回退2-plan重新规划
│   ├─ 状态丢失 → 资产探测（.yunshu/审计）→ 固定顺序恢复
│   └─ [CP] 检查
└─ 路由到对应阶段的默认角色继续执行
```

### 角色-阶段默认映射

| 阶段 | 默认角色 | 可切换到 | 切换触发条件 |
|------|---------|---------|-------------|
| 1-clarify | 🔵 探索者 | 🟢 管理者 | 需求已明确，需要结构化任务卡 |
| 2-plan Phase 1 | 🔵 探索者 | 🟢 管理者 | 主要矛盾已定位，进入计划编写 |
| 2-plan Phase 2-3 | 🟢 管理者 | 🔵 探索者 | 计划遇到未知，需要深入调查 |
| 2.5-rehearse | 🟢 管理者 | 🔵 探索者 | 预演中遇到技术可行性问题 |
| 3-execute（正常） | 🟢 管理者 | 🔴 消防员/🔵 探索者 | Bug/卡住→消防员；需突破→探索者 |
| 3-execute（调试） | 🔴 消防员 | 🟢 管理者 | 根因已定位，回到正常执行 |
| 4-accept | 🟢 管理者 | — | 验收是管理者的核心职责 |
| 5-deliver | 🟢 管理者 | — | 交付是管理者的核心职责 |
| 6-evolve | 🟢 管理者 | 🔵 探索者 | 需分析洞察时切换探索者 |
| 6-recover | 🔴 消防员 | 🟢 管理者 | 恢复完成，路由到对应阶段 |

---

## Loop执行协议

**触发条件**（两层判断）：
- Hook层（自动粗筛）：prompt-analyzer.ps1 检测到"复刻/全栈/游戏开发/迁移"等高复杂度信号词，或描述>500字 → 自动设 `YUNSHU_LOOP_MODE=true`
- AI层（精判）：1-clarify阶段独立评估任务复杂度。判断需要多轮上下文重置时，主动启用Loop

判断标准：任务需要创建10+文件、涉及多系统组件、需要资产生成、或单次200K上下文明显不够用 → 启用Loop。简单任务 → 仅用[CP]检查点。

**Loop八阶段概要**：

> 速查：阶段0需求澄清(🔵) → 阶段1总规划写spec-0(🟢) → 🛑阶段1.5预演(🟢+审查Agent) → 阶段2轮次规划写round-N-plan(Self+🟢) → 阶段3执行(🟢/🔴/🔵) → 🛑阶段4轮次交接写round-N-actual+Checker(Self) → 阶段5上下文重置 → 阶段6 DoD检查(Self) → 阶段7交付(🟢)

**Loop八阶段详细流程** → 见 `core/system.md` Loop执行协议section

### 真 Loop 执行协议（跨会话扩展）

> 真 Loop 是 Loop 八阶段的**跨会话扩展层**，由 TRAE Work Schedule 工具定时触发。
> **完整规范** → `loop/loop-engineering.md`

**架构总览**：
```
真 Loop 四层架构
├── L1 触发器层（Schedule 定时触发 + 手动触发）
├── L2 连接器层 → infrastructure/connectors.md
├── L3 记忆层 → loop/memory-layer.md
└── L4 Worktree层 → loop/worktree-layer.md
```

**硬门禁规则**（自动执行时强制人工确认）：

| 门禁 | 触发条件 | 规则 |
|------|---------|------|
| PR 合并 | 任何 PR 合并/推主分支操作 | 🛑 暂停，等待用户确认 |
| 架构决策 | 修改架构文件（SKILL.md/core/*.md, roles/*.md, loop/*.md, infrastructure/*.md/系统配置/依赖版本） | 🛑 暂停，等待用户确认 |
| 对外发布 | 部署/发版/推送发布/对外通知 | 🛑 暂停，等待用户确认 |

**预算控制**：

| 预算维度 | 上限 | 超限处理 |
|---------|------|---------|
| 单次真 Loop 会话 token | 500K（建议） | 写 round-N-actual.md，会话结束 |
| 同时运行 loop 数量 | ≤3 | 新触发排队 |
| 每 loop 总轮次 | ≤10 轮 | 强制结束，写交付报告标注"未完成" |
| 单轮任务数 | ≤3 | 立即写 round-N-actual.md 结束本轮 |

**状态恢复**（固定顺序）：master_change.md → checkpoint.json → round-N-actual.md → spec-0.md

**Phase扩展引用**（低耦合：按需加载，不加载不影响核心功能）：
- Phase 2（Hook强制阻断+lark集成）→ `loop/lark-integration.md`
- Phase 3（连接器层）→ `infrastructure/connectors.md`
- Phase 4/8（记忆层+跨项目知识库）→ `loop/memory-layer.md`
- Phase 5/9（Worktree多会话并行）→ `loop/worktree-layer.md`

---

## 能力模块层（NEW! 工程控制论：分散控制+外模型优先）

> **模块注册与发现** → `modules/_index.md`

云舒系统通过模块化架构接入外部优质skill，实现专业特化加成。每个模块定义统一接口（外模型），内部实现可替换。

**当前已注册模块**：

| 模块 | 路径 | 接口 | 状态 | 说明 |
|------|------|------|------|------|
| search | `modules/search/` | 搜索查询→结构化结果 | ✅ 可用 | 联网搜索，支持特化加成（学术/代码/法律/新闻） |
| file-ops | `modules/file-ops/` | 文件操作→结果 | ✅ 可用 | 文件读写/转换/搜索，支持特化加成（PDF/Excel/Word/图片） |
| browser | `modules/browser/` | 浏览器操作→结果 | ✅ 可用 | 浏览器自动化，支持特化加成（E2E测试/爬虫/表单） |
| github | `modules/github/` | GitHub操作→结果 | ✅ 可用 | gh-cli集成，支持特化加成（CI/CD/代码审查/安全扫描） |
| lark | `modules/lark/` | 飞书操作→结果 | ✅ 可用 | lark-cli集成，支持特化加成（会议纪要/日报/文档同步） |

**模块使用流程**：1-clarify阶段读`modules/_index.md` → 任务需要某能力 → 路由到对应模块 → 模块按接口规范执行 → 返回结构化结果

**新增模块流程**：在`modules/`下创建模块文件夹 → 写`_module.md`接口规范 → 在`modules/_index.md`注册 → 可用

---

## 自我维护层（skill-forge 内化）

> **入口路由** → `core/skill-forge/_index.md`

skill-forge 元技能内化后专用于云舒系统自身的自我维护、扩展、优化和验收。原 skill-forge 的四组件（build/maintenance/recovery/review）已适配云舒五层架构，使用语义命名替代编号目录。

| 流程 | mode | 协议路径 | 职责 |
|------|------|---------|------|
| 构建/扩展 | build | `core/skill-forge/build.md` | 新建/重构/扩展云舒组件 |
| 维护/巡检 | maintain | `core/skill-forge/maintain.md` | 结构收口、引用检查、术语清理 |
| 修复/自愈 | recover | `core/skill-forge/recover.md` | 修复断链、漂移、失效、冲突 |
| 验收/发布 | review | `core/skill-forge/review.md` | [AR]验收、版本发布 |

**触发关键词**：云舒维护、云舒扩展、云舒优化、云舒自愈、云舒验收、新建云舒模块、重构云舒

**核心适配**：L0-L3技能层级→云舒五层架构；Layer A/B分离→功能层vs验证约束层；独立验收清单→[AR]对抗式审查；无状态巡检→.yunshu/状态留底+[CP]检查点

**原则与边界** → `core/skill-forge/principles.md`

---

## spec文档链读写规则

**铁律：写了不读等于没写，读了不写等于没读。**

| 操作 | 何时做 | 文件 | 读写 |
|------|--------|------|------|
| 写spec-0.md | 阶段1完成后 | `.yunshu/spec-0.md` | 写 |
| 读spec-0.md | 每轮阶段2开始时 | `.yunshu/spec-0.md` | 读 |
| 写round-N-plan.md | 每轮阶段2完成后 | `.yunshu/round-N-plan.md` | 写 |
| 读round-N-plan.md | 每轮阶段3执行时 | `.yunshu/round-N-plan.md` | 读 |
| 写round-N-actual.md | 每轮阶段4完成后 | `.yunshu/round-N-actual.md` | 写 |
| 读round-N-actual.md | 下一轮阶段2开始时 | `.yunshu/round-N-actual.md` | 读 |
| 更新spec-0.md进度 | 每轮阶段4完成后 | `.yunshu/spec-0.md` | 读+写 |
| 更新占位符注册表 | 每轮阶段4完成后 | `.yunshu/spec-0.md`中的注册表 | 读+写 |

### 占位符注册表机制

在spec-0.md中维护一个占位符注册表：
```markdown
## 占位符注册表
| ID | 位置 | 描述 | 计划实现轮次 | 状态 |
|----|------|------|------------|------|
| PH-001 | src/auth.ts:45 | login函数只返回mock token | 第3轮 | pending |
```

规则：每轮round-N-actual.md必须更新此注册表；DoD检查时所有pending必须变成done；占位符是显式管理策略。

---

## 路径锚定规则（元优化 2026-08-07）

> **问题背景**：AI大模型在不同会话中可能将`.yunshu/`、`记忆/`创建到不同位置（临时目录、主目录等），导致文件位置不固定、丢失或Hook校验失败。

### 锚定机制

| 组件 | 文件/位置 | 职责 |
|------|----------|------|
| 锚定文件 | `.trae/yunshu-path-anchor.env` | 项目根绝对路径的唯⼀真相源 |
| 路径解析 | `Get-YunshuHookPaths()` | Priority 0读锚定文件→降级到cwd/env/installRoot |
| 路径自愈 | `Repair-YunshuPaths()` | session-start时检测错误位置→自动迁移到锚定位置 |
| 路径注入 | `session-start.ps1` | 向AI上下文注入绝对路径（PROJECT_ROOT/.yunshu/记忆/） |
| 路径保护 | `hard-gate-validator.ps1` | 锚定文件加入受保护文件列表 |

### 锚定文件格式

```env
YUNSHU_PROJECT_ROOT=<绝对路径>
YUNSHU_DIR=<绝对路径>\.yunshu
MEMORY_DIR=<绝对路径>\记忆
```

### AI行为规则

1. **读取注入路径**：session-start Hook会在上下文中注入`[Yunshu Path Anchor - MANDATORY]`section，包含绝对路径
2. **使用绝对路径**：调用Write/Read工具时，使用注入的绝对路径，不要自行推导"项目根"
3. **禁止创建错误位置**：不要在`c:\Users\...\.trae-cn\work\`等临时目录创建`.yunshu/`或`记忆/`
4. **自愈信任**：如果session-start报告了路径迁移（PATH REPAIR），说明之前有错误位置已被自动修复

### Hook行为规则

1. **锚定优先**：`Get-YunshuHookPaths`首先读锚定文件，锚定失效时降级并自动重建
2. **每次自愈**：`session-start.ps1`每次触发时调用`Repair-YunshuPaths`，检测临时目录/主目录中的错误位置
3. **阻断引导**：`checkpoint-validator.ps1`阻断时输出锚定的绝对路径，引导AI到正确位置

---

## Maker/Checker分离（硬门禁）

每轮阶段4，执行者写round-N-actual.md初稿后，由验证者（Task工具启动的子Agent，独立上下文）审查。**🛑 硬门禁，不可跳过——round-validator Hook强制阻断。**

验证者身份：**完美主义者审查官**
- "差不多"等于"没做好"
- "简化版"等于"没完成"
- 占位符冒充完成等于欺骗
- 任何一条 done_contract 不满足 → 整个任务不算完成

审查规则（逐条执行，任何一条触发即退回）：
1. 逐条对照 done_contract 的 visual_standard/observable_evidence/anti_placeholder/fp_derivation/ar_review/inv_check/2nd_check
2. 任何一条不满足 → 退回
3. 发现占位符标记为 done → 退回
4. 发现声称完成但无可验证证据 → 退回
5. 发现假动画 → 退回
6. DoD只写"至少N种"不写标准 → 退回
7. 不允许"部分通过"
8. [FP]推导检查：从基本事实推导的，还是套用类比？
9. [AR]对抗式检查：是否真正从对立面视角审查过？
10. [INV]逆向预演检查：是否做了逆向预演？
11. [2nd]二阶追问检查：是否追问了二阶后果？

**自执行保障**：Hook不可靠时，执行者必须用Task工具启动Checker子Agent，审查结果追加到round-N-actual.md，Checker输出"通过"才算完成。禁止跳过、自审、伪造结果。

---

## CHECKPOINT三档

| 档位 | 触发条件 | 格式 |
|------|---------|------|
| 轻量版 | 每完成一个子任务后 | 一行 |
| 标准版 | 每完成一个大阶段后 | 三问+稳定性裕度 |
| 深度版 | 迷失信号触发 / 连续2次"继续" / 方向不一致 | 完整检测 |

**轻量版**：`[CP] 模式:管理者/探索者/消防员 | 沉迷信号:有/无 | 决策:继续/切换/重定义`

**标准版**：
```
[CP]
1. 刚才是哪个部分在主导？匹配任务吗？
2. 沉迷信号：视角收窄？反应性增强？校准失效？角色固化？
3. [FP]生成侧自检 | [2nd]二阶追问自检 | [AR]验证侧自检 | [INV]逆向预演自检
4. 稳定性裕度评估：上下文(≥40%?) / 轮次(≥30%?) / 预算(≥20%?) / Checker退回率(≤30%?)
5. 决策：继续 / 切换 / 重定义 / 自镇定
```

**深度版** → `core/checkpoint.md`

---

## 长任务遵循机制

### Hook强制层

| Hook 事件 | 脚本 | 作用 |
|----------|------|------|
| SessionStart | `session-start.ps1` | 注入系统设定+元行为准则，初始化YUNSHU_ENABLED |
| UserPromptSubmit | `prompt-analyzer.ps1` | 分析复杂度，复杂任务激活协议 |
| Stop | `checkpoint-validator.ps1` | 验证.yunshu/与[CP]检查点 |
| Stop | `round-validator.ps1` | Loop模式验证spec/plan/actual/Checker闭环 |

**Skill与Hook分工**：Skill=建议性（应该做什么）；Hook=强制性（必须这样做）；自执行保障=Hook不可靠时的补充

### 迷失信号自检

主观信号：不知道在做什么模式 | 感觉卡住但不知道为什么 | 输出越来越长但离目标越来越远 | 重复相同分析无新进展

客观信号：输出超500字未触及核心要求 | 连续2段相同分析结构 | 上下文快满了没写round-N-actual.md | 开始搞占位符绕过执行

**触发后**：🛑 立即停止，执行深度版CHECKPOINT，重新读本skill的角色定义和执行协议。

### 失败模式与Fallback

| 触发条件 | 一线修复 | 兜底 |
|---------|---------|------|
| 本轮没有[CP]标签 | 补输出[CP] | 停止，写round-N-actual.md |
| round-N-actual偏离plan | 回读plan对齐 | 基于plan重新生成 |
| 本轮超3任务未收敛 | 立即写round-N-actual.md | 标注"未完全收敛" |
| 连续2次"继续"无切换 | 执行深度版检查 | 强制切换模式 |
| 迷失信号但深度版无法定位 | 重定义问题框架 | 从原始目标重新开始 |
| 简单任务误启用CHECKPOINT | 跳过后续CP，直接输出 | 标注"误启用" |
| 校准失效因缺乏领域知识 | WebSearch补充 | 标注局限，给最优答案 |
| 任务框架本身有误 | 重定义，修正框架 | 下轮基于修正框架 |
| 消防员连续3次修复失败 | 质疑架构，回2-plan | 与用户讨论重构 |
| 管理者过度规划不执行 | 强制进入3-execute | 丢弃计划，直接执行 |
| 探索者无限追问不收敛 | 强制产出任务卡 | 标注"信息不完整" |

---

## 何时启用（分级激活）

> **核心原则**：所有任务都启用云舒系统（用户规则7）。区别只在**激活级别**。

```
任务有明确标准答案且单步可完成？
├─ 是 → L1 轻量（仅[CP]检查点，不强制.yunshu/）
└─ 否 → 需要多轮上下文重置或多文件协作？
        ├─ 是 → L3 Loop（spec-0 + round-N-actual + Checker审查）
        └─ 否 → L2 标准（完整云舒流程：1-clarify→6-evolve）
```

| 级别 | 触发条件 | 要求 | Hook行为 |
|------|---------|------|---------|
| L1 轻量 | 单步简单任务、有标准答案、纯信息检索 | 仅[CP]检查点 | checkpoint-validator只查[CP] |
| L2 标准 | 多步骤任务、需要认知模式切换 | 完整云舒流程 + .yunshu/ | 查[CP]+.yunshu/ |
| L3 Loop | 10+文件、多系统组件、资产生成、200K上下文不够 | Loop八阶段 + Checker审查 | 全查 |

**升级规则**：L1执行中发现任务变复杂 → 主动升级到L2（加载完整上下文 + 写.yunshu/）。升级时必须更新`.trae/yunshu-state.env`中的`YUNSHU_LEVEL`。

**反模式**：以"简单任务"为借口完全不用云舒系统 → 违反用户规则7。至少用L1。

> **反模式黑名单27条** → `core/anti-patterns.md`

---

## 关键规则复述

> **重锚**：利用近因效应确保关键规则在长文档末尾仍被注意。

1. `[CP]`检查点不可跳过——每阶段后必须输出
2. Maker/Checker分离是硬门禁——Checker子Agent审查通过才可进入下一轮
3. 每轮最多3个任务——超过立即结束本轮
4. spec文档链必须实际读写——写了不读等于没写。**前提：1-clarify第一步必须创建`.yunshu/`目录**
5. 领域模板必须加载——1-clarify读`domain-templates/_index.md`
6. 预演通过才能执行——2.5-rehearse审查者通过才进入3-execute
7. 第一性原理贯穿生成侧——[FP]打断类比推理，从基本事实重推（延伸：[2nd]二阶追问）
8. 对抗式审查贯穿验证侧——[AR]多Agent并发，攻击者视角，入口到崩溃（延伸：[INV]逆向预演）
9. `.yunshu/`目录必须先创建——1-clarify第一步用Write工具创建
10. 记忆文件夹必须先读取——会话开始第一步读`记忆/`三文档
11. 分级激活L1/L2/L3——所有任务都启用，区别在级别。禁止以"简单任务"为借口完全不用
12. 路径锚定不可违背——`.yunshu/`和`记忆/`位置由锚定文件决定，使用session-start注入的绝对路径，禁止在临时目录创建

> prompt模板：`core/system.md`（系统设定）、`core/checkpoint.md`（CHECKPOINT三档）、`core/spec-templates.md`（spec模板）、`core/workflow-evolution.md`（工作流进化）、`core/rehearsal.md`（预演协议）
> 反模式黑名单：`core/anti-patterns.md`
