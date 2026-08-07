# 记忆层规范（Phase 4）

**ID**: memory-layer  
**Layer**: L3 记忆层  
**用途**: 定义云舒系统的跨会话记忆架构——spec 链升级 + knowledge-base/ 知识库  
**版本**: V1.0（2026-07-06，Phase 4：记忆层升级）  
**依赖**: .yunshu/ 目录、SKILL.md（spec-0 模板）、manager.md（6-evolve 工作流进化）

---

## section1: 设计原则

### 1.1 记忆层定位

记忆层是真 Loop 四层架构的 **L3 层**，位于连接器层（L2）之上、Worktree层（L4）之下。

```
L1 触发器层（已完成）：Schedule 定时触发
    ↓ 触发
L2 连接器层（已完成）：gh-cli / lark-cli / WebSearch
    ↓ 读写
L3 记忆层（本阶段）：spec 链 + knowledge-base/ + 工作流进化  ← 本阶段交付
    ↓ 隔离
L4 Worktree层（Phase 5）：多会话并行 + 隔离工作区
```

### 1.2 设计目标

1. **跨会话连续性**：会话中断后，下次会话能恢复完整上下文
2. **知识沉淀**：把一次性的解决方案沉淀为可复用知识
3. **避免重复探索**：相似任务复用已有知识，不再从零开始
4. **spec 链可追溯**：每个 round-N-actual 都能追溯到 spec-0
5. **分级存储**：短期（.yunshu/）→ 长期（knowledge-base/）→ 永久（记忆文档）

### 1.3 不做的事（明确排除）

- ❌ 不替代项目根目录的"记忆/"文件夹（那是爸爸与云舒的对话记忆）
- ❌ 不实现向量数据库/语义检索（保持文件级，简单可控）
- ❌ 不修改既有 spec-0 / round-N-actual 模板（只增不删）

---

## section2: 三层记忆架构

### 2.1 记忆分级总览

```
┌──────────────────────────────────────────────────────────┐
│ 爸爸与云舒的对话记忆（项目根目录"记忆/"文件夹）            │
│ ├── 短期记忆.md（20条上限，对话级）                       │
│ ├── 长期记忆.md（20条上限，错误+重复要求）                │
│ └── 永久记忆.md（无上限，永久规则）                       │
└──────────────────────────────────────────────────────────┘
                        ↓ 不同维度
┌──────────────────────────────────────────────────────────┐
│ 云舒系统任务记忆（.yunshu/ 目录，单项目级）                │
│ ├── spec-0.md（项目总规划+DoD）                           │
│ ├── round-N-plan.md（单轮规划）                           │
│ ├── round-N-actual.md（单轮实际+交接）                    │
│ ├── rehearsal-N.md（预演文档）                            │
│ ├── context-ledger.md（上下文账本）                       │
│ ├── pending-gate.md（硬门禁待确认）                       │
│ ├── checkpoint.json（恢复点）                             │
│ ├── connector-log.jsonl（连接器调用日志）                 │
│ └── last-poll-timestamp.json（轮询时间戳）                │
└──────────────────────────────────────────────────────────┘
                        ↓ 沉淀
┌──────────────────────────────────────────────────────────┐
│ 云舒系统知识库（.yunshu/knowledge-base/ 目录，跨项目复用） │
│ ├── _index.md（知识索引）                                 │
│ ├── patterns/（解决方案模式）                             │
│ │   ├── powershell-encoding-trap.md                      │
│ │   ├── lark-cross-tenant-issue.md                       │
│ │   └── ...                                              │
│ ├── workflows/（工作流技能，6-evolve 产出）               │
│ │   ├── _index.md                                        │
│ │   ├── real-loop-upgrade.md                             │
│ │   └── ...                                              │
│ └── adr/（架构决策记录）                                  │
│     ├── 0001-real-loop-four-layer.md                     │
│     └── ...                                              │
└──────────────────────────────────────────────────────────┘
```

### 2.2 三层记忆的职责区分

