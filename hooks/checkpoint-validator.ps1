# 云舒系统 Stop Hook - Checkpoint Validator
# 官方规范：stdin JSON {session_id, hook_event_name, stop_hook_active, loop_count, last_assistant_message, cwd}
#           stdout JSON {"decision":"block","reason":"..."} 阻断；exit 0 允许停止
$ErrorActionPreference = 'SilentlyContinue'
. "$PSScriptRoot\yunshu-hook-lib.ps1"

try {
    # 1. 读取 stdin JSON
    $stdin = [Console]::In.ReadToEnd()
    $inputData = $null
    $lastMessage = $null

    if ($stdin) {
        try {
            $inputData = $stdin | ConvertFrom-Json
            $lastMessage = $inputData.last_assistant_message
        } catch { }
    }

    # 2. Resolve paths relative to the hook install, while state follows the active project cwd.
    $paths = Get-YunshuHookPaths -InputData $inputData
    Write-YunshuLog -Paths $paths -Message "checkpoint-validator.ps1 TRIGGERED | loop_count=$($inputData.loop_count) | project=$($paths.ProjectRoot)"

    # 3. 检查云舒系统是否启用
    $yunshuEnabled = Test-YunshuStateFlag -Paths $paths -Name 'YUNSHU_ENABLED'

    # 未启用则允许停止
    if (-not $yunshuEnabled) {
        Write-YunshuLog -Paths $paths -Message "checkpoint-validator: Yunshu not enabled, allowing"
        exit 0
    }

    # 3.5 读取激活级别（元优化 2026-07-09：L1轻量/L2标准/L3 Loop）
    $yunshuLevel = Get-YunshuStateValue -Paths $paths -Name 'YUNSHU_LEVEL'
    if (-not $yunshuLevel) { $yunshuLevel = 'L2' }  # 兼容旧状态文件：无LEVEL默认L2

    # 4.5 检查 .yunshu/ 目录是否存在（仅 L2/L3 要求，L1 轻量级不强制）
    if ($yunshuLevel -ne 'L1') {
        if (-not (Test-Path -LiteralPath $paths.YunshuDir)) {
            Write-YunshuLog -Paths $paths -Message "checkpoint-validator: BLOCKED - .yunshu/ directory missing (LEVEL=$yunshuLevel)"
            $reason = "[Yunshu] .yunshu/ directory NOT created at ANCHORED path: $($paths.YunshuDir) (LEVEL=$yunshuLevel requires .yunshu/). "
            $reason += "MUST DO FIRST: Use Write tool to create $($paths.YunshuDir)\context-ledger.md (Write auto-creates parent dirs). "
            $reason += "L2/L3 tasks MUST have .yunshu/ with spec-0.md + round-N-actual.md at the ANCHORED path. "
            $reason += "DO NOT create .yunshu/ in temp dirs or any other location. Use the ANCHORED absolute path above. "
            $reason += "If task is actually simple, set YUNSHU_LEVEL=L1 in .trae/yunshu-state.env."
            Write-Output (New-YunshuBlockResult -Reason $reason)
            exit 0
        }
    } else {
        Write-YunshuLog -Paths $paths -Message "checkpoint-validator: LEVEL=L1, skip .yunshu/ check"
    }

    # 4. 检查 last_assistant_message 中是否包含 [CP]
    $hasCheckpoint = $false

    if ($lastMessage -and $lastMessage -match '\[CP') {
        $hasCheckpoint = $true
    }

    # Fallback: 检查最近的 round-N-actual.md
    if (-not $hasCheckpoint) {
        if (Test-Path -LiteralPath $paths.YunshuDir) {
            $actualFiles = Get-ChildItem $paths.YunshuDir -Filter 'round-*-actual.md' -ErrorAction SilentlyContinue | Sort-Object Name -Descending | Select-Object -First 1
            if ($actualFiles) {
                $actualContent = Get-Content -LiteralPath $actualFiles[0].FullName -Raw -Encoding UTF8
                if ($actualContent -match '\[CP\]') {
                    $hasCheckpoint = $true
                }
            }
        }
    }

    # 5. 缺少 [CP] -> 阻断
    if (-not $hasCheckpoint) {
        Write-YunshuLog -Paths $paths -Message "checkpoint-validator: BLOCKED - No [CP] found"
        $reason = "[Yunshu CP] No [CP] found in output. "
        $reason += "Add [CP] checkpoint. Format: [CP] Mode:Explorer/Manager/Firefighter | Blending:yes/no | Decision:continue/switch/redefine | [FP] generation self-check | [AR] verification self-check"
        Write-Output (New-YunshuBlockResult -Reason $reason)
        exit 0
    }

    # 6. 通过
    Write-YunshuLog -Paths $paths -Message "checkpoint-validator: [CP] found, allowing"
    exit 0
} catch {
    $paths = Get-YunshuHookPaths -InputData $inputData
    Write-YunshuLog -Paths $paths -Message "checkpoint-validator ERROR: $($_.Exception.Message)"
}
exit 0




