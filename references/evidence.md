<!-- yunshu-summary:7249acec8891564045cc7da469dcaab75353cd0271771cbf4d9b1db05a583bea -->
把研究、阅读、画面和需求判断连接到真实文件，防止文件变化后仍沿用旧结论。

- 引文指向原文位置，视觉检查先绑定版本，再实际渲染并查看。
- capture 只是保存记录，check 通过才表示当前结构与文件校验通过。
- 哈希不证明内容正确；AI 仍须判断来源、阅读结果和画面质量，失败证据也要保留。
<!-- /yunshu-summary -->
# 证据接口：claims / reading / visual / discovery

按需阅读对应节。AI 根据实际证据填写输入 JSON；模板中的示例值必须换成本次内容。脚本只用 Python 3.10+ 标准库，不联网、不执行输入中的命令。全部 artifact、document、report、image 等路径相对业务 PROJECT，必须在项目内且不能放入 `.yunshu/`。

## 共用命令

命令在技能根运行；PROJECT 是业务项目的绝对路径，INPUT 是已写好的 UTF-8 JSON 路径。输出路径必须新建，不能覆盖旧记录：

```text
python -X utf8 scripts/yunshu.py evidence capture --root PROJECT --input INPUT --output evidence/check-v1.json
python -X utf8 scripts/yunshu.py evidence check --root PROJECT --receipt evidence/check-v1.json
```

capture 返回 receipt、seal、kind、passed、problems；**退出码 0 表示记录成功，passed=false 仍表示未通过**。这样可以保留失败证据。check 只有当前证据通过才返回 0；不完整、来源变更、损坏或失败返回 2 和 JSON error。不能把 capture 的退出码当作验收通过。check 不写文件。

记录保存输入、当前绑定文件 SHA-256、结构检查结果、项目根和创建时间；seal 是内容校验和，不是可信签名。检查会重新计算依赖和结果。记录属于原项目根；搬家后核验并新建记录，不能改 root/seal 冒充原记录。

## claims：来源与断言

从 [claims.json](../templates/evidence/claims.json) 生成本次输入。

- sources 的 id 唯一。artifact 是保存的原文文本；原始文件与提取文本不同可加 original 绑定原文件。origin 为真实 URL/文档标识，date 为实际日期或明确 unknown，type 为 primary/secondary，independence 为实际原始来源组（同源转载同组）。
- claims 的 id 和断言应唯一；statement 需写明适用版本/条件，required 为是否影响完成，status 为 supported/disputed/unknown。完全重复的断言拒绝；语义去重由 AI 负责。
- evidence 引用 source、relation（supports/contradicts）、quote、line_start/line_end（保存文本的 1 起始闭区间）、locator（原文页码/章节）。quote 必须逐字出现在指定行范围内。
- supported 要有直接支持引文，required 的 supported 还需要主来源。min_independent_sources 默认 1。按组名、原件摘要、来源标识和已声明的共用方法归并。按[主动自查](self-check.md)核对每个对象的独立来源数与实际反例。旧证据若仅靠重复来源或越过实测范围而通过，重验时需补证。
- 有相反证据而仍 supported 时，resolution.reason 解释适用性/版本/取舍，resolution.sources 包含所有引用来源 ID。脚本只查填写与覆盖，AI 判断解释是否充分。
- required 的 disputed/unknown 导致 passed=false；非关键未知保留在 unresolved，交付必须披露。不能临时降低 required 或伪造原始来源来通过。

涉及同单位不同对象、合并表头、跨页或附注时，按[表格取数与采用](table-lookup.md)给 claims 增加 tables 和逐条 lookup。旧引文按原约定核对。

## reading：两份原始阅读与比较

从 [reading.json](../templates/evidence/reading.json) 生成输入。document 是保存文本，original 可绑定原 PDF 等。

- questions 每项有 id、question、required；两位实际读者都回答每个问题，读者 reader ID 不同，report 路径不同，coverage 描述已读章节及缺口。
- reads[].answers 的 question 对应 ID，status 为 found/not_found，answer 必须逐字存在于其原始报告，found 需要 evidence 引文（格式同 claims，不含 source/relation）。not_found 也必须记录答案。
- comparisons 每个问题恰好一项，classification 为 match/addition/conflict，resolution 写合并答案和判断依据，confirmed 为布尔值，evidence 记录回原文确认的引文。required 问题须 confirmed=true 且有确认引文。
- 不同 found/not_found 状态不能写 match。程序不会理解答案含义，不会验证两位读者真是独立 Agent，也不证明 coverage 已穷尽全文；由主执行者按流程核验。未读报告不能由主执行者编造。

## visual：渲染前绑定版本

先按 [visual-baseline.json](../templates/evidence/visual-baseline.json) 列出影响画面的 artifacts 和必要 views，在渲染之前执行：

```text
python -X utf8 scripts/yunshu.py evidence begin --root PROJECT --input INPUT --output evidence/visual-baseline-v1.json
```

begin 只登记版本，不能作为完成证据。随后实际渲染/截图/看图，用 [visual.json](../templates/evidence/visual.json) 生成 capture 输入：

- baseline 指向上一步记录；views 精确覆盖声明的视图，每项有 view、image、render_log、target（页面/状态及视口或页码）。image 是实际 PNG，render_log 是真实渲染结果的 UTF-8 记录。
- render_result 为 pass/fail；reviewer 是实际查看者，assessment 对照具体验收，verdict 为 pass/fail/unverified，issues 记录未解决问题（全部解决后为空）。任一渲染失败、未查看或遗留问题导致 passed=false。
- 源文件哈希必须仍等于基线；图片与日志修改时间不得早于基线。校验 PNG 结构、CRC、解压尺寸和扫描行，支持非交错 8 位灰度/RGB/RGBA（含 alpha），文件上限 64 MiB、解压上限 128 MiB。不支持调色板 PNG；可从实际渲染结果转换为支持格式并保留转换记录，不生成伪截图。
- 不证明图片必然来自 target、不是历史图片的复制品，也不检查未列出的依赖、活跃服务状态或实际视觉质量。AI 必须真实运行与查看；渲染时不要并行改输入。修复后重新登记基线并取证。

## 接入同一任务的完成与恢复

discovery 用于模糊目标、待验证方案或关键需求变化，字段见 [需求契约](discovery.md)。它复用本页 capture/check 和文件绑定，不另建状态库；需求就绪不等于功能验收通过。

init/checkpoint 声明所需种类，如 `"evidence_required":["claims","visual"]`。新 checkpoint 省略时继承，允许增加不允许删减；真实范围改变需新建任务并保留变更原因。普通任务默认 `[]`，仍按原流程验收。

verification 条目示例：

```json
{"artifact":"evidence/check-v1.json","evidence_kind":"visual","result":"pass","method":"当前桌面页面实际渲染、看图并执行 evidence check"}
```

只有声明 evidence_kind 才启用对应检查，普通文字报告不能顶替 required 的记录。done 要求每种 required 都有通过记录；视觉基线至少覆盖一个任务 artifacts，主执行者再检查是否覆盖全部必要输入和视图。失败记录可用 result=fail 保存到未完成阶段。恢复与学习晋升重查绑定文件，防止源文档或截图变化后继续使用旧通过。

JSON 通过不能代替语义审查；AI 漏声明、故意伪造信息或直接绕过工具仍可能绕开约束。此工具是项目验收帮助，不是宿主全局拦截器。
