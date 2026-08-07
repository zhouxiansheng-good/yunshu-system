# Worktree 层规范（Phase 5）

**ID**: worktree-layer  
**Layer**: L4 Worktree层  
**用途**: 定义云舒系统的多会话并行 + 隔离工作区架构  
**版本**: V1.0（2026-07-06，Phase 5：Worktree 层）  
**依赖**: Git Worktree、TRAE Schedule 工具、spec 链（Phase 4 升级版）

---

## section1: 设计原则

### 1.1 Worktree 层定位

Worktree 层是真 Loop 四层架构的 **L4 层**，位于记忆层（L3）之上，是最高层。

```
L1 触发器层（已完成）：Schedule 定时触发
    ↓ 触发
L2 连接器层（已完成）：gh-cli / lark-cli / WebSearch
    ↓ 读写
L3 记忆层（已完成）：spec 链 + knowledge-base/
    ↓ 隔离
L4 Worktree层（本阶段）：多会话并行 + 隔离工作区  ← 本阶段交付
```

### 1.2 设计目标

1. **多会话并行**：多个 Loop 任务可同时执行，互不干扰
2. **工作区隔离**：每个任务有独立的工作目录（git worktree），文件修改不冲突
3. **状态独立**：每个任务有独立的 .yunshu/ 状态，不会互相覆盖
4. **资源调度**：限制并发数（默认2），避免资源耗尽
5. **结果合并**：任务完成后，工作区变更合并回主分支（受硬门禁保护）

### 1.3 不做的事（明确排除）

- ❌ 不实现真正的进程级并行（TRAE Schedule 触发的会话本身就是并行的）
- ❌ 不修改 hard-gate-validator.ps1 的通知逻辑
- ❌ 不实现跨 worktree 的任务依赖（每个任务独立）

---

## section2: Git Worktree 基础

### 2.1 什么是 Git Worktree

Git Worktree 允许同一个仓库有多个工作目录，每个工作目录可以在不同分支上：

```bash
# 主仓库在 main 分支
e:\traework\000 agent提升\  (main)

# 创建 worktree 在新分支
git worktree add ../yunshu-task-001 -b yunshu/task-001

# 现在有两个工作目录
e:\traework\000 agent提升\          (main)
e:\traework\yunshu-task-001\         (yunshu/task-001)
```

### 2.2 为什么用 Worktree

| 问题 | Worktree 解决方案 |
|------|------------------|
| 多个 Loop 任务修改同一文件冲突 | 每个任务在独立 worktree，互不影响 |
| 任务失败污染主分支 | 任务在 worktree 分支，失败就删除 worktree |
| 任务完成后需合并 | worktree 分支合并到 main（受硬门禁保护） |
| 状态文件（.yunshu/）冲突 | 每个 worktree 有独立 .yunshu/ |

### 2.3 Worktree 与 TRAE Schedule 的关系

```
TRAE Schedule 触发新会话
    │
    ▼
云舒系统启动 → 1-clarify 探测 .yunshu/
    │
    ▼
检查是否有 worktree 任务
    │
    ├─ 有 → 切换到对应 worktree 执行
    │
    └─ 无 → 在主工作区执行（当前模式）
```

---

## section3: Worktree 生命周期

### 3.1 创建 Worktree

```
任务触发（如 #云舒 启动新任务）
    │
    ▼
1-clarify 阶段，云舒判断是否需要 worktree
    │
    ├─ 不需要（简单任务）→ 主工作区执行
    │
    └─ 需要（复杂任务/长任务）→ 创建 worktree
        │
        ▼
        生成 worktree ID：yunshu-task-<timestamp>
        │
        ▼
        git worktree add ../yunshu-task-<timestamp> -b yunshu/task-<timestamp>
        │
        ▼
        复制 .yunshu/ 到新 worktree（初始化状态）
        │
        ▼
        在 worktree 中执行 Loop
```

### 3.2 Worktree 状态注册表

主仓库维护 `.yunshu/worktrees.json` 注册表：

