# 云舒系统连接器层 - 统一调用接口（Phase 3）
#
# 功能：提供统一的 Invoke-YunshuConnector 接口，封装 gh-cli / lark-cli / WebSearch
#
# 设计原则：
#   1. 错误隔离：单个连接器失败不影响其他连接器
#   2. 凭证安全：不硬编码凭证
#   3. 可观测：所有调用记录到 .yunshu/connector-log.jsonl
#   4. 硬门禁集成：危险操作触发 hard-gate-validator.ps1
#
# 用法：
#   . "$PSScriptRoot\yunshu-connector.ps1"
#   $result = Invoke-YunshuConnector -Connector "gh-cli" -Operation "pr-list" -Params @{state="open"}

$ErrorActionPreference = 'SilentlyContinue'

# 脚本级变量：记录 hook 目录（dot-source 时 $MyInvocation.MyCommand.Path 可能为空）
$script:ConnectorScriptPath = $PSCommandPath
if (-not $script:ConnectorScriptPath) { $script:ConnectorScriptPath = $MyInvocation.MyCommand.Path }
if (-not $script:ConnectorScriptPath) { $script:ConnectorScriptPath = Join-Path $PWD 'yunshu-connector.ps1' }
$script:HookDir = Split-Path -Parent $script:ConnectorScriptPath
$script:TraeDir = Split-Path -Parent $script:HookDir
$script:ProjectRoot = Split-Path -Parent $script:TraeDir

# ============================================================
# 工具函数
# ============================================================

function Get-YunshuConnectorPaths {
    param($InputData)
    # 复用 yunshu-hook-lib.ps1 的路径解析
    if (Get-Command Get-YunshuHookPaths -ErrorAction SilentlyContinue) {
        return Get-YunshuHookPaths -InputData $InputData
    }
    # 兜底：使用脚本级变量（避免 $MyInvocation.MyCommand.Path 为空）
    return @{
        ProjectRoot = $script:ProjectRoot
        TraeDir = $script:TraeDir
        HooksDir = $script:HookDir
        YunshuDir = Join-Path $script:ProjectRoot '.yunshu'
    }
}

function Write-ConnectorLog {
    param(
        [string]$Connector,
        [string]$Operation,
        [string]$Status,
        [int]$DurationMs = 0,
        [string]$ResultSummary = "",
        [string]$Error = ""
    )
    $paths = Get-YunshuConnectorPaths
    $logPath = Join-Path $paths.YunshuDir 'connector-log.jsonl'
    $logDir = Split-Path -Parent $logPath
    if (-not (Test-Path $logDir)) { New-Item -ItemType Directory -Path $logDir -Force | Out-Null }

    $entry = @{
        timestamp = (Get-Date -Format 'yyyy-MM-ddTHH:mm:ss')
        connector = $Connector
        operation = $Operation
        status = $Status
        duration_ms = $DurationMs
        result_summary = $ResultSummary
        error = $Error
    }
    $line = $entry | ConvertTo-Json -Compress
    Add-Content -Path $logPath -Value $line -Encoding UTF8
}

function Test-ConnectorAvailable {
    param([string]$Connector)
    switch ($Connector) {
        "gh-cli" {
            $cmd = Get-Command gh -ErrorAction SilentlyContinue
            if (-not $cmd) { return @{available=$false; reason="gh-cli not installed"} }
            return @{available=$true}
        }
        "lark-cli" {
            $cmd = Get-Command lark-cli -ErrorAction SilentlyContinue
            if (-not $cmd) { return @{available=$false; reason="lark-cli not installed"} }
            return @{available=$true}
        }
        "websearch" { return @{available=$true} }  # TRAE 内置
        "webfetch" { return @{available=$true} }   # TRAE 内置
        default { return @{available=$false; reason="unknown connector: $Connector"} }
    }
}

function Test-HardGateOperation {
    param(
        [string]$Connector,
        [string]$Operation
    )
    # 硬门禁操作清单
    $hardGateOps = @(
        @{connector="gh-cli"; operation="pr-merge"; gate="PR_MERGE"},
        @{connector="gh-cli"; operation="pr-close"; gate="PR_MERGE"},
        @{connector="gh-cli"; operation="release-create"; gate="EXTERNAL_RELEASE"},
        @{connector="gh-cli"; operation="workflow-run"; gate="EXTERNAL_RELEASE"},
        @{connector="gh-cli"; operation="git-push"; gate="PR_MERGE"}
    )
    foreach ($op in $hardGateOps) {
        if ($op.connector -eq $Connector -and $op.operation -eq $Operation) {
            return @{is_hard_gate=$true; gate_type=$op.gate}
        }
    }
    return @{is_hard_gate=$false}
}

# ============================================================
# GitHub 连接器
# ============================================================

