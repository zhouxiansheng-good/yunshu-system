<!-- yunshu-summary:6bf94d19716e108279e5ab213dca9ed00920f36a5c2f307694101672c96b24e1 -->
把尚未明确的需求，记录成能核对依据和继续推进的约定。

- AI 为每个关键缺口选择查资料、实验、必要提问、可逆默认或延期，并保存实际证据。
- 原型就绪和正式交付分别判断，目标与验收须绑定原任务。
- 保存成功不等于通过；文件校验也不证明事实真实，更不代表功能已经实现。
<!-- /yunshu-summary -->
# 需求契约接口

用于已经启用 [需求发现流程](../workflows/discovery.md) 且需要持久状态的任务。AI 填写 [discovery.json](../templates/evidence/discovery.json)，不要求用户填表。沿用 [证据接口](evidence.md) 的 capture/check、文件哈希和错误语义。

```text
python -X utf8 scripts/yunshu.py evidence capture --root PROJECT --input INPUT --output evidence/discovery-v1.json
python -X utf8 scripts/yunshu.py evidence check --root PROJECT --receipt evidence/discovery-v1.json
```

capture 退出 0 只表示保存成功；passed=false 会列出阻塞。check 仅在当前证据通过时退出 0。脚本返回阶段就绪、显式假设、未解决问题、必要用户问题及后续动作，不会自动执行动作或发送提问。

## 顶层字段

| 字段 | 内容 |
| --- | --- |
| kind | discovery |
| stage | prototype（隔离原型）/ delivery（本次正式交付） |
| goal | 与任务 goal 完全相同的目标 |
| user_request | artifact、quote、line_start、line_end、locator；保存的真实用户请求及精确引文 |
| scope | in 为非空范围数组，out 为排除范围数组（可空） |
| journey | 非空核心使用步骤数组，含能观察的输出 |
| acceptance | 与任务 acceptance 完全相同的非空数组；不是脚本证明了业务验收 |
| gaps | 本次重要问题数组，可空；不要为了模板制造问题 |
| next_action | 当前可执行动作及其完成/观察标准，不能写无限循环自问 |

每个 gap 有唯一 id、question、category（business/technical/fact）、impact（low/high）、blocks（受影响阶段的非空数组）、strategy、status、reason。blocks 说明这个缺口未解决会阻塞哪一阶段，属于 AI 需要审查的范围判断，不要事后删掉阻塞阶段来取得通过。

## 分流字段

| strategy | status | 还需要什么 |
| --- | --- | --- |
| inspect | open / resolved | resolved 时有 conclusion、method 及实际引用；事实/技术要 reference 或 observation，业务决定要 user 出处 |
| experiment | open / resolved | resolved 时有 conclusion、实际 method 与 observation 引文；仅有待运行测试不够 |
| ask | open / resolved | why_user 说明为什么已有资料不能解决，recommendation 给推荐或具体缺失输入；options 可选文本数组，每项写后果；resolved 须有 conclusion、method 及 user 引文 |
| assume | assumed | conclusion、reversible=true、rollback、revisit_when；只允许低影响的技术/产品选择，不能默认事实 |
| defer | deferred | next_action 和 reason 说明何时处理及为什么当前可继续；所选阶段在 blocks 内仍不能通过 |

open 都需要 next_action。resolved 的 evidence 是数组，每项包含 kind（user/reference/observation）、artifact、quote、line_start/line_end（1 起始闭区间）、locator。文件必须真实存在，quote 必须落在声明行范围；所有引用文件都绑定哈希。

user 表示用户原话或已有批准范围的出处，reference 为实际规范/资料，observation 为实际读取、查询或实验结果。分类是声明，脚本不能认证作者、业务语义或事实真实度；不能把 AI 自己写的猜测标成 user，也不能把拟运行命令标成 observation。用户对事实的回答说明获得了输入，不自动证明该事实为真。高影响事实仍需适当验证。

不同的问题可以同时存在：当前能做原型、正式交付前仍要业务决定时，prototype 的 passed 可为 true，但未解决项仍在输出中；stage=delivery 会被相应缺口阻止。非法高影响默认或无证据的“已解决”始终不能通过，改阶段不能隐藏这种错误。

## 与任务绑定

init 时添加 `"evidence_required":["discovery"]`，以及本次任务的 discovery_stage（默认 delivery）。prototype 必须在新任务初始化时明确声明；同一任务只能保持阶段或升级到 delivery。正式目标尚未完成时另建原型任务，原正式任务保留未完成状态。

checkpoint 的 verification 条目：

```json
{"artifact":"evidence/discovery-v1.json","evidence_kind":"discovery","result":"pass","method":"读取真实资料、运行必要实验并执行 evidence check；人工核对范围与假设"}
```

脚本强制证据 stage 匹配任务 discovery_stage，goal 和 acceptance 匹配原任务。失败证据以 result=fail 记入未完成状态。done 还必须满足原任务其余验收；请另附实际成果的功能验证，不能把需求准备完成当成功能实现完成。

用户反馈或资料变化时，保留旧文件/记录，写新请求与结论并生成新 receipt，checkpoint 显式替换 verification。受影响的旧依赖变更会使旧 check/recover 失败；不要恢复旧文件来掩盖用户修改。范围与验收实质改变则按状态协议新建任务并解释关联。

## 使用边界

检查能拦下已声明的未解决关键问题、缺少来源、实验只有计划、事实被默认、把技术选择推给用户、原型证据顶替正式任务，以及绑定文件漂移。它不会从一句话自动发现所有遗漏，也不保证 AI 的分类、问法或实验结论正确，更不能监听聊天或替用户授权。

没有 Python 时按相同字段留简短人工记录并明确失去脚本保障；用户禁止落盘时只在对话保留摘要。缺能力不等于需求已经解决。