| 层 | 位置 | 用途 | 生命周期 | 写入触发 |
|----|------|------|---------|---------|
| 对话记忆 | `记忆/*.md` | 爸爸与云舒的对话历史 | 跨对话（短期20条/长期20条/永久无上限）| 每次对话结束 |
| 任务记忆 | `.yunshu/*.md` | 单项目执行过程 | 单项目生命周期 | Loop 各阶段 |
| 知识库 | `.yunshu/knowledge-base/**` | 跨项目可复用知识 | 长期（手动清理） | 6-evolve 阶段 |

### 2.3 记忆流转规则

```
对话记忆（爸爸意图）
    │
    ▼ 触发任务
任务记忆（.yunshu/，spec-0/round-N-actual）
    │
    ▼ 6-evolve 阶段提取可复用部分
知识库（.yunshu/knowledge-base/）
    │
    ▼ 下次相似任务启动时
读取知识库（1-clarify 阶段，关键词匹配）
    │
    ▼ 复用
新任务的任务记忆
```

---

## section3: spec 链升级

### 3.1 spec 链当前状态

| 文档 | 当前状态 | Phase 4 升级 |
|------|---------|------------|
| spec-0.md | v2.0（规格+计划+验收三属性） | 增加"知识库引用"字段 |
| round-N-plan.md | 5字段（目标/任务/占位符/排除/完成标准） | 增加"复用知识"字段 |
| round-N-actual.md | 6字段（实际做了什么/文件/完成/占位符/问题/下轮） | 增加"产出知识"字段 |
| rehearsal-N.md | 逐任务预演步骤 | 不变 |
| context-ledger.md | 上下文账本 | 不变 |

### 3.2 spec-0.md 新增字段

```markdown
## 知识库引用（Phase 4 新增）

### 复用的知识
- `.yunshu/knowledge-base/powershell-encoding-trap.md`（PowerShell 编码陷阱）
- `.yunshu/knowledge-base/workflows/real-loop-upgrade.md`（真 Loop 升级工作流）

### 将产出的知识
- 预期产出：`<知识标题>`
- 写入路径：`.yunshu/knowledge-base/<category>/<slug>.md`
- 触发条件：本 spec 完成交付时
```

### 3.3 round-N-plan.md 新增字段

```markdown
## 复用知识（Phase 4 新增）

本轮执行复用的知识库条目：
- `<知识路径>`：用于 `<具体场景>`

### 不复用的原因（如有）
- `<知识路径>` 不适用，因为 `<原因>`
```

### 3.4 round-N-actual.md 新增字段

```markdown
## 产出知识（Phase 4 新增）

本轮执行产出可复用知识：
- 标题：`<知识标题>`
- 路径：`.yunshu/knowledge-base/<category>/<slug>.md`
- 摘要：`<一句话摘要>`
- 触发条件：6-evolve 阶段提取

### 未产出知识（如有）
- 本轮无新知识产出（执行过程未发现可复用模式）
```

### 3.5 spec 链读写硬规则

继承 SKILL.md 规则 4：**spec 文档链必须实际读写**，写了不读等于没写，读了不写等于没读。

Phase 4 新增强化：
- 1-clarify 阶段**必须**读取 `knowledge-base/_index.md`（如有）
- 6-evolve 阶段**必须**评估是否产出新知识，写入 `knowledge-base/`
- round-N-actual.md **必须**填写"产出知识"字段（即使为"未产出"）

---

## section4: knowledge-base/ 目录结构

### 4.1 目录组织

```
.yunshu/knowledge-base/
├── _index.md              # 知识索引（必读，1-clarify 阶段）
├── patterns/              # 解决方案模式
│   ├── powershell-encoding-trap.md
│   ├── lark-cross-tenant-issue.md
│   ├── cdp-automation-guide.md
│   └── ...
├── workflows/             # 工作流技能（6-evolve 产出）
│   ├── _index.md
│   ├── real-loop-upgrade.md
│   ├── real-loop-upgrade-phase2.md
│   └── ...
└── adr/                   # 架构决策记录
    ├── 0001-real-loop-four-layer.md
    ├── 0002-hard-gate-validator.md
    └── ...
```