function Invoke-GhCliConnector {
    param(
        [string]$Operation,
        [hashtable]$Params = @{},
        [switch]$DryRun
    )

    switch ($Operation) {
        "pr-list" {
            $state = if ($Params.state) { $Params.state } else { "open" }
            $cmd = "gh pr list --state $state --json number,title,author,updatedAt"
            if ($DryRun) { return @{dry_run=$true; command=$cmd} }
            $result = & gh pr list --state $state --json number,title,author,updatedAt 2>&1
            return @{success=$LASTEXITCODE -eq 0; result=$result; command=$cmd}
        }
        "pr-view" {
            $number = $Params.number
            if (-not $number) { return @{success=$false; error="number required"} }
            $cmd = "gh pr view $number --json title,body,reviews,statusCheckRollup"
            if ($DryRun) { return @{dry_run=$true; command=$cmd} }
            $result = & gh pr view $number --json title,body,reviews,statusCheckRollup 2>&1
            return @{success=$LASTEXITCODE -eq 0; result=$result; command=$cmd}
        }
        "pr-create" {
            $title = $Params.title
            $body = $Params.body
            if (-not $title) { return @{success=$false; error="title required"} }
            $cmd = "gh pr create --title `"$title`" --body `"$body`""
            if ($DryRun) { return @{dry_run=$true; command=$cmd} }
            $result = & gh pr create --title $title --body $body 2>&1
            return @{success=$LASTEXITCODE -eq 0; result=$result; command=$cmd}
        }
        "pr-merge" {
            # 硬门禁操作：调用前应已由 hard-gate-validator.ps1 阻断
            $number = $Params.number
            if (-not $number) { return @{success=$false; error="number required"} }
            $cmd = "gh pr merge $number"
            if ($DryRun) { return @{dry_run=$true; command=$cmd} }
            $result = & gh pr merge $number 2>&1
            return @{success=$LASTEXITCODE -eq 0; result=$result; command=$cmd}
        }
        "issue-list" {
            $state = if ($Params.state) { $Params.state } else { "open" }
            $cmd = "gh issue list --state $state"
            if ($DryRun) { return @{dry_run=$true; command=$cmd} }
            $result = & gh issue list --state $state 2>&1
            return @{success=$LASTEXITCODE -eq 0; result=$result; command=$cmd}
        }
        "issue-view" {
            $number = $Params.number
            if (-not $number) { return @{success=$false; error="number required"} }
            $cmd = "gh issue view $number"
            if ($DryRun) { return @{dry_run=$true; command=$cmd} }
            $result = & gh issue view $number 2>&1
            return @{success=$LASTEXITCODE -eq 0; result=$result; command=$cmd}
        }
        "release-list" {
            $cmd = "gh release list"
            if ($DryRun) { return @{dry_run=$true; command=$cmd} }
            $result = & gh release list 2>&1
            return @{success=$LASTEXITCODE -eq 0; result=$result; command=$cmd}
        }
        default {
            return @{success=$false; error="unknown operation: $Operation"}
        }
    }
}

# ============================================================
# Lark 连接器
# ============================================================

