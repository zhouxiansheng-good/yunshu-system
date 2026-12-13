<!-- yunshu-summary:9b988cb90c9d9e011fc303f87d793dc50c84ec216c81de5e6fc245941b5256db -->
已配置 unittest 的本地单文件项目可试用一次自主返工。返工后的测试在只读、禁网容器内运行，真实结果随原任务留存。
<!-- /yunshu-summary -->
# 本地自主返工试点

已配置 unittest 门禁的项目可显式运行一次自主返工。适用任务包含一个 Python 交付文件，由该项目的测试完整验证。门禁出现实际断言失败时，云舒发出一次单文件修复请求，并保存提案。测试通过后，提交绑定当前交付版本的门禁回执。再次失败、环境不可用或派发结果未知时，原任务保留待处理状态和回执。重启后同一个任务可使用已经保存的提案。

## 使用

在 Windows Docker Desktop 上准备本机审批的官方 Python 镜像，使用本地镜像的完整 `sha256:` ID。使用本机已配置的回环 Responses 服务时需 Python 3.11 或以上。按项目登记 [unittest 门禁](completion-gate.md)，明确测试、所需输入与当前任务验收。待修复文件作为交付物提供。

```text
python -X utf8 scripts/yunshu.py task autonomous --root PROJECT --task TASK --artifact FILE.py --isolation-image sha256:IMAGE_ID
```

默认用 Codex 当前配置的回环 Responses 服务提供模型修复建议。一次请求包含指定文件、目标、验收要求和截取的失败日志。模型只返回单文件编辑片段。测试容器仅挂载申报输入和交付文件的只读副本，停用网络，以非 root 身份运行。门禁结果显示项目通过情况和结果回执。命令返回的 `status` 为 `done` 或 `blocked`，`evidence` 指向项目内读回结果。停止后可用 `task recover` 查看原任务和后续动作。
