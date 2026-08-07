# Shared helpers for Yunshu TRAE hooks.
$script:YunshuHookScriptPath = $MyInvocation.ScriptName

try {
    $script:YunshuUtf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [Console]::InputEncoding = $script:YunshuUtf8NoBom
    [Console]::OutputEncoding = $script:YunshuUtf8NoBom
    [Console]::SetIn((New-Object System.IO.StreamReader([Console]::OpenStandardInput(), $script:YunshuUtf8NoBom)))
    $global:OutputEncoding = $script:YunshuUtf8NoBom
} catch {
    # Keep hooks non-blocking even on restricted PowerShell hosts.
}

function Get-YunshuHookPaths {
    param(
        [Parameter(Mandatory = $false)]
        $InputData
    )

    $hookDir = $PSScriptRoot
    if (-not $hookDir) {
        $hookDir = Split-Path -Parent $script:YunshuHookScriptPath
    }
    if (-not $hookDir) {
        $hookDir = (Get-Location).Path
    }

    $traeDir = Split-Path -Parent $hookDir
    $installRoot = Split-Path -Parent $traeDir

    # ============================================================
    # 路径锚定机制（最高优先级）
    # 锚定文件 .trae/yunshu-path-anchor.env 是项目根的唯⼀真相源
    # ============================================================
    $anchorFile = Join-Path $traeDir 'yunshu-path-anchor.env'
    $projectRoot = $null

    # Priority 0: 读取锚定文件
    # [AR]修复：Priority 0也必须验证.trae目录存在，与Priority 1-5一致
    if (Test-Path -LiteralPath $anchorFile) {
        $anchorContent = Get-Content -LiteralPath $anchorFile -Raw -Encoding UTF8
        if ($anchorContent -match '(?m)^YUNSHU_PROJECT_ROOT\s*=\s*(.+)$') {
            $anchoredRoot = $Matches[1].Trim()
            # 验证锚定路径仍然存在 AND .trae目录存在（双重验证）
            if (Test-Path -LiteralPath $anchoredRoot) {
                $anchoredTraeDir = Join-Path $anchoredRoot '.trae'
                if (Test-Path -LiteralPath $anchoredTraeDir) {
                    $projectRoot = $anchoredRoot
                }
            }
        }
    }

    # Priority 1-5: 降级路径解析（锚定文件不存在或失效时）
    # 安全规则：每个降级候选路径必须验证 .trae 目录存在，防止锚定到临时目录
    if (-not $projectRoot) {
        # 构建候选路径列表（按优先级排序）
        $candidates = @()
        if ($InputData -and $InputData.PSObject.Properties.Name -contains 'cwd' -and $InputData.cwd) {
            $candidates += [string]$InputData.cwd
        }
        if ($env:TRAE_PROJECT_DIR) {
            $candidates += $env:TRAE_PROJECT_DIR
        }
        if ($env:YUNSHU_PROJECT_DIR) {
            $candidates += $env:YUNSHU_PROJECT_DIR
        }
        # Get-Location 候选
        $locPath = (Get-Location).Path
        if ($locPath) { $candidates += $locPath }

        # 逐个验证候选路径：必须存在且包含 .trae 目录
        foreach ($candidate in $candidates) {
            if ($candidate -and (Test-Path -LiteralPath $candidate)) {
                $candidateTraeDir = Join-Path $candidate '.trae'
                if (Test-Path -LiteralPath $candidateTraeDir) {
                    $projectRoot = $candidate
                    break
                }
            }
        }

        # 兜底：所有候选都无效时，使用 installRoot（Hook 目录的上上级，即 .trae 的父目录）
        if (-not $projectRoot) {
            $projectRoot = $installRoot
        }

        # 自愈：锚定文件不存在时自动创建（仅当 projectRoot 包含 .trae 目录时才创建，防止错误固化）
        if ($projectRoot -and (Test-Path -LiteralPath $projectRoot)) {
            $projectTraeCheck = Join-Path $projectRoot '.trae'
            if (Test-Path -LiteralPath $projectTraeCheck) {
                $yunshuDir = Join-Path $projectRoot '.yunshu'
                $memoryDir = Join-Path $projectRoot '记忆'
                $anchorLines = @(
                    '# 云舒系统路径锚定文件（唯一真相源）',
                    '# 自动创建于 ' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'),
                    '# 所有 Hook 脚本通过此文件确定项目根目录的绝对路径',
                    '# 安全规则：此文件仅在 .trae 目录存在时自动创建，防止锚定到临时目录',
                    '',
                    "YUNSHU_PROJECT_ROOT=$projectRoot",
                    "YUNSHU_DIR=$yunshuDir",
                    "MEMORY_DIR=$memoryDir"
                )
                Set-Content -LiteralPath $anchorFile -Value ($anchorLines -join "`n") -Encoding UTF8
            }
        }
    }

    $projectTraeDir = Join-Path $projectRoot '.trae'
    # [AR]修复：不自动创建 .trae 目录，防止错误路径被"合法化"
    # 如果 projectRoot 的 .trae 不存在，回退到 Hook 安装目录的 $traeDir（必定存在）
    if (-not (Test-Path -LiteralPath $projectTraeDir)) {
        $projectTraeDir = $traeDir
    }

    $skillCandidates = @()
    if ($env:YUNSHU_SKILL_DIR) {
        $skillCandidates += $env:YUNSHU_SKILL_DIR
    }
    $skillCandidates += Join-Path $projectTraeDir 'skills\yunshu-system'
    $skillCandidates += Join-Path $traeDir 'skills\yunshu-system'

    $skillRoot = $null
    foreach ($candidate in $skillCandidates) {
        if ($candidate -and (Test-Path -LiteralPath (Join-Path $candidate 'SKILL.md'))) {
            $skillRoot = $candidate
            break
        }
    }

    [pscustomobject]@{
        HookDir        = $hookDir
        TraeDir        = $traeDir
        InstallRoot    = $installRoot
        ProjectRoot    = $projectRoot
        ProjectTraeDir = $projectTraeDir
        StateFile      = Join-Path $projectTraeDir 'yunshu-state.env'
        LogFile        = Join-Path $projectTraeDir 'hook-execution.log'
        YunshuDir      = Join-Path $projectRoot '.yunshu'
        MemoryDir      = Join-Path $projectRoot '记忆'
        AnchorFile     = $anchorFile
        SkillRoot      = $skillRoot
    }
}

