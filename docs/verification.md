<!-- yunshu-summary:4547bfc366926d6faeabaf5152ad8e11aa78172c4d6c1306e01298d355197b4d -->
云舒 4.0.2 的 301 个回归用例。Windows 通过 296 项，5 个符号链接用例在 Linux 容器补测通过。附逐项结果与复验命令。
<!-- /yunshu-summary -->
# 云舒 4.0.2 · Test results

**2026-12-13** · [逐项结果 / Results CSV](results.csv) · [测试源码 / Test suite](../tests/)

301 个不同的测试用例均有一次通过记录。Windows 主机缺少创建符号链接的权限，5 项跳过后在 Linux 容器中补测通过。

All 301 unique test IDs passed across two runs. Windows lacked permission to create symlinks. The Linux run covered only those five skipped tests.

| 运行环境 / Environment | 执行范围 / Selected | 通过 / Passed | 跳过 / Skipped | 失败或出错 / Failed or errored |
| --- | ---: | ---: | ---: | ---: |
| Windows · Python 3.12.10 | 301 | 296 | 5 | 0 |
| Linux · Docker | 5 | 5 | 0 | 0 |

CSV 每行对应一个测试编号。`not_run` 表示该项未在 Linux 补测。统计只反映这些回归测试，不衡量模型的任务成功率或节省的时间。

Each CSV row represents one test ID. `not_run` means the Linux follow-up omitted that test. The counts measure regression checks only. They do not estimate agent success rates or time saved.

## 复验 / Reproduce

在仓库根目录打开 PowerShell。以下命令使用 Docker 本地已有的 Linux 镜像，镜像 ID 见 [IMAGES](../scripts/delivery_checks.py#L13-L16)。缺少镜像时，可直接运行第一段最后一行，未设置环境变量的 Docker 测试会跳过。

Run in PowerShell from the repository root with the specified Linux images already present in Docker. To run without Docker, use only the last line of the first block with both image variables unset. Tests that require those variables will skip.

```powershell
$env:YUNSHU_MCP_TEST_IMAGE = 'sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016'
$env:YUNSHU_NODE_TEST_IMAGE = 'sha256:c20202e30389495313c0525dea9595a486ff2b09dda6bdf40bf95706e2498a54'
python -B -X utf8 -m unittest discover -s tests -v
```

从 CSV 取出本次跳过的 5 个编号，在禁网、仓库只读挂载的容器中复验。

Replay the five skipped IDs from the CSV with networking disabled and the repository mounted read-only.

```powershell
$ids = (Import-Csv docs/results.csv | Where-Object windows -eq 'skipped').test_id
docker run --rm --network none --mount "type=bind,source=$PWD,target=/pkg,readonly" `
  --workdir /pkg --env PYTHONPATH=/pkg/tests $env:YUNSHU_MCP_TEST_IMAGE `
  python -B -X utf8 -m unittest -v @ids
```
