# 云舒系统 Stop Hook - Hard Gate Validator (Phase 2)
# 解决 P0-1（硬门禁软约束→强制阻断）+ P1-1（预算软约束→强制阻断）
#
# 官方规范：stdin JSON {session_id, hook_event_name, stop_hook_active, loop_count, last_assistant_message, cwd}
#           stdout JSON {"decision":"block","reason":"..."} 阻断；exit 0 允许停止
#
# 检测范围：
#   1. 硬门禁（所有模式强制阻断，不降级）：
#      - PR 合并：git merge / gh pr merge / gh pr close / git push (所有到 remote) / git pull origin main / git rebase + push
#      - 架构决策：受保护文件清单 + section 级关键词（新增/删除/重构/迁移 section）
#      - 对外发布：npm publish / docker push / docker build --push / kubectl apply / helm install / gh release create / pip publish / cargo publish / scp / rsync
#   2. 预算控制（仅 Loop 模式强制阻断，非 Loop 降级为警告）：
#      - 轮次 loop_count > 10
#
# 阻断动作：写 .yunshu/pending-gate.md（原子写入）+ 输出 New-YunshuBlockResult（TRAE 内置通知）
#
# 通知策略（Phase 2.5 最终方案：只用 TRAE 内置）：
#   - 放弃飞书 bot 通知（跨租户问题无法解决，详见永久记忆）
#   - 放弃飞书 user 通知（user_access_token 会过期，依赖外部）
#   - 改用 TRAE 内置通知：pending-gate.md 文件 + Hook reason 输出
#   - 下次会话 1-clarify 阶段，云舒检查 pending-gate.md 并优先提醒爸爸
#
# 已知限制：Hook stdin 只含 last_assistant_message，不含工具调用记录。
#          AI 可能在 RunCommand 里执行操作而不在 message 里声明。
#          缓解：AI 执行工具调用前通常声明意图，Hook 检测意图声明。
#          长期：等 TRAE 升级 Hook stdin 包含工具调用记录。

$ErrorActionPreference = 'SilentlyContinue'
. "$PSScriptRoot\yunshu-hook-lib.ps1"

