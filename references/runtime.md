<!-- yunshu-summary:c6b0aac17bd3e94b1da657cae22ed6ce1309b8d100f4e788d0821ea8d5930c12 -->
云舒本地命令的查询手册。需要哪个动作，就用 guide 读取对应章节。

- 任务记录负责接续与验收，计划和三类目录仍以原快照为准；名称按 naming.md 的契约读写。
- 项目约定保存长期方向，经验库保存经过核对的可复用做法。
- 写入核对父快照或原文件版本；只读命令不建档，操作文本不会被当成命令自动执行。
<!-- /yunshu-summary -->
# 本地运行工具

[自主项目交付](project-delivery.md)使用 delivery 命令。普通任务的 blockers 在省略时沿用，已解决后传入空数组。

入口：[scripts/yunshu.py](../scripts/yunshu.py)。Python 3.10+，仅标准库。核心本地运行，不启动浏览器或在后台执行项目；显式启用 [Hindsight](hindsight.md) 后 start/learn recall 可请求网络，memory doctor/sync 为显式接口。AI 负责提炼内容、判断适用性、运行真实验证；脚本负责持久化和机械检查，不读取聊天历史，不执行卡片中的命令。

以下命令在技能根运行。`PROJECT`、`LIBRARY`、`INPUT` 是需替换的参数示意，不是目录名：PROJECT 是实际业务项目绝对路径，LIBRARY 是实际经验库绝对路径，INPUT 是本次生成的 UTF-8 JSON 文件。路径有空格时加引号。不要使用 eval 或字符串拼接执行用户内容。Windows 使用 `python -X utf8` 保证中文输出可读。

## 精简启动与共享库

