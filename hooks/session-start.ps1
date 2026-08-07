# 云舒系统 SessionStart Hook
# 官方规范：stdin JSON {session_id, hook_event_name, source, cwd, workspace_roots}
#           stdout 纯文本 -> 作为附加上下文注入模型
#           $TRAE_ENV_FILE -> 写入环境变量供后续 Hook 使用
$ErrorActionPreference = 'SilentlyContinue'
. "$PSScriptRoot\yunshu-hook-lib.ps1"

try {
    # 1. 读取 stdin JSON
    $stdin = [Console]::In.ReadToEnd()
    $inputData = $null
    if ($stdin) {
        try { $inputData = $stdin | ConvertFrom-Json } catch { }
    }

    # 2. Resolve paths（路径锚定机制：锚定文件优先）
    $paths = Get-YunshuHookPaths -InputData $inputData
    $systemFile = Get-YunshuSkillFile -Paths $paths -RelativePath 'core\system.md'

    Write-YunshuLog -Paths $paths -Message "session-start.ps1 TRIGGERED | TRAE_ENV_FILE=$env:TRAE_ENV_FILE | project=$($paths.ProjectRoot) | hook=$($paths.HookDir) | skill=$($paths.SkillRoot)"

    # 2.5 路径自愈：检测并修复错误位置的 .yunshu/ 和 记忆/
    $repairResults = Repair-YunshuPaths -Paths $paths
    if ($repairResults -and $repairResults.Count -gt 0) {
        foreach ($r in $repairResults) {
            Write-YunshuLog -Paths $paths -Message "session-start PATH REPAIR: $r"
        }
    }

    # 3. 向 $TRAE_ENV_FILE 写入环境变量（官方机制，仅 SessionStart 可用）
    # === 元优化 2026-07-09：默认启用云舒系统（与用户规则7对齐）===
    # SessionStart 设默认值 L1（最轻量），UserPromptSubmit 会根据 prompt 重判分级
    if ($env:TRAE_ENV_FILE) {
        $envDir = Split-Path $env:TRAE_ENV_FILE -Parent
        if (Test-Path $envDir) {
            Set-Content -Path $env:TRAE_ENV_FILE -Value "YUNSHU_ENABLED=true`nYUNSHU_LEVEL=L1`nYUNSHU_LOOP_MODE=false" -Encoding UTF8
            Write-YunshuLog -Paths $paths -Message "session-start: wrote YUNSHU_ENABLED=true, LEVEL=L1 to TRAE_ENV_FILE"
        }
    }

    # 4. 同时写入固定状态文件（作为 fallback）
    Set-YunshuState -Paths $paths -Lines @('YUNSHU_ENABLED=true', 'YUNSHU_LOOP_MODE=false', 'YUNSHU_LEVEL=L1')

    # 4.5 检测项目根目录的"记忆/"文件夹（用户规则1：每次对话开始读记忆）
    $memoryDir = $paths.MemoryDir
    if (-not $memoryDir) { $memoryDir = Join-Path $paths.ProjectRoot '记忆' }
    $hasMemoryFolder = $false
    if (Test-Path -LiteralPath $memoryDir) {
        $memoryFiles = Get-ChildItem $memoryDir -Filter '*.md' -ErrorAction SilentlyContinue
        if ($memoryFiles) { $hasMemoryFolder = $true }
    }

    # 5. 输出系统上下文（纯文本 -> 注入模型）
    $output = @()
    $output += '[Yunshu System Loaded]'
    $output += "DEFAULT: YUNSHU_ENABLED=true, LEVEL=L1 (lightweight). UserPromptSubmit will re-grade based on prompt."

    # ============================================================
    # 路径锚定注入（让 AI 知道绝对路径，防止乱创建位置）
    # ============================================================
    $output += '---'
    $output += '[Yunshu Path Anchor - MANDATORY]'
    $output += "PROJECT_ROOT=$($paths.ProjectRoot)"
    $output += ".yunshu/ = $($paths.YunshuDir)\"
    $output += "记忆/ = $($paths.MemoryDir)\"
    $output += 'RULE: ALL spec documents (spec-0.md, round-N-plan.md, round-N-actual.md, rehearsal-N.md) MUST be written to the .yunshu/ path above.'
    $output += 'RULE: ALL memory files (短期记忆.md, 长期记忆.md, 永久记忆.md) MUST be written to the 记忆/ path above.'
    $output += 'RULE: DO NOT create .yunshu/ or 记忆/ in any other location (NOT in temp dirs, NOT in home dir).'
    $output += 'RULE: Use the ABSOLUTE paths above when calling Write/Read tools.'

    # 路径自愈报告
    if ($repairResults -and $repairResults.Count -gt 0) {
        $output += '---'
        $output += '[Yunshu Path Repair - AUTO-HEALED]'
        foreach ($r in $repairResults) {
            $output += "  REPAIR: $r"
        }
    }

    # 记忆文件夹提示（用户规则1：每次对话开始读记忆三文档）
    if ($hasMemoryFolder) {
        $output += '---'
        $output += 'MANDATORY FIRST ACTION (User Rule 1): Read 记忆/ folder files at the anchored path:'
        $output += "  - $($paths.MemoryDir)\短期记忆.md (current conversation log, max 20 entries)"
        $output += "  - $($paths.MemoryDir)\长期记忆.md (errors + recurring requests, max 20 entries)"
        $output += "  - $($paths.MemoryDir)\永久记忆.md (permanent memory, no limit)"
        $output += 'Use Read tool to read ALL THREE files BEFORE responding to user.'
        $output += 'If any file missing, create it with Write tool at the same path.'
    } else {
        $output += '---'
        $output += "User Rule 1: Create 记忆/ folder at $($paths.MemoryDir) with 短期记忆.md, 长期记忆.md, 永久记忆.md"
    }

    if ($systemFile -and (Test-Path -LiteralPath $systemFile)) {
        $content = Get-Content -LiteralPath $systemFile -Raw -Encoding UTF8
        $output += $content
    } else {
        $output += 'You are an execution system with meta-cognitive ability.'
        $output += 'Roles: Explorer(10) Manager(6) Firefighter(4) | Load: roles/explorer.md, roles/manager.md, roles/firefighter.md'
        $output += '[Self]: observe and lead all roles.'
        $output += 'Output [CP] checkpoint after each phase.'
        $output += '---'
        $output += 'Meta-Behaviors:'
        $output += '1. SurfaceAssumptions: state assumptions before implementing'
        $output += '2. ManageConfusion: stop on contradictions, name confusion, wait for clarity'
        $output += '3. PushBack: quantify downsides of bad ideas, propose alternatives'
        $output += '4. EnforceSimplicity: ask "simplest viable solution?" first'
        $output += '5. ScopeDiscipline: touch only what is asked, log out-of-scope issues'
        $output += '6. VerifyDontAssume: no framework code from memory, verify then cite'
        $output += '7. FirstPrinciples[FP]: break analogical reasoning, re-derive from irreducible facts "should this problem really be solved this way?"'
        $output += '8. AdversarialReview[AR]: attacker perspective, multi-agent, entry-to-crash, favor falsification'
        $output += '9. Inversion[INV]: assume plan fails, reverse-engineer death cause, avoid it (pre-implementation)'
        $output += '10. SecondOrder[2nd]: ask "then what?" at least 2 layers after each decision (chain reactions)'
        $output += '---'
        $output += 'Loop Protocol:'
        $output += '- spec chain: spec-0.md -> round-N-plan.md -> round-N-actual.md'
        $output += '- Max 3 tasks per round'
        $output += '- Maker/Checker HARD GATE: Checker sub-agent review actual.md'
        $output += '- Asset Registry in spec-0.md for multimedia tasks (AST-XXX tracking)'
        $output += '- Single-context tasks use [CP] only'
        $output += '---'
        $output += 'Domain templates: domain-templates/'
        $output += '1-clarify: read domain-templates/_index.md -> match task domain -> load _base.md + subclass.md'
        $output += '- game: rts / rpg / rpg-turn-based (high-fidelity replication) / fps'
        $output += '- web: web-app / landing-page'
        $output += '- software: cli-tool / api-service'
        $output += '- data: data-analysis'
        $output += '- design: web-ui (Open Design craft/ + design-systems/ integration)'
        $output += '- visual: content-illustration (ai-image-prompts 10K+ library integration)'
        $output += '---'
        $output += 'Modular capability layer: modules/'
        $output += '- search: web search (academic/code/legal/news/medical specialization via providers/)'
        $output += '- file-ops: file read/write/convert/list/search/move/delete (PDF/Excel/Word/image providers/)'
        $output += '- browser: navigate/click/type/screenshot/scrape/evaluate/wait/scroll (E2E/scraper/form providers/)'
        $output += '- github: repo/issue/pr/action/release/branch/commit/search (CI/CD/review/security providers/)'
        $output += '- lark: im/doc/sheet/base/calendar/task/drive/mail/wiki/vc (meeting-summary/daily-report/sync providers/)'
        $output += 'Add third-party skills to any module providers/ for automatic specialization.'
        $output += '---'
        $output += 'Infrastructure: infrastructure/connectors.md (unified connector spec: gh-cli/lark-cli/WebSearch)'
        $output += '---'
        $output += 'Reference Checklists (references/): security / observability / performance / testing-patterns'
        $output += 'done_contract fields: visual_standard / animation_standard / audio_standard / observable_evidence / anti_placeholder / asset_dependency / fp_derivation / ar_review'
    }

    $output += ''
    $output += '--- Hook Active ---'
    $output += 'SessionStart: Yunshu loaded.'
    $output += "MUST DO FIRST on complex tasks: Create .yunshu/ at $($paths.YunshuDir) + write context-ledger.md. No .yunshu/ = checkpoint-validator BLOCKS."
    $output += 'UserPromptSubmit -> activate on complex tasks.'
    $output += 'Stop hook -> validate [CP] + round-N-actual.md + Checker review.'
    $output += 'Pre-execute: 2.5-rehearse -> .yunshu/rehearsal-N.md -> reviewer sub-Agent -> loop until pass'
    $output += 'Post-task: 6-evolve -> .yunshu/workflows/'
    $output += '---'
    $output += 'Meta-Behaviors: SurfaceAssumptions / ManageConfusion / PushBack / EnforceSimplicity / ScopeDiscipline / VerifyDontAssume / FirstPrinciples[FP] / AdversarialReview[AR] / Inversion[INV] / SecondOrder[2nd]'
    $output += '[FP] First Principles: generation-side - break analogy, re-derive from basic facts. Trigger: clarify/plan/rootcause/selection'
    $output += '[AR] Adversarial Review: verification-side - attacker view, multi-agent, entry-to-crash, favor falsification. Trigger: deliver/launch/periodic-review'
    $output += '[INV] Inversion: planning-side - assume plan fails, reverse-engineer death cause. Trigger: plan-finalized/pre-implementation'
    $output += '[2nd] Second-Order: after each decision ask "then what?" at least 2 layers. Trigger: after-derivation/after-decision'
    $output += 'References: references/ (security / observability / performance / testing-patterns / mental-models)'

    ($output -join "`n") | Write-Output
    Write-YunshuLog -Paths $paths -Message "session-start: completed successfully"
} catch {
    $paths = Get-YunshuHookPaths -InputData $inputData
    Write-YunshuLog -Paths $paths -Message "session-start ERROR: $($_.Exception.Message)"
}
exit 0
