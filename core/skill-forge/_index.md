# skill-forge 内化路由

**ID**: yunshu-skill-forge  
**Layer**: core（核心协议层）  
**触发关键词**: 云舒维护、云舒扩展、云舒优化、云舒自愈、云舒验收、新建云舒模块、重构云舒

---

## 定位

skill-forge 元技能的内化形态。原 skill-forge 面向通用技能的构建/维护/修复/验收，内化后专用于云舒系统自身的自我维护、扩展、优化和验收流程。

**原 skill-forge 架构**：`components/01-build-core/` → `components/02-maintenance-core/` → `components/03-recovery-core/` → `components/04-review-core/`  
**内化后架构**：`core/skill-forge/build.md` → `maintain.md` → `recover.md` → `review.md`（语义命名，适配云舒五层架构）

---

## 入参

| 字段 | 类型 | 说明 |
|------|------|------|
| `intent` | string | 用户原始意图（云舒维护/扩展/自愈/验收） |
| `target_path` | string | 目标文件/目录路径（可选，默认为云舒系统根目录） |
| `context_state` | object | 当前上下文状态 |

## 出参

| 字段 | 类型 | 说明 |
|------|------|------|
| `route_path` | string[] | 协议调用路径 |
| `mode` | string | 执行模式：build / maintain / recover / review |
| `cp_tags` | string[] | [CP]检查点标签序列 |

---

## 路由表

| 用户意图关键词 | mode | 协议路径 | 职责 |
|----------------|------|---------|------|
| "新建云舒模块" / "扩展云舒" / "添加能力" / "重构云舒" | build | `core/skill-forge/build.md` | 新建/重构/扩展云舒组件 |
| "云舒维护" / "巡检云舒" / "清理冗余" / "统一结构" | maintain | `core/skill-forge/maintain.md` | 结构收口、引用检查、术语清理 |
| "云舒自愈" / "修复云舒" / "云舒断链" / "云舒漂移" | recover | `core/skill-forge/recover.md` | 修复断链、漂移、失效、冲突 |
| "云舒验收" / "云舒评测" / "云舒发布" | review | `core/skill-forge/review.md` | [AR]验收、版本发布 |

**路由优先级**：精确匹配 > 模糊匹配。recover > maintain > build > review。

---

## 核心适配映射

| 原 skill-forge 概念 | 云舒内化后对应 |
|---------------------|---------------|
| `components/01-build-core/` | `core/skill-forge/build.md` |
| `components/02-maintenance-core/` | `core/skill-forge/maintain.md` |
| `components/03-recovery-core/` | `core/skill-forge/recover.md` |
| `components/04-review-core/` | `core/skill-forge/review.md` |
| L0-L3 技能层级 | 云舒五层架构（core/roles/loop/modules/infrastructure） |
| Layer A/B 分离 | 云舒功能层 vs 验证约束层（见 `principles.md`） |
| 独立验收清单 | [AR]对抗式审查 + Hook强制验证 |
| 无状态巡检 | .yunshu/ 状态留底 + [CP]检查点 |
| 通用标准骨架 | 云舒五层架构标准骨架（见 `build.md`） |
| guides/ 目录 | `principles.md` 单文件 |
| templates/ 目录 | 需求卡/蓝图模板内嵌在 `build.md` 中 |

---

## 全局约束

1. 所有操作目标限定为云舒系统自身（自指性）
2. 每个阶段后必须输出[CP]检查点
3. 验收使用[AR]对抗式审查，不用独立清单
4. 架构变更触发硬门禁（🛑 暂停等待用户确认）
5. 受保护文件修改需通过 hard-gate-validator
6. 原则与边界 → `core/skill-forge/principles.md`

---

## 调用地址

- 构建/扩展：`core/skill-forge/build.md`
- 维护/巡检：`core/skill-forge/maintain.md`
- 修复/自愈：`core/skill-forge/recover.md`
- 验收/发布：`core/skill-forge/review.md`
- 原则/边界：`core/skill-forge/principles.md`
