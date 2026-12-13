<!-- yunshu-summary:a7c856a2c1a480b514be212de3c4fd16ee820160c8872a9229e02575d686a41a -->
名称的唯一来源是 scripts/naming.py，本文是它的说明。先按名字找到那一件事，再决定读什么。

- 任务、三类入口、角色、编号都有固定写法；看到名字就知道该去哪读，不必先扫全目录。
- 开工先看概览，明细按需读；整理先写恢复清单，--apply 才移动。
- 已引用或无法核对的资料留在原位；只整理确认可移动的普通文件，不删除、不改名。
<!-- /yunshu-summary -->
<!-- yunshu-naming:4e6241465fdf52f82e25bcb121e45eae533992fc26f5931b1f6b6f54a43014c8 -->
# 统一命名与整理

一个名字只指一件事，一件事只有一个名字（工程控制论 §20.1 的信号—消息单值对应）。名称写在 [scripts/naming.py](../scripts/naming.py)，命令、状态机与文档都读它；本文是同一份契约的说明。上方签名与代码不一致时，`validate_skill.py` 报错。

## 契约

| 对象 | 地址 | 规则 |
| --- | --- | --- |
| 项目 | 绝对 root ＋ project ID | 小写 kebab-case，同一项目稳定；不用目录名或任务 ID 顶替 |
| 任务 | `.yunshu/tasks/<任务ID>/` | ASCII 字母数字点下划线连字符，1–80；新任务用 `YYYYMMDDTHHMMSSZ-UUID` |
| 快照 | `000000-<64位哈希>.json` | 不可变；完整链是唯一进度依据 |
| 三类入口 | `.yunshu/计划完成/索引.md`、`待完成`、`已完成` | 由 `task prepare` 从快照重建，可重新生成 |
| 长期约定 | `.yunshu/project/` | 为什么存在、怎样算足够好、不能牺牲什么；只索引知识正文 |
| 产物回执 | `.yunshu/artifact-pipelines/` | 按项目清单保存增量运行所需的输入、依赖与输出指纹 |
| 项目特有经验 | `.yunshu/learning/` | 只在库不可写时使用，注明待合并 |
| 残件 | `.yunshu/待核对/<批次>/files/` | 新批次为 UTC 时间加 UUID；manifest 先写，旧批次仍可还原 |
| 知识角色 | `{role,path}` | 小写英文数字连字符，1–40，同项目唯一；见下表 |
| 需求／功能 | `REQ-001`、`FEAT-001` | 沿用已有编号；重排不改号 |
| 证据 | 项目内相对路径 ＋ sha256 | 版本绑定；哈希只证明内容未变 |
| 证据种类 | `claims`、`reading`、`visual`、`discovery` | 按任务声明，声明后不能在同一任务里删减 |

常用 role：`overview`（项目说明）、`plan`（现有计划）、`handbook`（操作正文）、`feature-index`（功能定位）、`verification`（验证入口）。有真实文件才登记，不要求凑齐，同一文件可承担多角色。

## 快照自足与交接票据

一个快照必须能单独交给没有记忆的执行者。为此每份快照带三样东西：

| 字段 | 含义 |
| --- | --- |
| `resume_digest` | 交接票据：对"续做者需要的那部分状态"取摘要，替代整份历史 |
| `state_complete` | 本阶段该带的信息是否齐备 |
| `state_gaps` | 缺哪一项、为什么缺（如"不知道允许做到哪一步"） |

续做者需要的那部分状态（`RESUME_FIELDS`）固定为：`task`、`root`、`project`、`domains`、`goal`、`acceptance`、`phase`、`next_action`、`authorization`、`blockers`、`rejected`、`artifacts`、`verification`、`acceptance_met`、`evidence_required`、`discovery_stage`。其余内容属于历史，不属于交接单。

阶段自足要求：`queued` 无额外要求；`frame`／`plan`／`execute` 要目标、验收、下一步与授权；`verify` 另要验证记录；`deliver` 另要产物；`done` 要验收完成与验证；`blocked` 要下一步与阻碍。缺口只报告不拦截——每个项目的合格线由项目自己定；但缺了哪项必须写清，续做者才知道要先补什么。

`task recover` 返回票据；续做后第一次 `task checkpoint` 把它作为 `resumed_from` 提交。票据不匹配说明这次续做依据的不是签发出去的那份状态，须重新 recover。`task replay` 可随时重算票据并列出缺口，`--expect` 用于硬校验。

## 阶段与三类入口

| 阶段 | 归入 | 含义 |
| --- | --- | --- |
| `queued` | 计划完成 | 已记下、尚未开工 |
| `frame` `plan` `execute` `verify` `deliver` | 待完成 | 已开始，仍需继续 |
| `blocked` | 待完成 | 受阻等待，等待解决不是完成 |
| `done` | 已完成 | 本轮验收齐备；成果仍在原位置 |

聊天结束、页面关闭、工具断开都不改变阶段。下一轮目标从计划完成里挑；同一目标沿用原任务 ID。

## 开工与按需读取

1. `start --root PROJECT ...` 只读返回流程、偏好、经验与 `task_board` 概览。
2. 概览不足时用 `task board --root PROJECT` 只读查看明细，避免重复读取。
3. `task tidy --root PROJECT` 重建三类索引并列出残件；只有需要移动时再加 `--apply`。

完成关键增量后按状态协议写快照；`init`／`checkpoint` 会自动同步索引。只读审查不落盘。

## 残件治理

- 检查与整理都**不删除、不改名、不搬动被引用的资料**。
- `--apply` 只移动状态层根目录下、没有被任何快照或项目约定引用的普通文件；已被引用的进 `kept` 并保留原位置。
- 搬动前先写 `<批次>/manifest.json`，列出全部计划路径与 sha256；原件放 `files/`，避免清单重名。失败返回清单地址，`--restore` 可处理已搬、未搬和中断项；原位置被占或内容已变时拒绝。
- 解析 JSON 中的真实引用；超限、损坏或无法读取时保留文件并报告。移动和还原共用项目锁，校验所属项目与批次，拒绝越界、链接和覆盖。文件系统不支持安全移动时保留原件，不强行降级。
- 旧任务 ID 只标为 `legacy`，不重命名：快照绑定原目录，改名会让历史链失效。
- 任务目录里的临时请求文件列为 `task_residue`；完成一轮后归入待核对，或在交接里说明保留原因。

## 命令

```text
python -X utf8 scripts/yunshu.py naming --root PROJECT
python -X utf8 scripts/yunshu.py task board --root PROJECT --project PROJECT_ID
python -X utf8 scripts/yunshu.py task tidy --root PROJECT [--apply] [--restore .yunshu/待核对/批次/manifest.json]
```

`naming` 不带 `--root` 时只打印契约；带 `--root` 时附一次只读检查，按 `blocking`／`advisory` 分开计数。`task board` 的 `residue` 与 `housekeeping` 字段说明本轮是否需要整理。

## 依据与不做的事

- 依据：单值对应（§20.1）；测量结构不匹配时改变测量方案，而不是重复采样（§4.10）；冗余只在 n 足够大时可靠，且同源材料不算独立证据（§19）。
- 不采用：批量重命名历史文件、全局项目台账、按修改时间推断完成、为迁移重算旧快照哈希、把未验证的判断写成通过。
