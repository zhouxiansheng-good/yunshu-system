# 云舒系统 UserPromptSubmit Hook
# 官方规范：stdin JSON {session_id, hook_event_name, prompt, cwd, workspace_roots}
#           stdout 纯文本 -> 作为附加上下文注入模型
# 注意：UserPromptSubmit 事件不注入 $TRAE_ENV_FILE，需用固定状态文件传递状态
$ErrorActionPreference = 'SilentlyContinue'
. "$PSScriptRoot\yunshu-hook-lib.ps1"

try {
    # 1. 读取 stdin JSON
    $stdin = [Console]::In.ReadToEnd()
    $inputData = $null
    $prompt = $null

    if ($stdin) {
        try {
            $inputData = $stdin | ConvertFrom-Json
            $prompt = $inputData.prompt
        } catch { }
    }

    # 2. Resolve paths relative to the hook install, while state follows the active project cwd.
    $paths = Get-YunshuHookPaths -InputData $inputData
    $promptLength = if ($prompt) { $prompt.Length } else { 0 }
    Write-YunshuLog -Paths $paths -Message "prompt-analyzer.ps1 TRIGGERED | prompt length=$promptLength | project=$($paths.ProjectRoot) | hook=$($paths.HookDir) | skill=$($paths.SkillRoot)"

    # 3. 复杂度分析
    $triggerPhrases = @('使用云舒系统', '云舒系统', '启动云舒', '用云舒', 'use yunshu', 'start yunshu')

    $complexKeywords = @(
        '分析', '设计', '策略', '规划', '方案', '对比', '评估', '优化', '重构',
        '证明', '推导', '架构', '权衡', '取舍', '平衡', '多步', '复杂', '深入',
        '因果', '影响', '机制', '原理', '为什么', '如何解决', '调研',
        '开发', '实现', '部署', '调试', '修复', '测试', '验收', '交付',
        '代码审查', '合规', '安全编码', '数据库迁移', '回滚', 'checkpoint',
        '恢复', '苏格拉底', '追问', '任务卡', '主要矛盾', '领域引导',
        '排版', '配色', '动效', '可访问性', '响应式', '设计系统', '品牌设计',
        '配图', '提示词', '生图', '海报生成', '头像生成', '产品图',
        'analyze', 'design', 'strategy', 'plan', 'compare', 'evaluate', 'optimize',
        'architect', 'tradeoff', 'investigate', 'breakdown', 'implement', 'debug',
        'deploy', 'review', 'compliance', 'security', 'refactor', 'recover',
        'typography', 'color scheme', 'animation', 'accessibility', 'a11y',
        'image prompt', 'illustration', 'thumbnail', 'poster design'
    )

    $simpleKeywords = @(
        '等于几', '是什么意思', '怎么拼写', '翻译', '定义', '格式化',
        '重命名', '注释', '1+1', 'hello world', '等于', '计算'
    )

    $stepKeywords = @('第一步', '第二步', '首先', '然后', '接着', '最后', '阶段', '步骤', 'step', 'phase')

    $isSimple = $false
    $isComplex = $false
    $isTriggered = $false

    if ($prompt) {
        foreach ($phrase in $triggerPhrases) {
            if ($prompt -like "*$phrase*") { $isTriggered = $true; break }
        }

        foreach ($kw in $simpleKeywords) {
            if ($prompt -like "*$kw*") { $isSimple = $true; break }
        }

        if (-not $isSimple) {
            foreach ($kw in $complexKeywords) {
                if ($prompt -like "*$kw*") { $isComplex = $true; break }
            }
            $stepCount = 0
            foreach ($kw in $stepKeywords) {
                if ($prompt -like "*$kw*") { $stepCount++ }
            }
            if ($stepCount -ge 2) { $isComplex = $true }
            if ($prompt.Length -gt 200) { $isComplex = $true }
        }

        if ($isTriggered) { $isComplex = $true; $isSimple = $false }
    }

    # 4. 写入固定状态文件（UserPromptSubmit 不能写 $TRAE_ENV_FILE）
    # === 元优化 2026-07-09：默认启用云舒系统（与用户规则7对齐：任何任务都主动使用）===
    # 仅"单步纯信息检索"才禁用；其余任务分级激活 L1/L2/L3
    $loopKeywords = @(
        '全栈', '完整开发', '从零开始', '复刻', '1:1还原', '高保真', '重构整个',
        '迁移', '多阶段', '分阶段', 'full-stack', 'complete rebuild', 'migration',
        '仿制', '还原', 'clone', '游戏开发', '开发游戏', '网页游戏', 'web game',
        '构建系统', '开发平台', '构建平台', '完整实现', '从零构建',
        'develop a game', 'build a system', 'build a platform', 'replicate'
    )
    $isLoopWorthy = $false
    foreach ($kw in $loopKeywords) {
        if ($prompt -like "*$kw*") { $isLoopWorthy = $true; break }
    }
    if ($prompt.Length -gt 500) { $isLoopWorthy = $true }

    # 纯信息检索判断：单步 + 简单关键词 + 非触发词 + 非复杂 + 非 Loop
    $isPureLookup = $isSimple -and -not $isComplex -and -not $isTriggered -and -not $isLoopWorthy

    # 分级：L1轻量(简单任务仅[CP]) / L2标准(完整云舒流程) / L3 Loop(八阶段)
    $level = 'L1'
    $loopFlag = 'false'
    if ($isTriggered -or $isComplex) { $level = 'L2' }
    if ($isLoopWorthy) { $level = 'L3'; $loopFlag = 'true' }

    if ($isPureLookup) {
        Set-YunshuState -Paths $paths -Lines @('YUNSHU_ENABLED=false', 'YUNSHU_LOOP_MODE=false', 'YUNSHU_LEVEL=NONE')
        Write-YunshuLog -Paths $paths -Message "prompt-analyzer: pure lookup, YUNSHU_ENABLED=false"
    } else {
        Set-YunshuState -Paths $paths -Lines @('YUNSHU_ENABLED=true', "YUNSHU_LOOP_MODE=$loopFlag", "YUNSHU_LEVEL=$level")
        Write-YunshuLog -Paths $paths -Message "prompt-analyzer: LEVEL=$level, trigger=$isTriggered, simple=$isSimple, complex=$isComplex, loop_worthy=$isLoopWorthy, YUNSHU_ENABLED=true"
    }

    # 5. 输出附加上下文（纯文本 -> 注入模型）
    if (-not $isPureLookup) {
        $output = @()
        $output += '[Yunshu System Activated]'
        $output += "YUNSHU ACTIVE. LEVEL=$level"
        $output += '---'
        $output += 'MANDATORY FIRST STEP: Read 记忆/ folder (短期记忆.md, 长期记忆.md, 永久记忆.md) if exists. User rule: every conversation starts with reading memory.'
        $output += '---'
        if ($level -eq 'L1') {
            # L1 轻量：仅 [CP] 检查点，不强制 .yunshu/
            $output += '--- L1 Lightweight (simple task) ---'
            $output += 'Use [CP] checkpoint after task completion.'
            $output += 'Format: [CP] Mode:Explorer/Manager/Firefighter | Blending:yes/no | Decision:continue/switch/redefine'
            $output += 'No .yunshu/ required for L1. No spec-0/round-N-actual required.'
            $output += 'If task grows complex, upgrade to L2 (invoke yunshu-system Skill).'
            $output += '---'
        } else {
            # L2 标准 / L3 Loop：完整云舒流程
            $output += 'MUST DO FIRST (before any task work): Create .yunshu/ directory + write .yunshu/context-ledger.md (Write tool auto-creates parent dirs). No .yunshu/ = checkpoint-validator BLOCKS.'
            $output += '---'
            $output += 'MANDATORY: Invoke Skill tool with name "yunshu-system" to load full system context.'
            $output += '---'
            $output += 'Roles: Explorer(10) Manager(6) Firefighter(4) | Load: roles/explorer.md, roles/manager.md, roles/firefighter.md'
            $output += '---'
            $output += 'Meta-Behaviors:'
            $output += '1. SurfaceAssumptions 2. ManageConfusion 3. PushBack 4. EnforceSimplicity 5. ScopeDiscipline 6. VerifyDontAssume 7. FirstPrinciples[FP] 8. AdversarialReview[AR] 9. Inversion[INV] 10. SecondOrder[2nd]'
            $output += '---'
            $output += 'ACTION REQUIRED in 1-clarify: Read domain-templates/_index.md to match task domain BEFORE clarification'
            $output += 'Domain templates: domain-templates/ | game(rts/rpg/rpg-turn-based/fps), web(web-app/landing-page), software(cli-tool/api-service), data(data-analysis), design(web-ui), visual(content-illustration)'
            $output += 'After matching: load _base.md + subclass.md -> merge dimension checklist'
            $output += '---'
            $output += 'Modular capabilities: modules/ (search/file-ops/browser/github/lark)'
            $output += 'Each module has providers/ for third-party skill specialization.'
            $output += 'Infrastructure: infrastructure/connectors.md (gh-cli/lark-cli/WebSearch unified spec)'
            $output += 'Reference checklists (references/): security / observability / performance / testing-patterns'
            $output += 'done_contract fields: visual_standard / animation_standard / audio_standard / observable_evidence / anti_placeholder / asset_dependency / fp_derivation / ar_review / inv_check / 2nd_check'
            $output += '---'
            $output += 'Pre-execute: 2.5-rehearse -> .yunshu/rehearsal-N.md (how-to, no code) -> reviewer sub-Agent -> loop until pass (core/rehearsal.md)'
            $output += 'Post-task: 6-evolve -> .yunshu/workflows/ (core/workflow-evolution.md)'
            $output += '---'
            if ($level -eq 'L3') {
                $output += '--- L3 Loop ---'
                $output += 'LOOP ACTIVE: spec-0.md -> round-N-plan.md -> round-N-actual.md | Max 3 tasks/round | Write round-N-actual.md BEFORE completing'
                $output += '---'
                $output += 'Maker/Checker HARD GATE:'
                $output += '  After writing round-N-actual.md, launch Checker sub-agent via Task tool'
                $output += '  Checker = Perfectionist Reviewer, must output "## Checker 审查" with "通过" status'
                $output += '  No Checker approval = round blocked'
            } else {
                $output += '--- L2 Standard ---'
                $output += 'Use full Yunshu flow: 1-clarify -> 2-plan -> 2.5-rehearse -> 3-execute -> 4-accept -> 5-deliver -> 6-evolve'
                $output += 'Assess Loop need in 1-clarify (Hook heuristic is coarse).'
                $output += 'Loop signals: Game dev / full-stack / 10+ files / asset creation / 200K context exhaustion'
                $output += 'Activate Loop manually: write spec-0.md + set YUNSHU_LOOP_MODE=true + YUNSHU_LEVEL=L3'
            }
            $output += '---'
        }
        $output += 'Output [CP] checkpoints after each phase.'
        $output += '[CP] standard/deep includes [FP] generation self-check + [AR] verification self-check.'
        $output += 'Stop hook BLOCKS if [CP] missing (L2/L3 also blocks on missing .yunshu/ + round-N-actual.md).'

        ($output -join "`n") | Write-Output
    }
} catch {
    $paths = Get-YunshuHookPaths -InputData $inputData
    Write-YunshuLog -Paths $paths -Message "prompt-analyzer ERROR: $($_.Exception.Message)"
}
exit 0