### 4.2 _index.md 格式

```markdown
# 云舒系统知识库索引

> 1-clarify 阶段必读，关键词匹配后加载具体知识

## 解决方案模式（patterns/）

| 文件 | 关键词 | 摘要 | 创建日期 |
|------|--------|------|---------|
| powershell-encoding-trap.md | powershell, 编码, 中文, BOM | PowerShell 5.x 含中文 .ps1 必须 UTF-8 with BOM | 2026-07-06 |
| lark-cross-tenant-issue.md | lark, 飞书, bot, 跨租户, 232010 | 飞书应用租户与群租户不一致导致 bot 无法入群 | 2026-07-06 |

## 工作流技能（workflows/）

| 文件 | 关键词 | 摘要 | 创建日期 |
|------|--------|------|---------|
| real-loop-upgrade.md | 真 loop, 升级, schedule | 真 Loop 升级第一阶段工作流 | 2026-07-06 |

## 架构决策记录（adr/）

| 文件 | 决策 | 日期 |
|------|------|------|
| 0001-real-loop-four-layer.md | 真 Loop 四层架构 | 2026-07-06 |
```

### 4.3 单个知识文件模板（patterns/）

```markdown
# <知识标题>

**关键词**: <逗号分隔的关键词>
**创建日期**: YYYY-MM-DD
**来源**: <项目名/阶段/轮次>
**复用次数**: N

---

## 问题描述

<什么场景下会遇到这个问题>

## 根本原因

<问题的根本原因分析>

## 解决方案

<具体解决方案，含代码示例>

## 验证方法

<如何验证解决方案有效>

## 相关知识

- <其他知识文件路径>
```

### 4.4 单个 ADR 模板（adr/）

```markdown
# ADR-XXXX: <决策标题>

**状态**: Accepted（已接受）/ Superseded（被替代）
**日期**: YYYY-MM-DD
**决策者**: 爸爸 + 云舒

---

## 背景

<为什么需要这个决策>

## 决策

<具体决策内容>

## 替代方案

<考虑过但未采用的方案>

## 后果

### 正面后果
- <优点>

### 负面后果
- <缺点/限制>

## 相关 ADR

- <其他 ADR 编号>
```

---

## section5: 知识库读写流程

### 5.1 写入流程（6-evolve 阶段）

```
6-evolve 阶段触发
    │
    ▼
检查 round-N-actual.md 的"产出知识"字段
    │
    ├─ 未产出 → 跳过知识库写入
    │
    └─ 产出 → 执行知识提取
        │
        ▼
        判断知识类型：
        ├─ 解决方案模式 → patterns/<slug>.md
        ├─ 工作流技能 → workflows/<slug>.md
        └─ 架构决策 → adr/XXXX-<slug>.md
        │
        ▼
        填充模板（4.3/4.4）
        │
        ▼
        更新 _index.md（追加一行）
        │
        ▼
        [CP] 检查点
```

### 5.2 读取流程（1-clarify 阶段）

```
1-clarify 阶段，读取 .yunshu/ 状态后
    │
    ▼
检查 .yunshu/knowledge-base/_index.md 是否存在
    │
    ├─ 不存在 → 跳过知识库读取（首次项目）
    │
    └─ 存在 → 读取 _index.md
        │
        ▼
        关键词匹配：用户意图 vs _index.md 中的关键词列
        │
        ├─ 无匹配 → 跳过具体知识读取
        │
        └─ 有匹配 → 加载匹配的知识文件
            │
            ▼
            在任务卡中引用："复用知识：<文件路径>"
            │
            ▼
            后续 round-N-plan.md 必须填写"复用知识"字段
```

### 5.3 知识库维护

