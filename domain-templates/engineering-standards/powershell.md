<!-- yunshu-summary:153caa0c99a8ae2bfaf3eda416ed31ddd0f8ab43480c3e4371e865c95877f9d7 -->
减少 Windows 脚本在中文、空格路径、版本和编码上的意外失败。

- 明确目标 PowerShell 版本与读写编码，路径加引号并按固定起点解析。
- 删除、覆盖或移动前核对绝对目标与恢复办法，不拼接执行外部输入。
- 失败给出位置和非零退出码，写完读回检查；重试有限，已有授权无需重复询问。
<!-- /yunshu-summary -->
# PowerShell 脚本规范

> 按任务目标与风险选择相关维度；已有信息先填入，不强制新增全部功能或逐项询问。

## Hard Rules

1. **按目标版本保存编码**——需要兼容 Windows PowerShell 5.1 的非 ASCII 脚本用 UTF-8 BOM；仅 PowerShell 7 时可用 UTF-8 无 BOM
2. **路径含中文/空格必须引号包裹**——`"C:\work\示例项目\data.txt"`；未包裹路径断词即失败
3. **生产脚本禁用无限重试**——重试上限+退避，失败必须 exit 非零码并输出原因
4. **破坏性操作（删除/覆盖/Move-Item）必须先校验源存在+保留可恢复备份**——递归删除或移动前核验解析后的绝对目标处于允许目录内
5. **写文件必须显式编码**——`[System.IO.File]::WriteAllLines($p, $lines, [System.Text.UTF8Encoding]::new($false))` 或 `-Encoding UTF8`；默认编码随版本漂移

## 编码规范

| 场景        | 规则                                                                 | 说明                                     |
| --------- | ------------------------------------------------------------------ | -------------------------------------- |
| .ps1 文件保存 | 含非 ASCII 且兼容 5.1 时用 UTF-8 BOM                                                     | 5.1 无 BOM 中文乱码；PowerShell 7 兼容 BOM     |
| 输出到文件     | 显式 `-Encoding UTF8` 或 .NET API                                     | `Out-File` 默认编码 5.1=UTF-16，7=UTF-8，不一致 |
| 读取含中文文件   | `[System.IO.File]::ReadAllLines($p, [System.Text.Encoding]::UTF8)` | `Get-Content` 默认编码随系统区域设置漂移            |
| 控制台输出中文   | 先 `$OutputEncoding = [System.Text.Encoding]::UTF8`                 | 管道传递给外部进程时必要                           |
| 无 BOM 写入  | `UTF8Encoding($false)`                                             | 目标消费方明确要求无 BOM 时（如部分 JSON 工具）          |

## 路径处理

| 规则                      | 优先级 | 说明                                         |
| ----------------------- | --- | ------------------------------------------ |
| 相对路径只用于 cwd 明确场景        | 🟠  | 脚本资源从 $PSScriptRoot 解析；调用方输入按明确工作目录解析                         |
| 中文+空格路径双引号              | 🔴  | `"C:\work\示例项目\data.txt"`        |
| 路径拼接用 Join-Path         | 🟠  | `Join-Path $root "sub\file.md"`，手工拼 `\` 易漏 |
| 调用 git/外部 exe 用全路径或显式解析 | 🟠  | PATH 环境问题时 `git` 找不到；先用 Get-Command 检查   |
| Test-Path 先行            | 🟠  | 操作前校验存在性，输出明确的"不存在"而非静默失败                  |

❌ 裸路径+默认编码：

```powershell
Copy-Item C:\work\示例项目\data.txt C:\work\backup\  # 路径断裂
Get-Content 示例项目\data.txt | Out-File 示例项目\copy.txt              # 编码漂移
```

✅ 引号+显式编码：

```powershell
Copy-Item "C:\work\示例项目\data.txt" "C:\work\backup\"
[System.IO.File]::WriteAllLines($dst, [System.IO.File]::ReadAllLines($src, [System.Text.Encoding]::UTF8), [System.Text.UTF8Encoding]::new($false))
```

## 错误处理与退出码

| 规则                                      | 优先级 | 说明                                 |
| --------------------------------------- | --- | ---------------------------------- |
| 生产脚本设 `$ErrorActionPreference = 'Stop'` | 🟠  | 默认 Continue 会吞错误继续跑                |
| try-catch 包裹关键段                         | 🟠  | catch 中输出位置+原因                     |
| 失败 exit 非零 | 🔴 | stderr 记录失败原因；调用方与 CI 按退出码判定 |
| 成功路径也输出摘要                               | 🟢  | 写了什么文件/多少行，便于审计                    |
| 校验输出与声明一致                               | 🟠  | 写完 Test-Path / 读回归数 |

## 执行安全

| 规则                        | 优先级 | 说明                                                  |
| ------------------------- | --- | --------------------------------------------------- |
| 删除前查跟踪状态                  | 🔴  | `git ls-files --error-unmatch` 或备份先于删除              |
| Move-Item 归档 git add 两侧   | 🔴  | 只 add 目标漏 add 源删除半边 = 状态漂移           |
| 不用 robocopy 复制含符号链接目录     | 🟠  | 符号链接变实体目录；先检查链接目标与复制行为，按工具实测结果保留链接或明确排除                 |
| Invoke-Expression 禁用于拼接输入 | 🔴  | 任意代码执行通道                                            |
| 管道变量显式命名                  | 🟢  | `ForEach-Object { ... }` 内 `$_` 嵌套时易错，复杂场景用 `$item` |

## 版本兼容

| 规则                                 | 优先级 | 说明                                                               |
| ---------------------------------- | --- | ---------------------------------------------------------------- |
| 先确认实际最低 PowerShell 版本             | 🟠  | 目标含 5.1 时避免 7.x 专属语法；仅 7.x 可使用其功能 |
| 跨版本脚本头部声明 `#Requires -Version 5.1` | 🟢  | 明确最低版本                                                           |
| 5.1 无的原生功能用 .NET API 替代            | 🟠  | 如 JSON 处理用 `JavaScriptSerializer` 或升级到 7 运行                      |

## 脚本结构模板

```powershell
#Requires -Version 5.1
# 参数区：param 必须先于可执行语句
param([string]$TargetPath)
$ErrorActionPreference = 'Stop'

# 校验区

if (-not (Test-Path -LiteralPath $TargetPath)) {
    Write-Error "target not found: $TargetPath"
    exit 1
}

# 主逻辑区（try-catch）

try {
    $result = Get-Item -LiteralPath $TargetPath -ErrorAction Stop
} catch {
    Write-Error "failed at main: $($_.Exception.Message)"
    exit 1
}

# 输出区（摘要+退出码）

Write-Output ("checked: " + $result.FullName)
exit 0
```
