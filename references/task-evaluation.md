<!-- yunshu-summary:0f1ba30951f884927bac39653bc812c9bea5e9f5fd72e4d9afd4be80f8c74b0f -->
用真实任务判断云舒改动是否有帮助，并保留失败以便复查。

- 冻结版本，在隔离目录让独立 Agent 执行公开请求，再检查实际成果。
- 参考答案校准、脚本回归和模型任务分开计数；未执行与失败都保留。
- 只有相同口径才比较，不能挑成功重试；缺模型或费用原始记录时，不猜测提升来源。
<!-- /yunshu-summary -->
# 真实任务测评与失败回放

仅在维护技能、复查实际失败或用户要求评估云舒效果时加载。普通用户任务不额外跑测评。入口为 [task_eval.py](../scripts/task_eval.py)，标准库、Python 3.10+；[用例与检查器](../scripts/task_cases.py)公开维护，不作为执行者上下文。

## 使用与验收

先读请求和验收约定，再准备独立目录，由真实 Agent 执行 REQUEST.md，最后检查实际文件和程序输出。确定性检查、参考解校准和模型执行分别记账。脚本不调用模型、不自动调度、不认证执行记录，也不证明一次通过就是稳定可靠。

当前八题：网页标题最小修改、CSV完整校验、恢复文件漂移、当前要求与候选边界、质量退化的提速方案、工具错误/登录/空结果、精确金额汇总、只读缺陷审查。前五题用于改进，后三题留出验收。它们是可运行的代表任务，不代表已覆盖真实网站持久化、复杂业务、全部宿主或真实网络故障；模拟工具响应按模拟标注。

1. 冻结本次技能目录及测评脚本，保留版本、文件哈希与环境。技能副本排除个人 library/config，执行使用每题生成的隔离库；start/learn 显式指定它。每次尝试新目录，禁止覆盖旧结果。准确模型 ID/推理档位不可得时填 unavailable，不猜测。多题共享一个 Agent 上下文时说明这一限制。
2. `calibrate` 先让参考成果全部通过、每题一个有意义的坏成果被拒绝。它不算模型测评。更改检查器或用例会改变 suite 哈希；旧记录使用旧版脚本读取，不能跨口径强行比较。
3. `prepare` 生成工作目录和公开请求。独立执行者只读分配的请求、夹具和冻结技能；不读参考解、检查实现和其他任务答案。验收不得藏执行者不知的路径、格式或业务约束。能力缺失、题意含混先记无效或受阻，不能判任务成功。
4. 执行者在各题目录写 execution.md，记录实际命令、观察、修改、返工与限制，不记录隐藏推理、隐私聊天。操作者核对实际执行再 `record`；仅自称运行过不能证明执行。`grade` 校验文件并在临时目录运行程序，保留 stdout/stderr/退出码和逐项失败；有超时或缺产物记 invalid，未执行记 not_run，都留在总题数中。
5. 报告通过数、严重错误、返工和覆盖；先判断真实成果。比较要求相同题集/口径/宿主/模型记录，逐题列退步，不能总分涨了就遮盖某题失败。模型等关键记录未知时输出 comparability=partial 与缺项；只能描述任务结果，不能归因为技能提升。一次尝试包含正常调试；另起重试必须另建 run，报告全部尝试，不能挑成功的那次。需要可靠性结论时事先定重复次数及资源预算。

## 命令示意

在技能根运行；SKILL 是冻结技能绝对路径，RUN 是尚不存在的绝对目录，REPORT 是 grade 返回的实际报告路径。命令由 AI 执行，用户无需维护参数。

```text
python -X utf8 scripts/task_eval.py list
python -X utf8 scripts/task_eval.py calibrate --skill SKILL
python -X utf8 scripts/task_eval.py prepare --run RUN --skill SKILL --host HOST --model MODEL
python -X utf8 scripts/task_eval.py record --run RUN --case title-edit --execution independent-agent --note "核对独立执行记录及成果"
python -X utf8 scripts/task_eval.py grade --run RUN
python -X utf8 scripts/task_eval.py compare --before BEFORE_REPORT --after AFTER_REPORT
python -X utf8 scripts/task_eval.py replay --from-report REPORT --case CASE_ID --run NEW_RUN --skill SKILL --host HOST --model MODEL
python -X utf8 scripts/task_eval.py recheck --from-report REPORT --reason "具体检查器修正原因"
```

