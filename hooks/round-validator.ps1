# 云舒系统 Stop Hook - Round Validator
# 官方规范：stdin JSON {session_id, hook_event_name, stop_hook_active, loop_count, last_assistant_message, cwd}
#           stdout JSON {"decision":"block","reason":"..."} 阻断；exit 0 允许停止
# 验证：1. Loop模式下 round-N-actual.md 存在  2. 包含 "## Checker 审查" 且"通过"
$ErrorActionPreference = 'SilentlyContinue'
. "$PSScriptRoot\yunshu-hook-lib.ps1"

try {
    # 1. 读取 stdin JSON
    $stdin = [Console]::In.ReadToEnd()
    $inputData = $null

    if ($stdin) {
        try { $inputData = $stdin | ConvertFrom-Json } catch { }
    }

    # 2. Resolve paths relative to the hook install, while state follows the active project cwd.
    $paths = Get-YunshuHookPaths -InputData $inputData
    Write-YunshuLog -Paths $paths -Message "round-validator.ps1 TRIGGERED | loop_count=$($inputData.loop_count) | project=$($paths.ProjectRoot)"

    # 3. 检查 Loop 模式是否启用
    $loopMode = Test-YunshuStateFlag -Paths $paths -Name 'YUNSHU_LOOP_MODE'

    # 非 Loop 模式则允许停止
    if (-not $loopMode) {
        Write-YunshuLog -Paths $paths -Message "round-validator: Loop mode not enabled, allowing"
        exit 0
    }

    # 4. 检查 .yunshu/ 目录（Loop模式下不存在 = 留底缺失，阻断）
    if (-not (Test-Path -LiteralPath $paths.YunshuDir)) {
        Write-YunshuLog -Paths $paths -Message "round-validator: BLOCKED - .yunshu/ directory missing in Loop mode"
        $reason = "[Yunshu Loop] .yunshu/ directory NOT created. "
        $reason += "MUST DO FIRST: Use Write tool to create .yunshu/spec-0.md (Write auto-creates parent dirs). "
        $reason += "Loop mode requires .yunshu/ with spec-0.md + round-N-plan.md + round-N-actual.md."
        Write-Output (New-YunshuBlockResult -Reason $reason)
        exit 0
    }

    # 6. 检查 spec-0.md DoD 是否全部完成
    $spec0Path = Join-Path $paths.YunshuDir 'spec-0.md'
    if (-not (Test-Path -LiteralPath $spec0Path)) {
        Write-YunshuLog -Paths $paths -Message "round-validator: BLOCKED - spec-0.md missing"
        $reason = "[Yunshu Loop] spec-0.md missing. Write .yunshu/spec-0.md before completing a Loop task."
        Write-Output (New-YunshuBlockResult -Reason $reason)
        exit 0
    }

    $spec0Content = Get-Content -LiteralPath $spec0Path -Raw -Encoding UTF8
    # 6.1 最小内容校验：spec-0.md 必须含 DoD 完成标准标题，否则视为无效
    if ($spec0Content -notmatch 'DoD完成标准') {
        Write-YunshuLog -Paths $paths -Message "round-validator: BLOCKED - spec-0.md missing 'DoD完成标准' section"
        $reason = "[Yunshu Loop] spec-0.md is invalid: missing 'DoD完成标准' section. Write proper spec-0.md with DoD + task breakdown."
        Write-Output (New-YunshuBlockResult -Reason $reason)
        exit 0
    }

    # 5. 查找最新的 round-N-plan.md。即使 DoD 全勾选，也要求最后一轮 actual+Checker 留底。
    $planFiles = Get-ChildItem $paths.YunshuDir -Filter 'round-*-plan.md' -ErrorAction SilentlyContinue | Sort-Object Name -Descending
    if ($planFiles.Count -eq 0) {
        Write-YunshuLog -Paths $paths -Message "round-validator: BLOCKED - No round-N-plan.md in Loop mode"
        $reason = "[Yunshu Loop] Loop mode enabled but no round-N-plan.md exists. Write .yunshu/round-1-plan.md before executing."
        Write-Output (New-YunshuBlockResult -Reason $reason)
        exit 0
    }

    $latestPlan = $planFiles[0]
    $roundNum = $latestPlan.Name -replace 'round-(\d+)-plan\.md', '$1'

    # 7. 检查 round-N-actual.md 是否存在
    $actualFileName = "round-$roundNum-actual.md"
    $actualPath = Join-Path $paths.YunshuDir $actualFileName

    if (-not (Test-Path -LiteralPath $actualPath)) {
        Write-YunshuLog -Paths $paths -Message "round-validator: BLOCKED - $actualFileName missing"
        $reason = "[Yunshu Loop] round-$roundNum-plan.md found, round-$roundNum-actual.md missing. "
        $reason += "Write handoff doc: 1) done vs plan 2) files modified 3) completed/incomplete 4) placeholder markers 5) problems+solutions 6) [AR] adversarial self-review 7) next round 8) Checker review (## Checker 审查) with pass/reject"
        Write-Output (New-YunshuBlockResult -Reason $reason)
        exit 0
    }

    # 8. 检查 actual.md 内容长度
    $actualContent = Get-Content -LiteralPath $actualPath -Raw -Encoding UTF8
    if (-not $actualContent -or $actualContent.Trim().Length -le 50) {
        Write-YunshuLog -Paths $paths -Message "round-validator: BLOCKED - $actualFileName too short"
        $reason = "[Yunshu Loop] $actualFileName empty/too short. Write complete handoff doc."
        Write-Output (New-YunshuBlockResult -Reason $reason)
        exit 0
    }

    # 9. 检查 Checker 审查 section（完美主义者审查官）
    $hasCheckerReview = $false
    $checkerPassed = $false

    # Pattern 1: "## Checker 审查"
    if ($actualContent -match '(?s)##\s*Checker\s*审查') {
        $hasCheckerReview = $true
        if ($actualContent -match '(?s)##\s*Checker\s*审查.*?(通过|审查结果.*?通过|PASS|approved)') {
            $checkerPassed = $true
        }
    }

    # Pattern 2: 替代 heading
    if (-not $hasCheckerReview) {
        if ($actualContent -match '(?s)##\s*(完美主义者|审查官|验证者|Checker\s*Review)') {
            $hasCheckerReview = $true
            if ($actualContent -match '(?s)##\s*(完美主义者|审查官|验证者|Checker\s*Review).*?(通过|PASS|approved)') {
                $checkerPassed = $true
            }
        }
    }

    # 缺少 Checker 审查 -> 阻断
    if (-not $hasCheckerReview) {
        Write-YunshuLog -Paths $paths -Message "round-validator: BLOCKED - No Checker review in $actualFileName"
        $reason = "[Yunshu Loop] $actualFileName missing Checker review section.`n"
        $reason += "Launch Checker sub-agent via Task tool to review $actualFileName.`n"
        $reason += "Checker verifies: 1) done_contract items 2) no PH-XXX as done 3) verifiable evidence 4) no fake animations 5) DoD standards 6) [FP] first-principles derivation 7) [AR] adversarial hole-finding`n"
        $reason += "Append '## Checker 审查' with '通过' or '退回'.`n"
        $reason += "No Checker '通过' = round blocked."
        Write-Output (New-YunshuBlockResult -Reason $reason)
        exit 0
    }

    # Checker 审查存在但未通过 -> 阻断
    if (-not $checkerPassed) {
        Write-YunshuLog -Paths $paths -Message "round-validator: BLOCKED - Checker review did not pass in $actualFileName"
        $reason = "[Yunshu Loop] Checker review in $actualFileName did NOT pass.`n"
        $reason += "Fix issues and resubmit.`n"
        $reason += "Checker must output '通过' to complete round."
        Write-Output (New-YunshuBlockResult -Reason $reason)
        exit 0
    }

    # 10. 全部通过
    Write-YunshuLog -Paths $paths -Message "round-validator: All checks passed (actual.md + Checker passed), allowing"
    exit 0
} catch {
    $paths = Get-YunshuHookPaths -InputData $inputData
    Write-YunshuLog -Paths $paths -Message "round-validator ERROR: $($_.Exception.Message)"
}
exit 0