| 操作 | 触发条件 | 执行者 |
|------|---------|--------|
| 新增知识 | 6-evolve 阶段识别可复用模式 | 云舒自动 |
| 更新知识 | 复用时发现知识不完整/有错 | 云舒自动 + 标注"更新日期" |
| 归档知识 | 知识过时（如工具版本升级） | 云舒建议 + 爸爸确认 |
| 清理知识 | 知识库过大（>50条） | 爸爸手动 |

---

## section6: 与现有系统的集成点

### 6.1 与 SKILL.md 的集成

SKILL.md 的 Loop 八阶段流程中，**Phase 4 在三个阶段插入记忆层操作**：

| 阶段 | Phase 4 插入点 | 操作 |
|------|--------------|------|
| 1-clarify | 读取 .yunshu/ 后 | 读取 knowledge-base/_index.md，关键词匹配 |
| 2-plan（轮次规划）| round-N-plan.md | 填写"复用知识"字段 |
| 6-evolve | 工作流进化后 | 评估产出新知识，写入 knowledge-base/ |

### 6.2 与 manager.md 的集成

manager.md 能力4.6（交付归档）的 6-evolve 子流程，Phase 4 扩展为：

```
6-evolve（工作流进化）—— Phase 4 扩展
├─ 捕获执行过程（执行追踪、关键决策、问题与解决方案、洞察、改进笔记）
├─ 生成/进化工作流技能 → .yunshu/workflows/[slug].md
├─ 更新 .yunshu/workflows/_index.md
├─ 【Phase 4 新增】评估产出可复用知识
│   ├─ 检查 round-N-actual.md 的"产出知识"字段
│   ├─ 提取可复用模式 → knowledge-base/patterns/
│   ├─ 提取架构决策 → knowledge-base/adr/
│   └─ 更新 knowledge-base/_index.md
└─ [CP] 检查
```

### 6.3 与 hard-gate-validator.ps1 的集成

记忆层不直接触发硬门禁。但修改 `knowledge-base/` 下文件属于"架构决策"硬门禁范畴（修改架构文件），需人工确认。

**例外**：6-evolve 阶段自动新增知识不算架构决策（属于知识沉淀，不是架构变更）。

---

## section7: 知识库种子内容

### 7.1 Phase 4 启动时初始化的知识

Phase 4 交付时，从已有项目记忆中提取以下知识作为种子：

| 文件 | 来源 | 类型 |
|------|------|------|
| `patterns/powershell-encoding-trap.md` | 永久记忆第9条 + Phase 2 教训 | 解决方案模式 |
| `patterns/lark-cross-tenant-issue.md` | 永久记忆第11条 + Phase 2.5 教训 | 解决方案模式 |
| `patterns/cdp-automation-guide.md` | Phase 2.5 CDP 自动化经验 | 解决方案模式 |
| `workflows/real-loop-upgrade.md` | Phase 1 已有 | 工作流技能 |
| `workflows/real-loop-upgrade-phase2.md` | Phase 2 已有 | 工作流技能 |
| `adr/0001-real-loop-four-layer.md` | 永久记忆第6条 | 架构决策 |
| `adr/0002-hard-gate-validator.md` | Phase 2 决策 | 架构决策 |
| `adr/0003-trae-builtin-notification.md` | Phase 2.5 最终方案 | 架构决策 |

### 7.2 种子内容写入时机

Phase 4 交付时**只创建 _index.md + 模板文件**，具体种子内容在下次 6-evolve 阶段按需提取（避免一次性写太多导致上下文膨胀）。

---

## section8: 已知限制

