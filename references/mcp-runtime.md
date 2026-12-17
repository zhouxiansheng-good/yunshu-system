<!-- yunshu-summary:411c733bd7f9eb0a0d0725576800d1f371189a81a50aed7f1ed16ee6f3af54cf -->
开工区分在办任务和相关旧交付，按需展开原决定。个人对话单独核对权限。
<!-- /yunshu-summary -->
# Codex 的云舒开工与任务工具

在本机配置的项目目录内，Codex 可以调用 `yunshu_runtime` 的六个工具。进度更新省略 `blockers` 时沿用原值，确认解决后显式提交 `[]`。有未解决事项时不能结单。

| 工具 | 实际结果 |
| --- | --- |
| `boot` | 读目标、最近进展、已验与未验、决定、授权和承诺。多单列目标，已知编号直接传 task。 |
| `growth` | [个人对话](../workflows/growth.md)单独核对本轮消息和授权。仅在本人已开通的工作区运行，工程开工不调用。 |
| `delivery` | [自主项目交付](project-delivery.md)。建单与接续、分步执行、实际检查、暂停恢复、保留反例并定向返工。 |
| `step` | 记新目标或按父版本更新进展。用户补充要求时就记，重放相同请求读回原回执。 |
| `gate` | 按项目配置和固定本地镜像，在 Docker 的禁网只读副本中运行 Python unittest 或 Node.js 自带的 `node:test`。 |
| `close` | 核对本次验收和交付物。项目要求门禁时，读取与当前版本绑定的通过回执后结单。 |

先用 `boot` 取现场，查询写当前要求。返回的 `support` 只供判断，`on_demand` 列可展开的专项偏好。切到新产物时按新用途查询。同一任务的原目标也参与召回。出现 `rules.detail_required` 时，用相同参数加 `detail: true` 查完整 `startup`、冲突、例外和检查结果。任务内容以最新用户更正为准。单个候选也要核对目标，计划中的事项不代表授权。

## 重要判断与更正

开工时看顶层 `self_check`，按[主动自查](self-check.md)选可推翻结论的测试。纠正后结合 `impact` 查询同项目的旧记录。按相对路径指定 `recheck` 数组可查某项资料的共用者，`detail=true` 时显示完整匹配。当记录有错误或依赖未登记时说明缺口。

## 按主题找上次的工作

用户询问进度、上次结果或要求继续一项有名称的工作时，把本次原话作为 query。未指定 task 且看板记录完整时，boot 和 start --brief 复用同一项目的已完成任务，按当前问句匹配目标和最近摘要。匹配结果放在顶层 `related_work`。最多三条同等匹配的线索，按新到旧排列。每条带 task、snapshot、created_at、phase、historical 和目标。目标过长时展示前段并标省略号。长摘要整条留待展开。

当前在办单与旧交付分开，原 selection、task、候选、权限及决定维持原义。明确从头做、要求忽略旧记录、只有“继续”或主题不足时跳过历史任务推荐。原查询的范围和版本优先。更改主题或否定旧要求时不得按旧摘要执行。多条线索难以分辨时先对照本轮指代。

要用具体结论时，带同一 root、project 和返回的 task 调用 boot，需要时加 detail。核对 snapshot 和当前的文件检查结果，资料变动就以新读回为准。这个入口只用项目任务。本人原话另按[需求发现](../workflows/discovery.md)核对。个人成长库与项目任务独立。

## 查当前理解和复盘纠正

用 query 传当前诉求，保留“这次只看”“直接做”等取舍。开工从 support.alignment.checks 读取至多三条，展开时同一视图在 startup.alignment。每条含误解类型、要核对的动作、范围状态和来源任务加快照序号。当前任务的单例仅在明确选中 task 时出现。普通偏好继续走 preference_review。遇到 review.groups 合并确认一次，仅在实际有长期取舍时询问。

明确要复盘时给 boot 加 review_corrections=true，或给 start --brief 加 --review-corrections。复盘返回至多八组有效纠正和脱敏例，omitted 表示省略数量。任务板出错时先看错误，空结果不能当作没有发生过纠正。普通开工不返回历史例子。写入方法见[复盘需求误解](../workflows/learn.md#复盘需求误解)。

## 记住工作中的变化

普通新任务首次 `step` 传 root、project、稳定 task、`parent="new"`、`phase="frame"`、goal、acceptance 数组、summary 和 next_action。可一并给 domains、authorization、decisions、remember 和 planned_new_paths。以后用上一次回执的 snapshot 作 parent。初次请求原样重放只取最初回执，继续前用 boot 确认最新版本。旧版服务参数未刷新时用 [CLI](runtime.md#任务状态)。

- 重要决定和原因、临时例外用 `decisions` 维护当前全表。追加待交事项用 `remember`，已兑现、已撤回或被替代时用 `resolve` 指定原文，在 summary 写明结果。省略时延续。改口时可以同次销旧项、记新项。验收条件仍逐项核对。
- 同类反馈用 [feedback](../workflows/learn.md#偏好怎样随合作调整)。交付时用一句话告知实际变化及范围，`trial_notice` 供参考。方法复用走 [operation](operations.md)，不拿技术复验次数替代用户对审美的选择。
- 上下文压缩后沿原 task 读回。对照 `goal`、`remaining`、`commitments`、`decisions`、`verification` 和 `blockers`。产物变更时重验受影响项。进行中只更新文字时，文件与证据指纹一致才沿用上次验证。交付前复核，close 显式提交完整验收和证据，原承诺仍未处理会返回具体缺项。

## 登记新增路径与结单核对

多步骤可写任务用 `step` 在业务写入前传入 `planned_new_paths`，列表填写本任务预计新增的文件或目录。例如 `["docs/交付说明.md"]`。预计只改原件时传 `[]`。路径使用真实项目相对地址，包含中文时直接传中文。后续有变更时，在新路径写入前用当前父快照和同一字段交完整清单。第一次登记记录项目基线，后续更新沿用首次完整基线。发现首份扫描不完整时，可在业务写入前重新提交清单。省略字段时沿用已登记的清单。

阶段为 `verify` 的 `step` 与结单 `close` 都核对登记以来的未列明新增路径和移除路径。这些差异作为待核对项随结单回执返回，供助手检查实际交付位置和引用。有完整基线时，结单会拦住本任务声明交付但未登记的新文件。核对落点后可更新登记再结单。归属待核对的其他差异随回执提示。只读开工和一步修改沿用原入口。已打开的 Codex 聊天如果仍显示旧版工具参数，使用新连接，或用本地 `task checkpoint` 登记、验收和结单。

## 连接与范围

安装时明确填入允许接续的本地工作目录。工具按该范围与项目 ID 校验任务。运行门禁还需要在服务器注册时指定已安装的固定 Docker 镜像。项目的测试和依赖仍从它的门禁登记读取。读回已经完成的任务可用 `task recover`。日常 CLI 用法见[运行工具](runtime.md)。