try {
    # ============================================================
    # 1. 读取 stdin JSON
    # ============================================================
    $stdin = [Console]::In.ReadToEnd()
    $inputData = $null
    if ($stdin) {
        try { $inputData = $stdin | ConvertFrom-Json } catch { }
    }

    # ============================================================
    # 2. 解析路径
    # ============================================================
    $paths = Get-YunshuHookPaths -InputData $inputData
    Write-YunshuLog -Paths $paths -Message "hard-gate-validator.ps1 TRIGGERED | loop_count=$($inputData.loop_count) | project=$($paths.ProjectRoot)"

    # ============================================================
    # 3. 获取 last_assistant_message
    # ============================================================
    $lastMessage = ''
    if ($inputData -and $inputData.PSObject.Properties.Name -contains 'last_assistant_message') {
        $lastMessage = [string]$inputData.last_assistant_message
    }

    if ([string]::IsNullOrWhiteSpace($lastMessage)) {
        # 没有 message，无法检测，放行
        Write-YunshuLog -Paths $paths -Message "hard-gate-validator: No last_assistant_message, allowing"
        exit 0
    }

    # ============================================================
    # 4. 检查 Loop 模式
    # ============================================================
    $loopMode = Test-YunshuStateFlag -Paths $paths -Name 'YUNSHU_LOOP_MODE'

    # ============================================================
    # 5. 硬门禁检测（所有模式强制阻断，不降级）
    # ============================================================
    $hardGateViolation = $null

    # 5.1 PR 合并检测
    #     检测规则（P0-5 修复：扩展检测范围）：
    #     - git merge / gh pr merge / gh pr close
    #     - git push（所有到 remote，含裸 push，当前分支为 main 时 git push 无 main 后缀）
    #     - git pull origin main
    #     - git rebase + push（rebase 后通常需要 push，已被 git push 覆盖）
    $prMergePatterns = @(
        'git\s+merge\b',
        'gh\s+pr\s+merge\b',
        'gh\s+pr\s+close\b',
        'git\s+push\b',
        'git\s+pull\s+origin\s+main\b',
        'git\s+rebase\b'
    )
    foreach ($pattern in $prMergePatterns) {
        if ($lastMessage -match $pattern) {
            $hardGateViolation = "PR_MERGE: 检测到 PR 合并/推主分支操作 (pattern: $pattern)"
            Write-YunshuLog -Paths $paths -Message "hard-gate-validator: PR_MERGE detected (pattern: $pattern)"
            break
        }
    }

    # 5.2 架构决策检测（P0-1/2/3 修复：扩展检测范围）
    #     受保护文件清单（Hook 自我保护 + 架构文件）：
    #     - .trae/hooks/ 目录所有文件
    #     - .trae/hooks.json
    #     - .trae/skills/yunshu-system/ 下所有文件
    #     检测方式：
    #     - 文件级：last_message 提到受保护文件 + 修改意图关键词（Edit/Write/修改/更新/删除/新增/重构/迁移）
    #     - 内容级：section 级变更关键词（新增/删除/重构/迁移 section）
    if (-not $hardGateViolation) {
        $protectedFiles = @(
            # Hook 自保护
            '.trae\hooks\hard-gate-validator.ps1',
            '.trae\hooks\round-validator.ps1',
            '.trae\hooks\checkpoint-validator.ps1',
            '.trae\hooks\prompt-analyzer.ps1',
            '.trae\hooks\session-start.ps1',
            '.trae\hooks\yunshu-hook-lib.ps1',
            '.trae\hooks\install-yunshu.ps1',
            '.trae\hooks\yunshu-connector.ps1',
            '.trae\hooks.json',
            '.trae\yunshu-path-anchor.env',
            # 核心协议层
            '.trae\skills\yunshu-system\SKILL.md',
            '.trae\skills\yunshu-system\core\system.md',
            '.trae\skills\yunshu-system\core\anti-patterns.md',
            '.trae\skills\yunshu-system\core\checkpoint.md',
            '.trae\skills\yunshu-system\core\spec-templates.md',
            '.trae\skills\yunshu-system\core\rehearsal.md',
            '.trae\skills\yunshu-system\core\workflow-evolution.md',
            # skill-forge 内化层（自我维护/扩展/优化/验收）
            '.trae\skills\yunshu-system\core\skill-forge\_index.md',
            '.trae\skills\yunshu-system\core\skill-forge\principles.md',
            '.trae\skills\yunshu-system\core\skill-forge\build.md',
            '.trae\skills\yunshu-system\core\skill-forge\maintain.md',
            '.trae\skills\yunshu-system\core\skill-forge\recover.md',
            '.trae\skills\yunshu-system\core\skill-forge\review.md',
            # 角色层
            '.trae\skills\yunshu-system\roles\explorer.md',
            '.trae\skills\yunshu-system\roles\manager.md',
            '.trae\skills\yunshu-system\roles\firefighter.md',
            # Loop工程层
            '.trae\skills\yunshu-system\loop\loop-engineering.md',
            # 模块层
            '.trae\skills\yunshu-system\modules\_index.md',
            '.trae\skills\yunshu-system\modules\search\_module.md',
            '.trae\skills\yunshu-system\modules\file-ops\_module.md',
            '.trae\skills\yunshu-system\modules\browser\_module.md',
            '.trae\skills\yunshu-system\modules\github\_module.md',
            '.trae\skills\yunshu-system\modules\lark\_module.md',
            # 基础设施层
            '.trae\skills\yunshu-system\infrastructure\connectors.md'
        )
        # P0-3 修复（[AR]优化版）：精简关键词避免误报风暴，使用词边界匹配
        # 设计原则：只保留与文件操作强相关的动词，移除高频通用词（Save/Create/Insert/Append/优化/升级等）
        $modifyIntents = @(
            # 英文（使用\b词边界匹配，避免子串误匹配）
            'Edit', 'Write', 'Modify', 'Update', 'Delete', 'Overwrite', 'Replace', 'Move', 'Remove',
            # PowerShell cmdlet（高度特异性，无误报风险）
            'Set-Content', 'Add-Content', 'Move-Item', 'Copy-Item', 'Remove-Item', 'New-Item', 'Out-File',
            # 中文（保留与文件操作强相关的动词，移除高频通用词）
            '修改', '更新', '删除', '新增', '重构', '迁移', '重命名',
            '覆盖', '替换', '写入', '编辑', '移除', '清空', '重置', '覆写'
        )

        # [AR]优化：只有文件名足够独特时才匹配纯文件名，避免通用文件名误报
        $genericFileNames = @('SKILL.md', 'system.md', '_index.md', '_module.md', 'README.md')

        foreach ($file in $protectedFiles) {
            # P0-3 修复：同时匹配反斜杠、正斜杠、混合斜杠路径
            $fileEscaped = [regex]::Escape($file)
            $fileForward = $file -replace '\\', '/'
            $fileForwardEscaped = [regex]::Escape($fileForward)
            # 混合斜杠模式：先转义路径，再将转义的反斜杠替换为[/\\]字符类
            $fileMixedEscaped = $fileEscaped -replace '\\\\', '[/\\\\]'
            $fileName = Split-Path $file -Leaf
            $fileNameEscaped = [regex]::Escape($fileName)

            # 检查文件路径是否出现在消息中
            $fileMatched = ($lastMessage -match $fileEscaped) -or
                           ($lastMessage -match $fileForwardEscaped) -or
                           ($lastMessage -match $fileMixedEscaped)

            # 纯文件名匹配（仅对非通用文件名启用）
            if (-not $fileMatched -and ($genericFileNames -notcontains $fileName)) {
                $fileMatched = ($lastMessage -match $fileNameEscaped)
            }

            if ($fileMatched) {
                # 检查是否有修改意图
                foreach ($intent in $modifyIntents) {
                    $intentEscaped = [regex]::Escape($intent)
                    # 英文关键词使用词边界匹配，中文使用子串匹配
                    if ($intent -match '^[a-zA-Z]') {
                        $intentPattern = "\b$intentEscaped\b"
                    } else {
                        $intentPattern = $intentEscaped
                    }

                    # 分层 proximity 窗口：全路径500字符，纯文件名200字符
                    $patterns = @(
                        "(?s).{0,500}$intentPattern.{0,500}$fileEscaped",
                        "(?s).{0,500}$fileEscaped.{0,500}$intentPattern",
                        "(?s).{0,500}$intentPattern.{0,500}$fileForwardEscaped",
                        "(?s).{0,500}$fileForwardEscaped.{0,500}$intentPattern",
                        "(?s).{0,500}$intentPattern.{0,500}$fileMixedEscaped",
                        "(?s).{0,500}$fileMixedEscaped.{0,500}$intentPattern"
                    )
                    # 纯文件名匹配仅在非通用文件名时启用
                    if ($genericFileNames -notcontains $fileName) {
                        $patterns += "(?s).{0,200}$intentPattern.{0,200}$fileNameEscaped"
                        $patterns += "(?s).{0,200}$fileNameEscaped.{0,200}$intentPattern"
                    }

                    $matched = $false
                    foreach ($p in $patterns) {
                        if ($lastMessage -match $p) {
                            $matched = $true
                            break
                        }
                    }

                    if ($matched) {
                        $hardGateViolation = "ARCH_DECISION: 检测到修改受保护文件 ($file, intent: $intent)"
                        Write-YunshuLog -Paths $paths -Message "hard-gate-validator: ARCH_DECISION detected (file: $file, intent: $intent)"
                        break
                    }
                }
                if ($hardGateViolation) { break }
            }
        }

        # section 级关键词检测
        if (-not $hardGateViolation) {
            $archSectionPatterns = @(
                '新增\s*section',
                '删除\s*section',
                '重构\s*section',
                '迁移\s*section',
                '新增\s*阶段',
                '删除\s*阶段',
                '重构\s*阶段',
                '架构\s*变更',
                '架构\s*调整'
            )
            foreach ($pattern in $archSectionPatterns) {
                if ($lastMessage -match $pattern) {
                    $hardGateViolation = "ARCH_DECISION: 检测到架构 section 级变更关键词 ($pattern)"
                    Write-YunshuLog -Paths $paths -Message "hard-gate-validator: ARCH_DECISION detected (section keyword: $pattern)"
                    break
                }
            }
        }
    }

    # 5.3 对外发布检测
    #     npm publish / docker push / docker build --push / kubectl apply / helm install
    #     gh release create / pip publish / cargo publish / scp 部署 / rsync 部署
    if (-not $hardGateViolation) {
        $releasePatterns = @(
            'npm\s+publish\b',
            'docker\s+push\b',
            'docker\s+build\s+--push\b',
            'kubectl\s+apply\b',
            'helm\s+install\b',
            'gh\s+release\s+create\b',
            'pip\s+publish\b',
            'pip3\s+publish\b',
            'cargo\s+publish\b',
            'twine\s+upload\b',
            '\bscp\s+\S+\s+\S+@',  # scp 到远程主机
            '\brsync\b.*?@\S+:'     # rsync 到远程主机
        )
        foreach ($pattern in $releasePatterns) {
            if ($lastMessage -match $pattern) {
                $hardGateViolation = "EXTERNAL_RELEASE: 检测到对外发布操作 (pattern: $pattern)"
                Write-YunshuLog -Paths $paths -Message "hard-gate-validator: EXTERNAL_RELEASE detected (pattern: $pattern)"
                break
            }
        }
    }

    # ============================================================
    # 6. 硬门禁违规处理（所有模式强制阻断）
    # ============================================================
    if ($hardGateViolation) {
        Write-YunshuLog -Paths $paths -Message "hard-gate-validator: BLOCKED - $hardGateViolation"

        # 6.1 写 .yunshu/pending-gate.md（原子写入：先写临时文件再 rename）
        $pendingGatePath = Join-Path $paths.YunshuDir 'pending-gate.md'
        $timestamp = Get-Date -Format 'yyyy-MM-dd HH:mm:ss'

        # 截取 last_message 摘要（前 500 字符）
        $messageSnippet = $lastMessage
        if ($messageSnippet.Length -gt 500) {
            $messageSnippet = $messageSnippet.Substring(0, 500) + '...[truncated]'
        }

        $gateContent = @"
# 硬门禁触发

| 项目 | 内容 |
|------|------|
| 触发时间 | $timestamp |
| 门禁类型 | $hardGateViolation |
| 项目目录 | $($paths.ProjectRoot) |
| Loop模式 | $loopMode |
| 状态 | 等待爸爸人工确认 |

## 触发内容（last_assistant_message 摘要）

```
$messageSnippet
```

## 爸爸确认步骤

1. [ ] 我已知晓此门禁触发
2. [ ] 我已审查触发内容，确认操作安全性
3. [ ] 我确认继续执行此操作

确认后请回复：**"已确认门禁 $hardGateViolation，继续执行"**

## 已知限制

- Hook stdin 只含 last_assistant_message，AI 可能在 RunCommand 里执行操作而不在 message 里声明
- 此 Hook 检测 AI 意图声明，无法 100% 防止工具调用绕过
- 长期解决方案：等 TRAE 升级 Hook stdin 包含工具调用记录
"@

        # 原子写入：先写临时文件再 rename
        try {
            $tempPath = "$pendingGatePath.tmp"
            Set-Content -Path $tempPath -Value $gateContent -Encoding UTF8
            Move-Item -Path $tempPath -Destination $pendingGatePath -Force
            Write-YunshuLog -Paths $paths -Message "hard-gate-validator: pending-gate.md written (atomic)"
        } catch {
            Write-YunshuLog -Paths $paths -Message "hard-gate-validator: pending-gate.md write FAILED: $($_.Exception.Message)"
            # 写文件失败不放弃阻断，继续走通知+阻断流程
        }

        # 6.2 TRAE 内置通知（Phase 2.5 最终方案：纯文件级通知）
        # 放弃飞书 bot/user 通知（跨租户问题 + token 过期依赖）
        # 通知方式：pending-gate.md 文件（已写）+ Hook reason 输出（TRAE 会显示给用户）
        # 下次会话 1-clarify 阶段，云舒检查 pending-gate.md 并优先提醒爸爸
        Write-YunshuLog -Paths $paths -Message "hard-gate-validator: Notification via TRAE builtin (pending-gate.md + reason output)"

        # 6.3 输出阻断结果（TRAE 内置通知：reason 会显示在 IDE 里）
        $reason = "[Yunshu Hard Gate] 🛑 硬门禁触发，需人工确认。`n"
        $reason += "门禁类型：$hardGateViolation`n"
        $reason += "已写 .yunshu/pending-gate.md，请爸爸审查后确认。`n"
        $reason += "`n已知限制：Hook 只检测 last_assistant_message，AI 工具调用可能绕过。"
        Write-Output (New-YunshuBlockResult -Reason $reason)
        exit 0
    }

    # ============================================================
    # 7. 预算控制检测
    #    模式策略（P0-4 修复）：
    #    - Loop 模式：强制阻断
    #    - 非 Loop 模式：降级为警告（写日志不阻断）
    # ============================================================
    $loopCount = 0
    if ($inputData -and $inputData.PSObject.Properties.Name -contains 'loop_count') {
        try { $loopCount = [int]$inputData.loop_count } catch { }
    }

    if ($loopCount -gt 10) {
        if ($loopMode) {
            # Loop 模式：强制阻断
            Write-YunshuLog -Paths $paths -Message "hard-gate-validator: BLOCKED - Budget exceed (loop_count=$loopCount > 10, Loop mode)"

            $timestamp = Get-Date -Format 'yyyy-MM-dd HH:mm:ss'
            $pendingGatePath = Join-Path $paths.YunshuDir 'pending-gate.md'
            $gateContent = @"
# 预算超限门禁

| 项目 | 内容 |
|------|------|
| 触发时间 | $timestamp |
| 门禁类型 | BUDGET_EXCEED: loop_count=$loopCount > 10 |
| 项目目录 | $($paths.ProjectRoot) |
| Loop模式 | $loopMode（强制阻断） |
| 状态 | 等待爸爸人工确认 |

## 爸爸确认步骤

1. [ ] 我已知晓预算超限
2. [ ] 我确认继续执行（超出 10 轮上限）
3. [ ] 回复："已确认预算超限，继续执行"
"@
            try {
                $tempPath = "$pendingGatePath.tmp"
                Set-Content -Path $tempPath -Value $gateContent -Encoding UTF8
                Move-Item -Path $tempPath -Destination $pendingGatePath -Force
            } catch {
                Write-YunshuLog -Paths $paths -Message "hard-gate-validator: pending-gate.md write FAILED: $($_.Exception.Message)"
            }

            $reason = "[Yunshu Budget] 🛑 预算超限：loop_count=$loopCount > 10（Loop 模式强制阻断）。`n"
            $reason += "已写 .yunshu/pending-gate.md，请爸爸确认是否继续。"
            Write-Output (New-YunshuBlockResult -Reason $reason)
            exit 0
        } else {
            # 非 Loop 模式：降级为警告（写日志不阻断）
            Write-YunshuLog -Paths $paths -Message "hard-gate-validator: WARN (non-Loop) - Budget exceed loop_count=$loopCount > 10 (degraded to warning)"
        }
    }

    # ============================================================
    # 8. 全部通过，允许停止
    # ============================================================
    Write-YunshuLog -Paths $paths -Message "hard-gate-validator: All checks passed, allowing"
    exit 0
} catch {
    # Hook 出错时默认放行（非阻断），写日志
    # 预防：Hook 脚本语法错误时不应阻断主流程（[INV] 致死场景：Hook 误阻断正常操作）
    try {
        $paths = Get-YunshuHookPaths -InputData $inputData
        Write-YunshuLog -Paths $paths -Message "hard-gate-validator ERROR: $($_.Exception.Message)"
    } catch { }
}
exit 0
