# 云舒系统 Hook 安装脚本
# 用法：
#   powershell -ExecutionPolicy Bypass -File .trae\hooks\install-yunshu.ps1
#   powershell -ExecutionPolicy Bypass -File .trae\hooks\install-yunshu.ps1 -Mode Absolute
#
# 默认生成相对 .trae 的命令，便于整个 .trae 目录迁移。若运行环境不支持相对
# hooks command，可用 -Mode Absolute 重新生成绝对路径版本。
[CmdletBinding()]
param(
    [ValidateSet('Relative', 'Absolute')]
    [string]$Mode = 'Relative',

    [string]$ProjectRoot
)

$ErrorActionPreference = 'Stop'

$scriptDir = $PSScriptRoot
if (-not $scriptDir) {
    $scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
}

$traeDir = Split-Path -Parent $scriptDir
if (-not $ProjectRoot) {
    $ProjectRoot = Split-Path -Parent $traeDir
}

$projectTraeDir = Join-Path $ProjectRoot '.trae'
$hooksDir = Join-Path $projectTraeDir 'hooks'
$skillsDir = Join-Path $projectTraeDir 'skills\yunshu-system'

Write-Host "项目根目录: $ProjectRoot"
Write-Host "TRAE目录: $projectTraeDir"
Write-Host "Hook目录: $hooksDir"
Write-Host "生成模式: $Mode"

$requiredScripts = @(
    'yunshu-hook-lib.ps1',
    'session-start.ps1',
    'prompt-analyzer.ps1',
    'checkpoint-validator.ps1',
    'hard-gate-validator.ps1',
    'round-validator.ps1'
)

foreach ($script in $requiredScripts) {
    $path = Join-Path $hooksDir $script
    if (-not (Test-Path -LiteralPath $path)) {
        throw "缺少必需的Hook脚本: $path"
    }
}

if (-not (Test-Path -LiteralPath (Join-Path $skillsDir 'SKILL.md'))) {
    Write-Warning "未找到 .trae\skills\yunshu-system\SKILL.md。Hook 仍会安装，但无法从项目内加载云舒手册。"
}

function New-HookCommand {
    param(
        [Parameter(Mandatory = $true)]
        [string]$ScriptName
    )

    if ($Mode -eq 'Relative') {
        # Relative to the project root / TRAE hook execution cwd in normal TRAE installs.
        return "powershell -ExecutionPolicy Bypass -NoProfile -File '.trae\hooks\$ScriptName'"
    }

    $absolute = Join-Path $hooksDir $ScriptName
    return "powershell -ExecutionPolicy Bypass -NoProfile -File '$absolute'"
}

$hooksConfig = [ordered]@{
    version = 1
    hooks = [ordered]@{
        SessionStart = @(
            [ordered]@{
                hooks = @(
                    [ordered]@{
                        type = 'command'
                        command = New-HookCommand -ScriptName 'session-start.ps1'
                        timeout = 30
                    }
                )
            }
        )
        UserPromptSubmit = @(
            [ordered]@{
                matcher = ''
                hooks = @(
                    [ordered]@{
                        type = 'command'
                        command = New-HookCommand -ScriptName 'prompt-analyzer.ps1'
                        timeout = 30
                    }
                )
            }
        )
        Stop = @(
            [ordered]@{
                loop_limit = 3
                hooks = @(
                    [ordered]@{
                        type = 'command'
                        command = New-HookCommand -ScriptName 'checkpoint-validator.ps1'
                        timeout = 30
                    }
                )
            },
            [ordered]@{
                loop_limit = 3
                hooks = @(
                    [ordered]@{
                        type = 'command'
                        command = New-HookCommand -ScriptName 'hard-gate-validator.ps1'
                        timeout = 30
                    }
                )
            },
            [ordered]@{
                loop_limit = 3
                hooks = @(
                    [ordered]@{
                        type = 'command'
                        command = New-HookCommand -ScriptName 'round-validator.ps1'
                        timeout = 30
                    }
                )
            }
        )
    }
}

$jsonPath = Join-Path $projectTraeDir 'hooks.json'
$json = $hooksConfig | ConvertTo-Json -Depth 10
Set-Content -LiteralPath $jsonPath -Value $json -Encoding UTF8

# 生成路径锚定文件（路径锚定机制：项目根绝对路径的唯⼀真相源）
$anchorPath = Join-Path $projectTraeDir 'yunshu-path-anchor.env'
$yunshuDir = Join-Path $ProjectRoot '.yunshu'
$memoryDir = Join-Path $ProjectRoot '记忆'
$anchorLines = @(
    '# 云舒系统路径锚定文件（唯一真相源）',
    "# 生成于 $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')",
    '# 所有 Hook 脚本通过此文件确定项目根目录的绝对路径',
    '# 禁止手动修改 - 禁止删除 - hard-gate-validator 保护',
    '',
    "YUNSHU_PROJECT_ROOT=$ProjectRoot",
    "YUNSHU_DIR=$yunshuDir",
    "MEMORY_DIR=$memoryDir"
)
Set-Content -LiteralPath $anchorPath -Value ($anchorLines -join "`n") -Encoding UTF8
Write-Host "路径锚定文件已生成: $anchorPath"

Write-Host ""
Write-Host "hooks.json 已生成: $jsonPath"
Write-Host "包含5个Hook: SessionStart, UserPromptSubmit, Stop(checkpoint-validator), Stop(hard-gate-validator), Stop(round-validator)"
Write-Host ""
Write-Host "迁移云舒系统时："
Write-Host "1. 复制 .trae\skills\yunshu-system\ 到目标 .trae\skills\yunshu-system\"
Write-Host "2. 复制 .trae\hooks\ 到目标 .trae\hooks\"
Write-Host "3. 在目标项目根目录运行: powershell -ExecutionPolicy Bypass -File .trae\hooks\install-yunshu.ps1"
Write-Host "4. 如果相对路径在目标 TRAE 中无效，再运行: powershell -ExecutionPolicy Bypass -File .trae\hooks\install-yunshu.ps1 -Mode Absolute"