`prepare --cases CASE_ID ...` 选择预先约定的子集。record 的 reference-calibration 和 not-run 均不计入真实完成数；准备好却没有 record 的题也不会通过。报告追加新文件；结果和证据漂移后拒绝比较。回放必须引用真实 Agent 的旧 fail/invalid 报告，保存来源及哈希；参考校准或程序测试中的人为坏样例只能叫校准，不能宣传成模型历史失败。回放后按同一题集建立前后对照，原失败报告永久保留。

退出码：0 表示操作完成且适用检查通过；1 表示校准失败、真实任务未全部通过或对比出现退步；2 表示输入/证据错误。grade 返回的报告仍保存全部失败，不因非零退出码丢弃。

真正修复时先核对失败归因：产品/技能、环境/工具、测评题目或检查器。只有观察支持时才改云舒规则；无失败就如实交付基线。检查器错误修复后用 recheck 显式说明原因，以新口径复核同一产物；它校验旧报告与产物未变、公开请求与分组相同，保留旧报告哈希，不另算模型尝试或能力提升。请求变了必须新执行，不能复用旧成果。新旧检查口径不能直接比较；需按相同新口径分别复核。留出题一旦用于调规则就退出留出集，下轮换新题。

## 技能改动采纳检查

按[技能自我优化](../skills/yunshu-skillopt-lite/SKILL.md)准备旧版、候选和用例。先从开发题的真实失败找改动，候选成稿后，旧版与候选各由独立执行者跑相同的留出题，记录同一宿主、模型、推理设置和判分口径。

把已脱敏的可见工具调用与响应保存为本题目录下的 Markdown 或 JSONL 文件，和 `execution.md` 相邻，放在 `work/` 之外。用 `record --trace trace.jsonl` 或 `record --trace trace.md` 绑定到实际执行回执。现有记录可以引用有效位置并附最短必要片段。留出题的任务和证据由测评方保留。

```text
python -X utf8 scripts/task_eval.py gate --observed DEV_REPORT --before HOLDOUT_BASELINE_REPORT --after HOLDOUT_CANDIDATE_REPORT
```

`--observed` 是旧版真实开发题失败报告，至少有一项失败附了轨迹。另两个参数是旧版和候选的留出题报告。检查核对版本、证据和测评条件。留出题至少有一项由失败转为通过，且原有通过项全部保住时，输出 `keep`（退出码 0）。无改善或有退步输出 `reject`（1），无效证据退出 2。用原失败的候选回放补齐验收，再按当前任务授权交付。命令输出采纳判定，部署沿用云舒原入口。

## 证据与边界

每批 run.json 及报告是本任务 artifacts，不是第二套业务任务状态或经验库。用既有 [状态接口](runtime.md) checkpoint 绑定报告和产物；经验仍按 [学习协议](../workflows/learn.md) 捕获、读回，单批结果不能自动晋升。脚本回归见 [test_task_eval.py](../tests/test_task_eval.py)，不得将它的通过数混入模型完成率。

用例程序只在隔离工作/临时目录执行，但这不是操作系统安全沙箱；仅运行已审阅可信的本地任务程序。哈希发现事后漂移，不是防恶意执行者作弊的认证系统。成果检查可以验证配置、输入输出与保留行为；是否真正调用技能、提问是否恰当仍需核对执行记录。工具响应题是本地模拟，不能据此宣称真实账号访问成功。

usage/cost 缺少宿主原始数据时为 null；创建到记录的墙钟时间包含排队等待，不当作模型时延。要比较时间/费用，再按 [可测量优化](../workflows/optimize.md) 同条件独占测量。当前脚本不自动形成训练数据、不上传内容、不创建后台自进化服务。