```json
{
  "worktrees": [
    {
      "id": "yunshu-task-20260706-001",
      "branch": "yunshu/task-20260706-001",
      "path": "e:\\traework\\yunshu-task-20260706-001",
      "created_at": "2026-07-06T20:00:00",
      "status": "running",
      "task_summary": "升级连接器层",
      "spec_file": ".yunshu/spec-0.md",
      "current_round": 2,
      "max_rounds": 5
    },
    {
      "id": "yunshu-task-20260706-002",
      "branch": "yunshu/task-20260706-002",
      "path": "e:\\traework\\yunshu-task-20260706-002",
      "created_at": "2026-07-06T21:00:00",
      "status": "pending_merge",
      "task_summary": "记忆层升级",
      "spec_file": ".yunshu/spec-0.md",
      "current_round": 5,
      "max_rounds": 5,
      "pr_url": "https://github.com/.../pull/123"
    }
  ],
  "max_concurrent": 2
}
```

### 3.3 Worktree 状态机

```
created → running → completed → pending_merge → merged → archived
                ↓           ↓            ↓
              failed     cancelled   rejected（硬门禁拒绝合并）
```

| 状态 | 含义 | 进入条件 | 退出条件 |
|------|------|---------|---------|
| created | 已创建未启动 | git worktree add | 启动 Loop |
| running | 正在执行 | Loop 阶段2-6 | DoD 满足 / 失败 |
| completed | 执行完成 | DoD 满足 | 创建 PR |
| pending_merge | 等待合并 | PR 创建 | PR 合并（硬门禁）|
| merged | 已合并 | PR 合并 | 归档 |
| failed | 执行失败 | 3次重试失败 | 用户处理 |
| cancelled | 用户取消 | 用户指令 | 归档 |
| rejected | 合并被拒 | 硬门禁拒绝 | 用户处理 |

### 3.4 销毁 Worktree

```bash
# 任务合并后
git worktree remove ../yunshu-task-001
git branch -d yunshu/task-001

# 任务失败/取消
git worktree remove --force ../yunshu-task-001
git branch -D yunshu/task-001
```

---

## section4: 多会话并行调度

### 4.1 并发控制

- **默认并发数**：2（避免资源耗尽）
- **最大并发数**：5（用户可配置）
- **超限策略**：新任务排队（写入 worktrees.json，状态 created）

### 4.2 任务优先级

| 优先级 | 来源 | 示例 |
|--------|------|------|
| 高 | 用户手动触发 | 爸爸直接发指令 |
| 中 | Schedule 定时触发 | phase2-default 模板 |
| 低 | 排队任务 | worktrees.json 中 status=created 的任务 |

### 4.3 资源冲突处理

| 冲突类型 | 处理策略 |
|---------|---------|
| 修改同一文件 | 后启动的任务等待（pending） |
| 修改不同文件 | 并行执行 |
| 都只读 | 并行执行 |
| .yunshu/ 状态冲突 | 每个 worktree 独立 .yunshu/，无冲突 |

### 4.4 合并策略

```
Worktree A 完成 → 创建 PR A
    │
    ▼
Worktree B 完成 → 创建 PR B
    │
    ▼
PR A 合并（硬门禁确认）→ 主分支更新
    │
    ▼
PR B rebase 到新主分支 → 解决冲突 → 合并
```

**关键**：PR 合并必须经过硬门禁（hard-gate-validator.ps1），即使 worktree 内部已完成。

---

## section5: Worktree 与记忆层的集成

### 5.1 .yunshu/ 目录隔离

每个 worktree 有独立的 `.yunshu/`：

```
e:\traework\000 agent提升\              (main)
└── .yunshu/
    ├── worktrees.json                  # Worktree 注册表（只在 main）
    ├── spec-0.md                       # 主仓库的 spec
    └── knowledge-base/                 # 知识库（共享，只读）

e:\traework\yunshu-task-001\             (worktree)
└── .yunshu/
    ├── spec-0.md                       # 本任务的 spec（独立）
    ├── round-1-plan.md                 # 本任务的轮次规划
    ├── round-1-actual.md               # 本任务的轮次实际
    └── pending-gate.md                 # 本任务的硬门禁状态
```

### 5.2 知识库共享

`.yunshu/knowledge-base/` 在主仓库，worktree 通过相对路径读取（只读）。

**写入规则**：worktree 内不直接写 knowledge-base/，而是在 6-evolve 阶段把知识写入 worktree 自己的 `.yunshu/knowledge-base-staging/`，合并到主分支时统一更新主 knowledge-base/。

### 5.3 跨 Worktree 通信

Worktree 之间**不直接通信**。所有协调通过：
- `worktrees.json` 注册表（状态同步）
- PR 评论（异步沟通）
- 用户介入（同步决策）