1. **无语义检索**：知识库匹配靠关键词，不能语义相似度匹配。缓解：_index.md 的关键词列要尽量覆盖同义词
2. **知识库膨胀风险**：长期运行后 knowledge-base/ 可能积累大量文件。缓解：达到50条时提醒爸爸清理
3. **知识质量参差**：自动提取的知识可能不够抽象。缓解：6-evolve 阶段云舒主动评估"是否真的可复用"
4. **跨项目知识库已实现**（Phase 8 升级）：基于 TRAE 全局 memory 目录 `c:\Users\Administrator\.trae-cn\memory\knowledge-base\`，详见 section9
5. **知识库与"记忆/"文件夹的边界**：knowledge-base/ 是任务知识，"记忆/"是对话记忆，两者不混用

---

## section9: 跨项目知识库（Phase 8 升级）

### 9.1 全局知识库定位

Phase 8 在三层记忆架构之上，新增**全局知识库**层：

| 层级 | 位置 | 范围 | 用途 |
|------|------|------|------|
| 对话记忆 | 项目根目录 `记忆/` | 单项目 | 爸爸与云舒的对话历史 |
| 任务记忆 | 项目 `.yunshu/` | 单项目 | 任务执行过程 |
| 项目知识库 | 项目 `.yunshu/knowledge-base/` | 单项目 | 本项目可复用知识 |
| **全局知识库** | `c:\Users\Administrator\.trae-cn\memory\knowledge-base\` | **跨项目** | 通用知识，所有项目共享 |

### 9.2 全局知识库目录结构

```
c:\Users\Administrator\.trae-cn\memory\knowledge-base\
├── _global-index.md              # 全局知识索引（跨项目）
├── patterns/                     # 通用解决方案模式
│   ├── powershell-encoding-trap.md  ← 从项目提升
│   ├── cdp-automation-guide.md      ← 从项目提升
│   └── ...
├── adr/                          # 通用架构决策记录
└── workflows/                    # 通用工作流技能
```

### 9.3 项目→全局 提升流程

```
6-evolve 阶段，识别"可跨项目复用"的知识
    │
    ▼
运行 yunshu-knowledge-sync.ps1 -Action promote -File <项目内文件>
    │
    ▼
脚本复制文件到全局 patterns/ 或 adr/
    │
    ▼
添加"来源项目"字段
    │
    ▼
追加到 _global-index.md
    │
    ▼
[CP] 检查点
```

### 9.4 全局→项目 拉取流程

```
1-clarify 阶段，新项目启动
    │
    ▼
读取全局 _global-index.md
    │
    ▼
关键词匹配：用户意图 vs 全局索引
    │
    ├─ 无匹配 → 跳过
    │
    └─ 有匹配 → 运行 yunshu-knowledge-sync.ps1 -Action pull
        │
        ▼
        复制全局知识到项目 .yunshu/knowledge-base/
        │
        ▼
        追加到项目 _index.md
        │
        ▼
        在任务卡中引用
```

### 9.5 冲突处理

- **同名文件**：项目级优先（项目特化覆盖全局通用）
- **内容冲突**：手动 merge，标注"项目特化版本"
- **全局更新**：全局知识更新后，已拉取的项目不会自动更新（避免破坏项目稳定性），需手动重新拉取

### 9.6 全局知识库维护

- 全局知识库文件数 ≥ 30 时，提醒爸爸清理
- 全局知识每季度 review 一次（爸爸手动触发）
- 过时知识归档到 `patterns/archived/`

### 9.7 全局种子知识（Phase 8 初始化）

| 文件 | 来源项目 | 类型 |
|------|---------|------|
| `patterns/powershell-encoding-trap.md` | 000 agent提升 | 解决方案模式 |
| `patterns/cdp-automation-guide.md` | 000 agent提升 | 解决方案模式 |

> 项目特有的知识（如 `lark-cross-tenant-issue.md` / `gh-cli-install-guide.md` / `git-init-guide.md`）保留在项目知识库，不提升到全局。

---

## 版本记录

- V1.0（2026-07-06）：Phase 4 首版，记忆层规范——三层记忆架构 + spec 链升级 + knowledge-base/ 目录
- V1.1（2026-07-06）：Phase 8 升级，新增 section9 跨项目知识库——基于 TRAE 全局 memory 目录，支持项目↔全局知识同步

---

> 本文档为 Phase 4/8 记忆层规范，与 SKILL.md（集成点）+ manager.md（6-evolve 扩展）+ knowledge-base/_index.md（索引）+ yunshu-knowledge-sync.ps1（同步脚本）配套使用。