function Invoke-LarkCliConnector {
    param(
        [string]$Operation,
        [hashtable]$Params = @{},
        [switch]$DryRun
    )

    # 检查 token 状态
    $whoamiResult = & lark-cli whoami --json 2>$null | Out-String
    if ($whoamiResult -match '"available"\s*:\s*false' -or $whoamiResult -match '"tokenStatus"\s*:\s*"(expired|unknown|invalid)"') {
        return @{success=$false; error="lark-cli token expired or unavailable"; whoami=$whoamiResult.Substring(0, [Math]::Min(200, $whoamiResult.Length))}
    }

    switch ($Operation) {
        "messages-send" {
            $chatId = $Params.chat_id
            $text = $Params.text
            if (-not $chatId -or -not $text) { return @{success=$false; error="chat_id and text required"} }
            $cmd = "lark-cli im +messages-send --chat-id $chatId --text `"$text`""
            if ($DryRun) { return @{dry_run=$true; command=$cmd} }
            $result = & lark-cli im +messages-send --chat-id $chatId --text $text 2>&1
            return @{success=$LASTEXITCODE -eq 0; result=$result; command=$cmd}
        }
        "chat-messages-list" {
            $chatId = $Params.chat_id
            if (-not $chatId) { return @{success=$false; error="chat_id required"} }
            $cmd = "lark-cli im +chat-messages-list --chat-id $chatId"
            if ($DryRun) { return @{dry_run=$true; command=$cmd} }
            $result = & lark-cli im +chat-messages-list --chat-id $chatId 2>&1
            return @{success=$LASTEXITCODE -eq 0; result=$result; command=$cmd}
        }
        "chat-members-list" {
            $chatId = $Params.chat_id
            if (-not $chatId) { return @{success=$false; error="chat_id required"} }
            $cmd = "lark-cli im +chat-members-list --chat-id $chatId"
            if ($DryRun) { return @{dry_run=$true; command=$cmd} }
            $result = & lark-cli im +chat-members-list --chat-id $chatId 2>&1
            return @{success=$LASTEXITCODE -eq 0; result=$result; command=$cmd}
        }
        "chat-create" {
            $name = $Params.name
            if (-not $name) { return @{success=$false; error="name required"} }
            $cmd = "lark-cli im +chat-create --name $name"
            if ($DryRun) { return @{dry_run=$true; command=$cmd} }
            $result = & lark-cli im +chat-create --name $name 2>&1
            return @{success=$LASTEXITCODE -eq 0; result=$result; command=$cmd}
        }
        "calendar-list" {
            $cmd = "lark-cli calendar +list"
            if ($DryRun) { return @{dry_run=$true; command=$cmd} }
            $result = & lark-cli calendar +list 2>&1
            return @{success=$LASTEXITCODE -eq 0; result=$result; command=$cmd}
        }
        "task-list" {
            $cmd = "lark-cli task +list"
            if ($DryRun) { return @{dry_run=$true; command=$cmd} }
            $result = & lark-cli task +list 2>&1
            return @{success=$LASTEXITCODE -eq 0; result=$result; command=$cmd}
        }
        default {
            return @{success=$false; error="unknown operation: $Operation"}
        }
    }
}

# ============================================================
# 统一调用接口
# ============================================================

function Invoke-YunshuConnector {
    param(
        [Parameter(Mandatory=$true)]
        [ValidateSet("gh-cli", "lark-cli", "websearch", "webfetch")]
        [string]$Connector,

        [Parameter(Mandatory=$true)]
        [string]$Operation,

        [Parameter(Mandatory=$false)]
        [hashtable]$Params = @{},

        [Parameter(Mandatory=$false)]
        [switch]$DryRun
    )

    $startTime = Get-Date

    # 1. 检查连接器可用性
    $availResult = Test-ConnectorAvailable -Connector $Connector
    if (-not $availResult.available) {
        Write-ConnectorLog -Connector $Connector -Operation $Operation -Status "failed" -Error $availResult.reason
        return @{success=$false; error=$availResult.reason}
    }

    # 2. 检查硬门禁
    $gateResult = Test-HardGateOperation -Connector $Connector -Operation $Operation
    if ($gateResult.is_hard_gate -and -not $DryRun) {
        $gateType = $gateResult.gate_type
        Write-ConnectorLog -Connector $Connector -Operation $Operation -Status "blocked" -Error "hard gate: $gateType"
        return @{
            success=$false
            blocked=$true
            gate_type=$gateType
            error="🛑 硬门禁触发：$gateType 操作需人工确认。请检查 .yunshu/pending-gate.md"
        }
    }

    # 3. 执行操作
    try {
        switch ($Connector) {
            "gh-cli" {
                $result = Invoke-GhCliConnector -Operation $Operation -Params $Params -DryRun:$DryRun
            }
            "lark-cli" {
                $result = Invoke-LarkCliConnector -Operation $Operation -Params $Params -DryRun:$DryRun
            }
            "websearch" {
                # WebSearch/WebFetch 由 TRAE 内置工具调用，这里只做日志记录
                $result = @{success=$true; result="websearch/webfetch are TRAE built-in tools, call directly"; command="TRAE built-in"}
            }
            "webfetch" {
                $result = @{success=$true; result="webfetch is TRAE built-in tool, call directly"; command="TRAE built-in"}
            }
        }

        $duration = ((Get-Date) - $startTime).TotalMilliseconds

        # 4. 记录日志
        $status = if ($result.success) { "success" } else { "failed" }
        $error_msg = if ($result.error) { $result.error } else { "" }
        $summary = if ($result.result) { ($result.result | Out-String).Substring(0, [Math]::Min(200, ($result.result | Out-String).Length)) } else { "" }

        Write-ConnectorLog -Connector $Connector -Operation $Operation -Status $status -DurationMs $duration -ResultSummary $summary -Error $error_msg

        return $result
    } catch {
        $duration = ((Get-Date) - $startTime).TotalMilliseconds
        Write-ConnectorLog -Connector $Connector -Operation $Operation -Status "error" -DurationMs $duration -Error $_.Exception.Message
        return @{success=$false; error=$_.Exception.Message}
    }
}

# ============================================================
# 导出函数（仅在模块模式下导出，脚本 dot-source 时跳过）
# ============================================================

if ($MyInvocation.MyCommand.CommandType -eq 'ExternalScript') {
    # 作为脚本 dot-source 时不导出（函数已在当前 scope 可用）
} else {
    try { Export-ModuleMember -Function Invoke-YunshuConnector, Write-ConnectorLog, Test-ConnectorAvailable, Test-HardGateOperation -ErrorAction SilentlyContinue } catch {}
}