function Write-YunshuLog {
    param(
        [Parameter(Mandatory = $true)]
        $Paths,
        [Parameter(Mandatory = $true)]
        [string]$Message
    )

    $timestamp = Get-Date -Format 'yyyy-MM-dd HH:mm:ss'
    Add-Content -Path $Paths.LogFile -Value "[$timestamp] $Message" -Encoding UTF8
}

function Set-YunshuState {
    param(
        [Parameter(Mandatory = $true)]
        $Paths,
        [Parameter(Mandatory = $true)]
        [string[]]$Lines
    )

    Set-Content -Path $Paths.StateFile -Value ($Lines -join "`n") -Encoding UTF8
}

function Test-YunshuStateFlag {
    param(
        [Parameter(Mandatory = $true)]
        $Paths,
        [Parameter(Mandatory = $true)]
        [string]$Name
    )

    $envValue = [Environment]::GetEnvironmentVariable($Name)
    if ($envValue -eq 'true') {
        return $true
    }

    if (Test-Path -LiteralPath $Paths.StateFile) {
        $stateContent = Get-Content -LiteralPath $Paths.StateFile -Raw -Encoding UTF8
        return ($stateContent -match "$Name\s*=\s*true")
    }

    return $false
}

function New-YunshuBlockResult {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Reason
    )

    @{ decision = 'block'; reason = $Reason } | ConvertTo-Json -Compress
}