---

## section6: 与现有系统的集成点

### 6.1 与 SKILL.md 的集成

SKILL.md 的 Loop 八阶段流程中，**Phase 5 在 1-clarify 阶段插入 worktree 决策**：

```
1-clarify 阶段
├─ 读取 .yunshu/ 状态
├─ 【Phase 5 新增】检查 worktrees.json，判断是否需要 worktree
│   ├─ 简单任务 → 主工作区执行（当前模式）
│   └─ 复杂任务 → 创建 worktree，切换到 worktree 执行
├─ 读取 knowledge-base/_index.md（Phase 4）
├─ 领域模板匹配
├─ 需求澄清
└─ 产出任务卡
```

### 6.2 与 hard-gate-validator.ps1 的集成

Worktree 的 PR 合并仍受 hard-gate-validator.ps1 保护：
- `gh pr merge` 命令触发 PR_MERGE 硬门禁
- pending_merge 状态的 worktree 必须等用户确认才能合并

### 6.3 与 Schedule 工具的集成

每个 worktree 任务可关联一个 Schedule：
- Schedule 触发时，message 中包含 worktree ID
- 云舒启动后读取 worktrees.json，定位到对应 worktree
- 在 worktree 中续跑 Loop

---

## section7: yunshu-worktree.ps1 脚本

### 7.1 命令清单

```powershell
# 创建 worktree
.\yunshu-worktree.ps1 -Action create -TaskSummary "升级连接器层"

# 列出所有 worktree
.\yunshu-worktree.ps1 -Action list

# 查看 worktree 状态
.\yunshu-worktree.ps1 -Action status -Id yunshu-task-001

# 更新 worktree 状态（内部调用）
.\yunshu-worktree.ps1 -Action update -Id yunshu-task-001 -Status running -CurrentRound 2

# 销毁 worktree
.\yunshu-worktree.ps1 -Action destroy -Id yunshu-task-001 -Force
```

### 7.2 状态注册表原子更新

```powershell
# 读取 worktrees.json
$registry = Get-Content $registryPath -Raw | ConvertFrom-Json

# 修改
$registry.worktrees += $newWorktree

# 原子写入：先写 .tmp，再 rename
$tempPath = "$registryPath.tmp"
$registry | ConvertTo-Json -Depth 10 | Set-Content -Path $tempPath -Encoding UTF8
Move-Item -Path $tempPath -Destination $registryPath -Force
```

---

## section8: 已知限制

1. **TRAE Work 不支持多 worktree**：当前 TRAE Work 环境只有一个工作目录，无法在 worktree 间切换。Phase 5 规范定义完整，但实际使用需要 TRAE 升级支持多工作目录
2. **Git Worktree 在 Windows 路径长度问题**：Windows 路径长度限制 260 字符，worktree 路径过长会报错。缓解：worktree 路径用短名（如 `yunshu-task-001`）
3. **并发数限制**：默认2个并发，避免资源耗尽。如需更多并发，用户手动调整 worktrees.json 的 max_concurrent
4. **跨 worktree 任务依赖未实现**：每个 worktree 任务独立，不能声明"任务B 依赖任务A 的输出"。缓解：用户手动协调
5. **worktrees.json 并发写入风险**：多个 worktree 同时更新注册表可能冲突。缓解：原子写入（.tmp + rename）+ 文件锁（如需）
6. **知识库 staging 合并复杂**：worktree 的 knowledge-base-staging/ 合并到主 knowledge-base/ 需要人工处理冲突。缓解：6-evolve 阶段统一处理

---

## section9: 未来演进

### 9.1 Phase 5 完成后

- 等 TRAE 升级支持多工作目录
- 实测 git worktree 在 TRAE Work 环境的可用性
- 收集实际使用反馈，优化并发控制策略

### 9.2 长期演进

- 实现跨 worktree 任务依赖（DAG 调度）
- 实现 worktree 自动清理（超时未活动自动归档）
- 实现 worktree 监控面板（dashboard）

---

## 版本记录

- V1.0（2026-07-06）：Phase 5 首版，Worktree 层规范——生命周期 + 多会话并行 + 与记忆层集成

---

> 本文档为 Phase 5 Worktree 层规范，与 yunshu-worktree.ps1（实现）+ SKILL.md（集成点）+ worktrees.json（状态注册表）配套使用。