Codex 日常入口是 [boot](mcp-runtime.md)。本地等价调用为 `start --brief --root PROJECT --project ID --query "本次要求"`。接续加 `--task TASK --mode recover`，必要时加 `--detail`。这一视图只读、离线，按当前任务取用偏好、项目级试用与能力。相同项目里的多个目标各自保留。用户要查看已记下的误解时，给 start --brief 加 --review-corrections，参看[项目纠正记录](mcp-runtime.md#查当前理解和复盘纠正)。查结论受影响范围时给 start --brief 加 --recheck PATH，详见[主动自查](self-check.md)。完整旧版接口如下。

命令见 [命令速查](#命令速查自动生成)。

一次读取库，返回选中流程的概览、全部适用有效偏好和匹配的有效经验。没有概览时返回去掉摘要和节点标记块的正文。偏好不依赖触发词，经验默认最多五条，可用 `--limit` 调整。排序稳定，不含时间戳、来源历史或全库。mode 可选 execute/review/skill-authoring/recover，由模型按任务选择。需要核对细则时，按 `workflow.path` 读原文或用 `node --root PROJECT --task TASK_ID --level detail` 展开原任务当前节点。

start、node、learn recall 和 evidence check 只读，不创建目录、状态或经验卡；只读审查也能使用。写入发生于 task init/checkpoint、显式恢复分叉、learn capture/reuse/promote/deprecate 及 evidence begin/capture。严格禁止文件修改的任务不调用写入命令。

Hindsight 启用后，start/learn recall 会把任务查询发给配置的服务，但仍不写本地文件，也不隐含 retain。要求离线或不能外发查询时加 `--offline`。语义结果只补充候选 ID，本地重新核对成熟度、范围、排除、版本和冲突；不采纳远端改写的正文。memory sync 默认只预览，`--apply` 才修改远端索引及本地同步清单；见 [接入与故障处理](hindsight.md)。

`--max-chars` 默认 16000，计算最终 JSON 及末尾换行的 Unicode 字符数，不等于模型 token。经验整条省略并计入 omitted_experience；流程、偏好、例外、冲突放不下时退出码 2，提示所需预算。不裁断规则。省略过多时收窄查询或提高预算，不能以省略结果代替完整冲突检查。

所有 learn/start 命令的 `--library` 都可省略。解析顺序：显式参数 > `YUNSHU_LIBRARY` > `~/.yunshu/config.json` 的 library > 技能目录/library。配置示意：

```json
{"library":"/absolute/path/to/shared/library"}
```

环境变量和用户配置指定的目录必须已有 library.json；路径失效明确报错。显式 --library 仍可创建新的隔离库。用户配置留在本机，不打包进共享技能。更新安装代码不得覆盖运行中的经验库；包内 library 仅在无配置时作初始库，不反向替换已积累经验。

## 按需读取流程节点

`node --root PROJECT --task TASK_ID --level overview` 读取原任务当前阶段的重点、完成条件、已保存进度与下一步。不带 task 时定位到开工节点，或用 `--node` 查指定节点。选择节点只读，不修改当前阶段或完成状态。

`--level node` 给出重点、需要、执行、产出、完成；`--level detail` 返回该节点的原规则。`contract_available=false` 时用 detail 或直接读 `source`，不把空字段当作无要求。`parent` 对应原快照，`next_action` 来自当前任务记录，`node_action` 是所读节点的做法。

`node` 可返回证据漂移诊断，但不构成正式接续。开工前按需用 `task recover` 校验完整历史和当前证据，实际工作后用 `task checkpoint` 记录。父版本过期则重读核对，不盲重试。

## 统一地址与状态语义

统一可定位的身份、证据与解释口径；项目各自定义目标和合格线。名称的唯一来源是 [scripts/naming.py](../scripts/naming.py)，说明与契约签名见 [统一命名与整理](naming.md)。沿用已有目录、中文业务文件名与 ID，不批量重命名，不另建全局项目台账。

| 对象 | 地址 / 含义 |
| --- | --- |
| 项目 | 绝对 root + 稳定 project ID；新 ID 推荐小写 kebab-case，旧 ASCII ID 兼容 |
| 长期约定 | `.yunshu/project/` 不可变链；purpose/constraints/knowledge 的事实源 |
| 任务 | root + task ID；旧 ID 沿用，新任务可用 UTC 时间＋UUID，标题不充当身份 |
| 文件入口 | project.knowledge 中 `{role,path}`；path 为真实相对路径，role 不随标题改名 |
| 需求/功能 | 沿用已有 ID；缺失才选 REQ-001 / FEAT-001 等项目内编号，重排不改编号 |
| 证据版本 | 相对路径＋sha256；检查内容漂移，不能证明业务正确或环境未变 |

常用 role：overview（项目说明）、plan（现有计划）、handbook（操作正文）、feature-index（功能定位）、verification（现有验证入口）。有真实文件才登记；可自定义小写英文/数字、连字符角色，1–40字符且唯一。不要求凑齐；同文件可承担多角色。旧 knowledge 字符串兼容，更新未提交该字段时保留原哈希。

命令见 [命令速查](#命令速查自动生成)。

locate 只检查所选入口；found=false 表示未登记，stale 表示内容变化，unavailable 表示缺失或路径无效，均不能当当前通过。它不猜文件位置。task list 只读每个任务头部，按 ID 排序，可按 project/phase 筛选；返回 next_offset 和逐任务 errors，不按修改时间挑赢家。head_only 不代表父链或产物已验证。start --root --mode recover 附前五个候选，更多用 list；目标不能区分时才询问。

inspect 校验完整父链，返回 state/next_action/rejected 和发现的全部漂移；历史快照可诊断但不是恢复成功。inspection.state_changes 表示读取期间状态链或锁变化，此时 is_head=false，必须重新读取；文件读取期间变化也保留在 issues。recover 保持严格：链损坏、锁定或当前产物漂移仍拒绝。核对变化并重测后才显式 checkpoint，不自动重算并认可旧证据。只读命令不修索引、不创建状态；没有常驻缓存，每次重新核对。单次复用摘要并检测常规并发文件变化，不能提供事务文件系统或抵御刻意伪造元数据。

状态不能合成健康分：focus 是项目重心；phase 是本次进度；observation.status 是带条件的能力判断，effective_status=stale 是派生漂移；经验 candidate/active/deprecated 是规则生命周期。任务 done 不自动升级项目或关闭 intervention。验收字符串仍须原文匹配；可在新验收前置需求 ID，不能据 ID 偷改含义。测量沿用 [测量协议](../workflows/optimize.md)。

## 命令速查（自动生成）

本节由 argparse 重新生成，`validate_skill.py` 核对一致性；文档里出现的命令也必须真实存在。完整字段与用法见各命令 `--help`。

<!-- yunshu-cli:begin -->
本次可用命令，由 argparse 生成，勿手改：

```text
python -X utf8 scripts/yunshu.py artifact --help
python -X utf8 scripts/yunshu.py assets --help
python -X utf8 scripts/yunshu.py delivery --root ROOT [--project PROJECT] [--task TASK] [--parent PARENT] [--goal GOAL] [--request REQUEST] [--owner OWNER] [--input INPUT]
python -X utf8 scripts/yunshu.py evidence --help
python -X utf8 scripts/yunshu.py external --help
python -X utf8 scripts/yunshu.py guide TOPIC
python -X utf8 scripts/yunshu.py learn --help
python -X utf8 scripts/yunshu.py memory --help
python -X utf8 scripts/yunshu.py naming [--root ROOT]
python -X utf8 scripts/yunshu.py node --root ROOT [--task TASK] [--node NODE] [--level LEVEL]
python -X utf8 scripts/yunshu.py project --help
python -X utf8 scripts/yunshu.py start [--mode MODE] [--library LIBRARY] [--brief] [--task TASK] [--review-corrections] [--recheck RECHECK] [--detail] --project PROJECT [--root ROOT] [--domain DOMAIN] --query QUERY [--limit LIMIT] [--max-chars MAX_CHARS] [--memory-config MEMORY_CONFIG] [--offline] [--external-limit EXTERNAL_LIMIT] [--trial-limit TRIAL_LIMIT]
python -X utf8 scripts/yunshu.py task --help
```

<!-- yunshu-cli:end -->

## 统一命名与整理

名称、目录与角色按 [命名契约](naming.md) 读写；契约以 `scripts/naming.py` 为准，文档签名不一致时 `validate_skill.py` 报错。检验只读，整理只在显式 `--apply` 时移动，且不删除、不改名、不搬动被引用的资料。

```text
python -X utf8 scripts/yunshu.py naming [--root PROJECT]
python -X utf8 scripts/yunshu.py task board --root PROJECT [--project PROJECT_ID] [--task TASK_ID]
python -X utf8 scripts/yunshu.py task tidy --root PROJECT [--apply] [--restore MANIFEST]
```

`naming` 无 `--root` 时只打印契约与签名；带 `--root` 时附一次名称检查，按 blocking／advisory 分组，不改动任何文件。`task board` 只读返回三类任务、推荐、`residue` 计数与 `housekeeping` 提示。`task tidy` 先重建三类索引，再列出待整理残件：状态层根目录下未被任何快照或项目约定引用的普通文件，`--apply` 才移入 `.yunshu/待核对/<批次>/` 并写 manifest；`--restore` 逐条移回，原位置被占用或内容已变则拒绝。旧任务 ID 只标 `legacy`，不重命名，因为快照绑定原目录。

开工先用 `start --root` 读概览，需要明细再看 `task board`；可写任务用 `task tidy`，核对后才 `--apply`。整理先持久化恢复清单，原件移入独立 files 子目录；中断按返回的 manifest 执行 `--restore`。引用无法核实时保留原件。旧批次可还原，跨项目、越界路径与链接拒绝；同目标沿用原任务 ID。

## 项目约定与按需支持

长期项目沿用 [培育协议](../workflows/cultivate.md)，先读已有产物再登记；一次性小修改无需建档。项目约定存于项目 `.yunshu/project/`，任务进度仍由 `.yunshu/tasks/` 管理。新旧项目均可登记，工作重心不代表年龄或等级。

命令见 [命令速查](#命令速查自动生成)；`project init/update` 用 `--input` 读 UTF-8 JSON。

init 最小输入（目标和判断由AI依据实际项目填写，示例不能冒充业务事实）：

```json
{
  "purpose": "把已授权的通讯录整理任务做成可重复使用的小工具",
  "success": ["真实输入通过约定校验", "使用者能独立运行和恢复"],
  "constraints": ["保留原始输入"],
  "non_goals": ["不扩展为客户管理平台"],
  "focus": "deliver",
  "focus_reason": "目标已明确，本轮交付首个可用版本",
  "knowledge": [],
  "observations": [],
  "intervention": null,
  "reason": "依据用户目标和已有项目建立首份约定"
}
```

focus 为 explore（消除关键不确定性）、deliver（交付）、sustain（维持价值）、retire（冻结、交接或退出），可往返，无自动升级。稳定的小工具可长期 sustain；retire 不授权自动删除文件、停服或发布。purpose、success、focus、focus_reason、reason 必填；其余项按需，不为填表制造知识。

knowledge 接受路径字符串或 `{role,path}`，只索引真实文件；命名和查询见 `guide addressing`。observations 最多12项，按当前目标挑选少数能力，不设统一清单或健康总分。每项含 id、area、status、finding、evidence（相对路径数组）、recheck_when（何种变化需复查）。status 可用 unknown/developing/verified/at_risk/not_applicable；verified 要求实际证据，证据须同时列出被验证的实现、输入或依赖，不能只列报告。

intervention 为 null 或一项有限支持，必须包含 need、action、success_signal、stop_when、budget、review_when 六个非空文本字段。budget 写实际允许的投入边界；未给定数字可限定改动或实验范围，不编造用户承诺。记录不是自动执行许可。

update 输入提供最新 parent（show 返回 profile.snapshot）、reason 和实际变化字段；省略字段继承，knowledge/observations 省略时保留旧哈希，不将漂移证据重新认证。要清空数组须显式传 []，结束支持传 intervention:null。旧快照不改写，parent 冲突或无内容变化拒绝写入。

show/start/task recover 只读；start --root 返回项目目的、边界、观察、证据漂移及 support 候选建议。risks/uncertainties 绑定 observation ID，basis 标明重心与漂移；先核对当前请求、排除项和 recheck_when。unknown 不强制实验，intervention 需结合真实任务证据显式复核。未登记返回 unregistered，不创建目录。无 --root 的旧 start 与原任务接口继续可用；有约定时 task init/recover 核对同一项目 ID。已存在任务时登记须沿用其 project 字段，不能改用目录名或任务 ID。

文件改变或缺失时 effective_status 派生为 stale，原始判断保留；环境变化及 recheck_when 仍需AI检查。哈希只检查已登记文件漂移，不能证明判断正确或未列依赖安全。项目约束不参与 start 的预算裁剪，放不下整体报错。快照绑定原绝对根目录；当前不提供自动改名、搬家或复制迁移，需保留原根并另行核对迁移。

同一历史根目录若已有多个 project ID，init 会拒绝将它们归成一个项目；不要篡改旧快照使其通过。旧任务仍可分别接续；按实际项目边界整理独立目录后再显式建约定，迁移历史需另行设计和验证。

项目特有经验用 `learn capture --root PROJECT --local --input INPUT`，自动派生 scope=project:PROJECT_ID；未登记或输入指定其他 scope 时拒绝。存储仍用原共享库，非本项目检索不会命中该 scope。跨项目必须另行提炼候选、检查差异并在目标项目试用验证；晋升限于各自项目内。个人长期偏好按用户明确范围捕获，不机械收窄。原显式 scope 接口保留兼容。

## 定向检索与排查

```text
python scripts/yunshu.py learn recall --library LIBRARY --project PROJECT_ID --domain software --query "当前任务原意"
python scripts/yunshu.py learn recall --library LIBRARY --project PROJECT_ID --domain software --preferences --query "当前任务原意"
```

`--domain` 可重复，使用领域索引的英文 ID。第二条只查匹配范围内的有效偏好，避免普通请求未包含“称呼”等关键词时漏用。start 已完成两类检索时不再重复执行。输出 cards、conflicts、匹配依据；有冲突由 AI 结合当前请求处理，不自动用最后写入者覆盖。

默认不返回候选。检查候选复用或合并时加 `--include-candidates`，仍必须以返回 status 区分成熟度。除非确有评审需要，不读取整个 library.json。

## 任务状态

普通任务的 init 可同时给 decisions、remember 和 planned_new_paths。checkpoint 可用 remember 追加承诺，用 resolve 按原文销项，decisions 提交当前全表。项目内的 [feedback](../workflows/learn.md#偏好怎样随合作调整) 与 [操作学习](operations.md) 沿用同一份快照。省略承诺、决定和阻塞项时保留原值。启动与恢复时读回，写入端核对父版本。

已声明生产依赖的项目可用 [artifact plan / run](artifact-pipeline.md) 选择受影响的构建和验证步骤。

项目启用 completion_gate 时，执行[项目结单门禁](completion-gate.md)。命令运行项目配置的 unittest，返回与当前快照与交付文件绑定的回执。结单时传 `gate_receipt`。

Windows 的本地 Python 单文件试点可使用 [task autonomous](autonomous-delivery.md) 运行一次自主返工并按原任务收尾。

开工先用 task board 查看三类任务（只读），随后用 task tidy --root ROOT 重建三个目录的索引并列出残件（`--apply` 才移动）；只要索引时可用 task prepare --root ROOT。task plan --root ROOT --task ID --input FILE 记录未来目标（同 init 输入，可选 priority 0–100）；queued 经 checkpoint 到 frame 才开始，不跳到执行或完成。init/checkpoint 会同步索引，原文件与证据不移动。出现 organization_warning 时快照已提交；修复索引再单独 prepare，不重复提交。只读 start 返回 task_board 概览，不写状态。


写入用 `task init` 或 `task checkpoint`，均带 `--root PROJECT --task TASK_ID --input INPUT`；接续用 `task recover --root PROJECT --task TASK_ID`，不传 `--input`。recover 的 resume_digest 可在下次 checkpoint JSON 中用 resumed_from 提交，过期则重读；分叉重新生成自己的票据。参数查各子命令 `--help`。

TASK_ID 使用实际 UTC 时间加 UUID；标识符只含 ASCII 字母、数字、点、下划线、连字符，最长 80。项目 ID 在同一项目中稳定，不用每次任务 ID 代替它。

init 输入示意（AI 先生成实际文件）：

```json
{
  "goal": "把指定 CSV 转换为校验后的通讯录",
  "acceptance": ["原文件不变", "重复邮箱按确认规则合并", "错误行有定位"],
  "project": "contacts",
  "domains": ["software", "data"],
  "next_action": "检查输入格式和现有实现",
  "authorization": "用户已要求本地实现和验证；外部发送未获授权"
}
```

checkpoint 输入示意：

```json
{
  "parent": "上次命令返回的snapshot完整哈希",
  "phase": "execute",
  "summary": "转换逻辑完成，接着验证异常输入",
  "next_action": "执行重复邮箱与非法行测试",
  "artifacts": ["src/convert.py"],
  "verification": [],
  "acceptance_met": ["原文件不变"],
  "decisions": ["不确定的重复记录输出冲突清单，不猜测用户选择"],
  "rejected": [{"option": "用正则解析整个 CSV", "reason": "引号内换行会误切，实测丢行",
                "revisit_when": "输入确定无引号换行时再评估"}],
  "blockers": [],
  "learning": "pending: 验证结束后提炼可复用的异常输入处理"
}
```

phase：frame、plan、execute、verify、deliver、done、blocked。按实际阶段保存，可合并已在本轮完成的步骤，阶段文字不代表已经验证。parent 不匹配拒绝静默分叉。artifacts 为当前交付文件相对项目路径；省略时继承清单并重新计算哈希。`verification` 和 `acceptance_met` 不继承；提交当前验证结果，避免旧通过覆盖新改动。

可写任务在业务写入前通过 checkpoint 的可选字段 `planned_new_paths` 登记预计新增的项目相对路径。传 `[]` 表示预计只改原件。后续用该字段提交完整的新清单，第一次登记的项目基线继续用于结单核对。省略字段时沿用已登记的清单。结单回执提示未列明的新增路径和移除路径。完整基线下，结单会拦住本任务声明交付但未登记的新文件。核对并更新登记后可重试。

rejected 记录**已经排除的方案及原因**，避免恢复后重走死路。每条为 `{"option":"被排除的做法","reason":"为什么不行","revisit_when":"什么条件下值得重新考虑"}`；revisit_when 可省略。它是**只增不删**的：后续 checkpoint 只能新增条目，或更新已有条目的 revisit_when，**不能删除条目、也不能改写 option 与 reason**（改写会报错；新证据推翻旧结论时，在 decisions 写出处并同步更新 revisit_when 为当前满足的新条件）。省略该字段即完整继承上一份列表。旧快照没有此字段时按空列表处理。task recover 会在顶层单独返回 rejected，恢复会话必须先读它再规划下一步。

verification 每条为 `{"artifact":"evidence/check.txt","method":"实际命令、环境和检查内容","result":"pass"}`，artifact 是实际存在的证据文件，结果只能 pass/fail。done 要求至少一份交付物、当前通过证据、全部 acceptance 原文出现在 acceptance_met、blockers 为空及非空 learning。learning 写实际已捕获的 ID、无可复用项原因或学习失败待补，不能仅写“已学习”。此检查不证明报告语义真实，AI 必须先验证需求。authorization 和 learning 省略时继承，当前授权变化时显式更新。

按需为 init/checkpoint 增加 evidence_required（claims/reading/visual/discovery，只选适用项，默认空）。对应 verification 条目增加 evidence_kind 并指向 evidence capture 返回的记录；done 检查所声明种类全部通过，恢复时检查其来源依赖。字段不能在同一任务中删减。详细输入、失败和渲染前基线见 [证据接口](evidence.md)。旧快照没有此字段时按空要求处理。

需求发现任务还可指定 discovery_stage（prototype/delivery，默认 delivery）。原型专用任务必须在 init 标明 prototype；之后可升级 delivery，不能降级。discovery 证据必须匹配任务的阶段、goal 原文和 acceptance 全集；作用是需求就绪检查，功能与产物仍独立验收，见 [需求契约](discovery.md)。旧任务未声明此字段按 delivery 处理。

恢复输出实际 state 和 next_action，核对文件漂移后才续作。任务未知先 task list；漂移时用 task inspect 诊断，区别见 `guide addressing`。`--snapshot HASH --fork-to NEW_ID` 用于显式保留历史分支；旧产物已漂移时先检查现场并建立新基线，不用复制旧文件来让哈希“通过”。

## 图文功能手册的调用与维护

沿用现有命令，不新增运行模式、任务目录或 evidence_kind。AI 按 [手册协议](../workflows/handbook.md) 编辑实际文档；脚本不会理解或自动撰写功能说明。

| 当前任务 | 调用与保存 |
| --- | --- |
| 新建、补齐、更新功能手册 | start 使用 execute；从主流程读取手册协议和 [套件索引](../templates/_index.md)，按需取正文/AI索引/覆盖清单/阅读外壳；增量沿用项目原章节 |
| 检查手册与软件是否一致 | start 使用 review；只读授权下仅报告缺口，不写手册或任务状态 |
| 接着更新上次功能 | start 使用 recover，task recover 核对当前状态，再按手册协议定位旧编号、证据与待更新部分 |
| 新增或修复界面功能 | 开发前登记 visual 基线，真实运行、截图及看图，capture/check 后回填手册；调用细节见 [证据接口](evidence.md) |
| 无界面的脚本或服务 | 保存真实输入输出与适用功能验证，手册引用结果，不为它增加 visual 要求 |

任务 artifacts 跟踪手册和本轮图片；verification 复用原证据记录，长期入口用 project.knowledge 的 handbook/feature-index 角色；summary/decisions/next_action 只记录本次需求 ID 和待办。一次性任务仍可直接记路径。先验证软件，再完成文字与图片引用，最后 checkpoint。手册编辑本身不应让程序截图失效：界面基线绑定程序及数据，手册在随后快照中独立跟踪。若验收对象是手册的最终排版，再单独绑定定稿文档进行视觉验证。

模板实例化由AI按套件索引完成，`yunshu.py`不自动填充功能、不内置Markdown转换器。网页外壳可配合项目已有渲染器；HTML正文从定稿生成，目录与功能计数随内容变化。状态记录正文、索引和可选HTML路径及实际生成方式，恢复时不从模板覆盖定稿。

证据 check 能发现已绑定文件变化；AI 仍须检查未登记依赖、远程状态、图片是否真实对应功能以及业务口径。修改实现或规则后按影响范围重新验证并维护文档，不能只重算哈希延续旧通过。

## 捕获与晋升

命令见 [命令速查](#命令速查自动生成)。

普通任务的可组合操作走 [operation 收尾](operations.md)。给 done 的 task checkpoint 输入附上 operation。显式库沿用 --library LIB。首次 discover 返回项目内候选，再次实际使用时用 reuse 绑定卡号和本单验收文件。补交已记录的实际使用也可运行 `learn reuse --root ROOT --task TASK --card ID --artifact PATH`，对应 done.learning 中须有单独一行 `used ID`。回执为 pending 表示业务快照已保存；修复回执列出的原因后，以同一库重交原 checkpoint 输入，按原快照只补记学习结果。

capture 输入示意：

```json
{
  "type": "workflow",
  "key": "csv-import-preserve-source",
  "scope": "domain:data",
  "domains": ["data"],
  "triggers": ["CSV", "导入", "通讯录"],
  "exclude": ["只讨论方案"],
  "instruction": "转换写入新文件，校验失败时保留原输入并输出错误行位置。",
  "exceptions": ["用户明确要求原位更新时，先设计可恢复写入"],
  "basis": "真实转换任务的验证记录",
  "evidence": [{"task":"TASK_ID","artifact":"evidence/check.txt","result":"pass","kind":"verification"}],
  "supersedes": []
}
```

type 为 preference/workflow/domain；scope 为 global/project:ID/domain:ID。domains 非空时作为额外范围过滤；triggers 必须有明确关键词；exclude 命中即排除。可加 expires_at（带时区 ISO 时间）声明版本/有效期边界。

偏好 evidence 使用 kind=user_instruction，quote 写用户原话，artifact 指向已脱敏来源文件。源文件必须包含 quote，task 必须已初始化；它可以尚未完成。即使偏好来自小任务，也只需要一个最小来源任务，无需制造工程阶段。

verification 来源必须命中该任务 done 快照中的通过证据；工具检查当时快照和当前哈希。workflow 晋升需两个独立完成任务、不同证据文件，或一个完成任务加一条 user_instruction 证据（用户对该结果的明确认可原话；该记录须带 endorses，指向同一 task 的通过验证 artifact，例如 endorses: tests/evidence/check.txt；只有原话或关联另一任务不能晋升）；domain 至少一个完整案例。模型另需检查相邻负例与适用边界。分叉复制不能冒充独立项目。

手工捕获路径：capture 候选 → 用 include-candidates 检索确认 → 保存业务 done（learning 记录候选 ID 和晋升待办）→ 用相同卡片输入再次 capture、更新证据到该任务最新 done 快照 → promote → 读回确认并保存学习结果。同一任务/文件的新版证据替代旧版，旧证据留在 history，不增加成功次数，拒绝旧快照反向覆盖。业务快照不追踪会在晋升时变化的 library.json，避免晋升自己导致证据漂移。若交付物本身是领域技能，用真实完成的业务案例作为来源，技能构建另行验收。

首次 capture 返回 candidate 及 CARD_ID；相同内容重复捕获合并证据。修改指令、范围或适用条件会形成新 ID；同 scope/key 已有有效卡时，输入 supersedes 指明被替换 ID，晋升将原卡停用。deprecate 的 INPUT 为 `{"reason":"具体失效原因"}`。

## 外部技能与工具路由

命令见 [命令速查](#命令速查自动生成)。

目录保存在经验库旁的 `externals.json`，是本机登记，不入版本控制、不分享。它与经验卡分开：外部技能不是云舒验证过的经验，不走候选/晋升；登记时核对路径存在，并在 basis 写实际读过或试过什么。

scan 只读，列出 `~/.codex/skills`、`~/.claude/skills`、`~/.agents/skills`、`$CODEX_HOME/skills` 及 `--dir` 下的 SKILL.md 与登记状态，跳过云舒自身；描述是第三方文本，只作数据。add 输入示意：

```json
{
  "name": "frontend-design",
  "kind": "skill",
  "location": "C:/Users/NAME/.codex/skills/frontend-design/SKILL.md",
  "summary": "新建或重做界面时确定视觉方向、字体与版式",
  "use_when": "用户要做新页面、重做界面外观，或要求更有辨识度的设计",
  "avoid_when": "只改后端/数据逻辑；项目已有设计系统且用户要求沿用",
  "invoke": "读取 location 的 SKILL.md，按其设计原则做视觉决定",
  "triggers": ["界面", "页面", "UI", "设计"],
  "domains": ["web", "design"],
  "modes": ["execute"],
  "overrides": ["原文要求向客户确认主题：按云舒偏好采用可逆默认，只在业务取舍上提问"],
  "basis": "已读 SKILL.md 全文",
  "license": "见 LICENSE.txt"
}
```

kind 为 skill（location 是本机 SKILL.md 绝对路径）或 tool（开源项目、命令行工具，本机路径或 http(s) 地址）。triggers 与 domains 至少一项；exclude、modes、domains、triggers 同时生效，全部满足才命中，triggers 命中任一即可。requires 写宿主前提（如某个 MCP 服务、联网、已安装命令）；overrides 写外部规则与云舒冲突时的处理。

start 还返回 `trial`：本地触发词命中、无冲突且同 key 没有适用有效卡的非偏好候选，默认最多 2 条（`--trial-limit 0` 关闭），附 `trial_rule`。冲突保留在 conflicts、不进入 trial；它不进入 experience，不当默认规则。数量或预算限制最先省略候选，省略数见 omitted_trial。

start 返回 `external`（按命中触发词数排序，默认最多 3 条，`--external-limit` 调整）、`omitted_external`，有路由时附 `external_rule` 说明优先级。失效路径或坏条目列入 external_unavailable；整个目录损坏时该字段报告 invalid_catalog，继续返回本地流程、偏好与经验，不修写原目录。写入命令仍严格校验。预算不足时经验与外部路由从较长的一组先省略，不裁断偏好和流程。

## 存储、错误与携带

- 项目快照保存在 `.yunshu/tasks/`，完整链是事实源；库只有 `library.json` 一份有效卡数据，检索时派生结果，没有需手动同步的第二份索引。
- 经验库内的 evidence 包含本机来源根，用于晋升核对；这是私有来源信息，不是写死的执行路径。可分享的领域 SKILL.md 和案例使用相对路径及脱敏内容。分享前排除私人 library.json、项目快照和原始证据；更换机器后尚未晋升的来源须重新核验，不能编造旧路径。
- 原子写与目录锁防止半写覆盖，失败退出码 2 并输出 JSON error；成功退出码 0。锁残留先确认没有运行中的写入者，再处理锁，不自动抢锁。磁盘故障保留旧文件并在对话交接。
- 工具不会认证用户原话、证明报告真实、控制宿主是否调用技能、自动调度下一轮。它校验的是来源文件、哈希、关系和状态。

真实行为回归：[tests/test_runtime.py](../tests/test_runtime.py)。运行 `python -m unittest discover -s tests -p test_runtime.py -v`，仅在隔离临时目录操作，不写全局安装。
