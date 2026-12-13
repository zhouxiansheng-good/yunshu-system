<!-- yunshu-summary:0508721eaae748960c478dfb392a65b08987aa552ed0d3e623f1c161c1f3c7dc -->
项目可将现有 unittest 纳入正式结单。测试回执绑定项目约定、任务版本、受测输入和交付物，提交与恢复核对实际内容。
<!-- /yunshu-summary -->
# 项目结单门禁

项目可以声明一个现有的 Python unittest 或 Node.js `node:test` 文件，作为提交任务完成时的必需检查。测试在明确调用时运行。先核对配置的测试代码、依赖和运行环境，按任务授权执行。

## 配置与提交

在版本化项目约定的 `project init` 或 `project update` 输入中增加下列字段。路径相对项目根，测试和受测依赖都应明确列出。

```json
{"completion_gate":{"test":"tests/test_evidence.py","inputs":["scripts/evidence.py","scripts/yunshu.py"]}}
```

需要运行 `node --test` 的项目可声明 `kind: "node-test"`，`test` 指向 `.mjs` 或 `.cjs` 测试文件，`inputs` 列出它读取的依赖文件。调用 `task gate` 时增加 `--isolation-image` 并传入本机已安装的完整 Node.js 24 Docker 镜像 ID。Codex MCP 从服务器的 `--node-isolation-image` 取得镜像。容器关闭网络，只挂载已登记文件与交付物的只读副本。测试须至少通过一项，才会产生可用于结单的回执。

任务进入执行后，读取当前快照。调用 `task gate --root PROJECT --task TASK_ID --parent SNAPSHOT --artifact DELIVERABLE`，为每份交付文件重复传入 `--artifact`。测试按项目目录运行，时限为 60 秒。结果中的 `passed` 表示通过。传输成功但 `passed: false` 时读取 `result.output`，修复后重新运行。通过后，把 `receipt` 原样填入当前 `task checkpoint` 的 done 输入 `gate_receipt`。原有验收文件、验收条件和类型化证据要求仍同时生效。测试和现有的人工、视觉或真实交付检查各自验证其对应结果。

结单会核对任务父快照、版本化项目约定、所声明的测试和依赖文件、交付清单及其当前内容。修改任何绑定项目都需重新验证。每个任务版本使用最近一次门禁结果。重新运行开始后，上一份通过回执即失效。`task recover` 会重新核对已结单回执绑定的文件。缺失和文件漂移可从 `task inspect` 定位。门禁回执留在任务目录的 `gates/` 下。

门禁由项目明确启用。省略配置的项目沿用普通结单流程。通过项目更新显式设为 `null` 后，新任务可走普通流程，已经记录门禁配置的任务继续使用最后绑定的配置。测试只能证明它实际执行的检查。绑定范围由项目声明的依赖和交付文件决定。