function Get-YunshuStateValue {
    param(
        [Parameter(Mandatory = $true)]
        $Paths,
        [Parameter(Mandatory = $true)]
        [string]$Name
    )

    $envValue = [Environment]::GetEnvironmentVariable($Name)
    if ($envValue) { return $envValue }

    if (Test-Path -LiteralPath $Paths.StateFile) {
        $stateContent = Get-Content -LiteralPath $Paths.StateFile -Raw -Encoding UTF8
        if ($stateContent -match "(?m)^$Name\s*=\s*(.+)$") {
            return $Matches[1].Trim()
        }
    }
    return $null
}

function Get-YunshuSkillFile {
    param(
        [Parameter(Mandatory = $true)]
        $Paths,
        [Parameter(Mandatory = $true)]
        [string]$RelativePath
    )

    if (-not $Paths.SkillRoot) {
        return $null
    }
    return Join-Path $Paths.SkillRoot $RelativePath
}

# ============================================================
# 安全迁移辅助函数（P0-2 修复：迁移失败不删除源目录）
# 返回: @{ Success = $bool; Message = $string; MovedCount = $int; FailedCount = $int }
# ============================================================
function Move-DirectoryContents-Safely {
    param(
        [Parameter(Mandatory = $true)]
        [string]$SourceDir,
        [Parameter(Mandatory = $true)]
        [string]$DestDir
    )

    $movedCount = 0
    $failedCount = 0

    try {
        New-Item -ItemType Directory -Force -Path $DestDir | Out-Null
        # 递归移动所有内容（先文件后目录，按路径深度排序）
        $items = Get-ChildItem -LiteralPath $SourceDir -Recurse -Force -ErrorAction SilentlyContinue
        # 先处理目录（创建目标目录结构），再处理文件（移动）
        $dirs = $items | Where-Object { $_.PSIsContainer } | Sort-Object FullName
        $files = $items | Where-Object { -not $_.PSIsContainer } | Sort-Object FullName

        foreach ($dir in $dirs) {
            $relPath = $dir.FullName.Substring($SourceDir.Length).TrimStart('\', '/')
            $destPath = Join-Path $DestDir $relPath
            New-Item -ItemType Directory -Force -Path $destPath | Out-Null
        }

        foreach ($file in $files) {
            $relPath = $file.FullName.Substring($SourceDir.Length).TrimStart('\', '/')
            $destPath = Join-Path $DestDir $relPath
            $destParent = Split-Path $destPath -Parent
            if (-not (Test-Path -LiteralPath $destParent)) {
                New-Item -ItemType Directory -Force -Path $destParent | Out-Null
            }
            if (-not (Test-Path -LiteralPath $destPath)) {
                $moveResult = Move-Item -LiteralPath $file.FullName -Destination $destPath -Force -PassThru -ErrorAction SilentlyContinue
                if ($moveResult) {
                    $movedCount++
                } else {
                    $failedCount++
                }
            } else {
                # 目标已存在，跳过（视为成功，不覆盖已有文件）
                $movedCount++
            }
        }

        # P0-2 修复：只有所有文件都成功迁移后才删除源目录
        # 验证源目录是否还有文件残留
        $remainingFiles = Get-ChildItem -LiteralPath $SourceDir -Recurse -File -Force -ErrorAction SilentlyContinue
        if ($remainingFiles -and $remainingFiles.Count -gt 0) {
            # 有残留文件，不删除源目录，记录警告
            $msg = "迁移部分成功: 已移动 $movedCount 个文件, $failedCount 个失败, 源目录保留 $($remainingFiles.Count) 个残留文件 (源: $SourceDir -> 目标: $DestDir)"
            return @{ Success = $false; Message = $msg; MovedCount = $movedCount; FailedCount = $failedCount }
        } else {
            # 所有文件已迁移，安全删除源目录（仅删除空目录）
            # 递归删除空的子目录，最后删除源目录本身
            Get-ChildItem -LiteralPath $SourceDir -Recurse -Directory -Force | Sort-Object { $_.FullName.Length } -Descending | ForEach-Object {
                Remove-Item -LiteralPath $_.FullName -Force -ErrorAction SilentlyContinue
            }
            Remove-Item -LiteralPath $SourceDir -Force -ErrorAction SilentlyContinue
            $msg = "迁移成功: 已移动 $movedCount 个文件 (源: $SourceDir -> 目标: $DestDir)"
            return @{ Success = $true; Message = $msg; MovedCount = $movedCount; FailedCount = 0 }
        }
    } catch {
        $msg = "迁移异常: $($_.Exception.Message) (源: $SourceDir -> 目标: $DestDir, 已移动: $movedCount)"
        return @{ Success = $false; Message = $msg; MovedCount = $movedCount; FailedCount = $failedCount }
    }
}

# ============================================================
# 路径自愈函数（路径锚定机制核心组件）
# 检测 .yunshu/ 和 记忆/ 是否在错误位置，自动迁移到锚定位置
# P0-2 修复：使用 Move-DirectoryContents-Safely，迁移失败不删除源目录
# ============================================================
function Repair-YunshuPaths {
    param(
        [Parameter(Mandatory = $true)]
        $Paths
    )

    $repairs = @()

    # --- 1. 检查 .yunshu/ ---
    $correctYunshuDir = $Paths.YunshuDir
    $yunshuExists = Test-Path -LiteralPath $correctYunshuDir

    if (-not $yunshuExists) {
        # 搜索常见错误位置
        $wrongYunshuDirs = @()

        # TRAE 临时工作目录
        $traeWorkDir = Join-Path $env:USERPROFILE '.trae-cn\work'
        if (Test-Path -LiteralPath $traeWorkDir) {
            $found = Get-ChildItem -Path $traeWorkDir -Directory -Filter '.yunshu' -Recurse -ErrorAction SilentlyContinue
            if ($found) { $wrongYunshuDirs += $found.FullName }
        }

        # 用户主目录
        $homeYunshu = Join-Path $env:USERPROFILE '.yunshu'
        if ((Test-Path -LiteralPath $homeYunshu) -and ($homeYunshu -ne $correctYunshuDir)) {
            $wrongYunshuDirs += $homeYunshu
        }

        # 迁移第一个找到的错误位置
        if ($wrongYunshuDirs.Count -gt 0) {
            $wrongDir = $wrongYunshuDirs[0]
            $result = Move-DirectoryContents-Safely -SourceDir $wrongDir -DestDir $correctYunshuDir
            $repairs += ".yunshu/ $($result.Message)"
        }
    }

    # --- 2. 检查 记忆/ ---
    $correctMemoryDir = $Paths.MemoryDir
    if (-not $correctMemoryDir) {
        $correctMemoryDir = Join-Path $Paths.ProjectRoot '记忆'
    }
    $memoryExists = Test-Path -LiteralPath $correctMemoryDir

    if (-not $memoryExists) {
        $wrongMemoryDirs = @()

        # TRAE 临时工作目录
        $traeWorkDir = Join-Path $env:USERPROFILE '.trae-cn\work'
        if (Test-Path -LiteralPath $traeWorkDir) {
            $found = Get-ChildItem -Path $traeWorkDir -Directory -Filter '记忆' -Recurse -ErrorAction SilentlyContinue
            if ($found) { $wrongMemoryDirs += $found.FullName }
        }

        # 用户主目录
        $homeMemory = Join-Path $env:USERPROFILE '记忆'
        if ((Test-Path -LiteralPath $homeMemory) -and ($homeMemory -ne $correctMemoryDir)) {
            $wrongMemoryDirs += $homeMemory
        }

        # 迁移
        if ($wrongMemoryDirs.Count -gt 0) {
            $wrongDir = $wrongMemoryDirs[0]
            $result = Move-DirectoryContents-Safely -SourceDir $wrongDir -DestDir $correctMemoryDir
            $repairs += "记忆/ $($result.Message)"
        }
    }

    return $repairs
}
