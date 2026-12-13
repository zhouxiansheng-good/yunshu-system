<!-- yunshu-summary:4310156a5dfe3c7cfdcab7348c4f1ffc10cc56ce7e60f50c0a9cf5be3813405d -->
按实际项目命令、文件指纹和依赖关系规划增量构建与验收，保留每步可复核回执。
<!-- /yunshu-summary -->
# 产物依赖与增量重跑

在项目内用一份 JSON 写清每个步骤。每步登记直接依赖 `after`、读取文件 `inputs`、生成文件 `outputs` 和命令参数 `argv`。文件路径相对项目根。把脚本、配置、锁文件和需要复验的工具依赖列为输入。多个步骤共用一个文件时，以文件为重跑粒度。工具路径为绝对路径，运行器直接启动已登记的程序。

```json
{
  "steps": [
    {
      "id": "build",
      "after": [],
      "inputs": ["tools/build.py", "src/theme.css"],
      "outputs": ["dist/theme.css"],
      "argv": ["C:/Python312/python.exe", "tools/build.py"]
    },
    {
      "id": "capture",
      "after": ["build"],
      "inputs": ["tools/capture.py", "capture-options.json", "dist/theme.css"],
      "outputs": ["evidence/theme.png"],
      "argv": ["C:/Python312/python.exe", "tools/capture.py"]
    }
  ]
}
```

```text
python -X utf8 scripts/yunshu.py artifact plan --root PROJECT --manifest pipeline.json
python -X utf8 scripts/yunshu.py artifact run --root PROJECT --manifest pipeline.json
python -X utf8 scripts/yunshu.py artifact run --root PROJECT --manifest pipeline.json --full
```

用 `plan` 查看预计重跑步骤与原因。用 `run` 执行项目已经核对的本地构建和验收命令。需要对照全部产物时加 `--full`。每步回执记录输入、命令、工具文件、依赖和产物指纹。配置、工具或产物变化时按绑定关系重验。报告列出失败步骤的退出码与日志末尾，修正后沿原清单接续。

`outputs` 只登记由该步骤完整生成、可重建的文件。重跑前，运行器将现有产物暂存，命令须重新生成每个声明的产物。失败时旧回执失效，运行器恢复能够核对的旧文件。进程中断或恢复不完整时，参照该清单缓存目录下 `rollback-*/restore.json` 中的编号与原路径，核对并恢复所需文件后续跑。

运行缓存位于 `.yunshu/artifact-pipelines/`。项目的通过标准、验收证据和结单沿用[任务状态](runtime.md#任务状态)。验收包含未受影响产物读回、受影响步骤结果及一次全量复核。
