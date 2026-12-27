#Requires -Version 5.1
<#
.SYNOPSIS
    一键跑完就业市场数据流水线：采集 → 建库 → 质检 → 整理 → 格式化 → 完整性校验。

.DESCRIPTION
    所有步骤默认串行执行，任一步失败立即停止并返回非 0 退出码。
    输出会同时写入 logs\run_all_<时间戳>.log。

.PARAMETER Fresh
    全新采集：先把现有 raw_jobs.jsonl / jobs_index.json 备份，再抓 1200 条岗位。
    不加此参数时按断点续跑（--resume），已完成的岗位不会重复请求。

.PARAMETER SkipCrawl
    跳过采集，只用现有 data\raw_jobs.csv 和 data\raw_history.csv 重跑下游。

.PARAMETER History
    只刷新公考/考研历史数据（很快），岗位数据沿用现有文件。

.PARAMETER Target
    目标岗位数，默认 1200。

.PARAMETER Cutoff
    “近一年”截止日（yyyy-MM-dd）。默认取今天往前一年。

.PARAMETER SkipC
    跳过角色 C 的清洗/统计/对账/契约/存储/测试步骤（只跑旧采集下游步骤）。

.PARAMETER Python
    Python 解释器路径。默认自动查找 D:\py\python.exe，其次 PATH 里的 python。

.EXAMPLE
    .\run_all.ps1
    续跑采集并重跑全部下游。

.EXAMPLE
    .\run_all.ps1 -Fresh
    备份后全新采集 1200 条，再跑下游。

.EXAMPLE
    .\run_all.ps1 -SkipCrawl
    不采集，只重新生成数据库、质检报告和整理表。

.EXAMPLE
    .\run_all.ps1 -History -SkipCrawl
    只刷历史数据后重跑下游。

.EXAMPLE
    .\run_all.ps1 -SkipCrawl -SkipC
    只跑旧采集下游（质检/旧建库/整理/格式化/完整性校验），不跑角色 C 流水线。
#>
[CmdletBinding()]
param(
    [switch]$Fresh,
    [switch]$SkipCrawl,
    [switch]$History,
    [int]$Target = 1200,
    [string]$Cutoff = "",
    [string]$Python = "",
    [switch]$SkipC
)

$ErrorActionPreference = 'Stop'

$Root = $PSScriptRoot
if (-not $Root) { $Root = Split-Path -Parent $MyInvocation.MyCommand.Path }
Set-Location -LiteralPath $Root

try {
    [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
} catch { }
$env:PYTHONIOENCODING = 'utf-8'

$LogDir = Join-Path $Root 'logs'
if (-not (Test-Path -LiteralPath $LogDir)) {
    New-Item -ItemType Directory -Path $LogDir | Out-Null
}
$Stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$LogFile = Join-Path $LogDir ("run_all_" + $Stamp + ".log")
$script:Results = @()
$script:StepIndex = 0
$script:StepTotal = 0
$script:Transcribing = $false

function Write-Head([string]$Text, [string]$Color = 'Cyan') {
    Write-Host ''
    Write-Host ('=' * 72) -ForegroundColor DarkGray
    Write-Host $Text -ForegroundColor $Color
    Write-Host ('=' * 72) -ForegroundColor DarkGray
}

function Resolve-PythonPath([string]$Explicit) {
    if ($Explicit) {
        if (-not (Test-Path -LiteralPath $Explicit)) {
            throw "指定的 Python 不存在：$Explicit"
        }
        return (Resolve-Path -LiteralPath $Explicit).Path
    }
    $candidates = @('D:\py\python.exe', 'D:\py\python3.exe')
    foreach ($c in $candidates) {
        if (Test-Path -LiteralPath $c) { return $c }
    }
    foreach ($name in @('python', 'python3')) {
        $cmd = Get-Command $name -ErrorAction SilentlyContinue
        if ($cmd -and $cmd.Source -and $cmd.Source -notlike '*WindowsApps*') {
            return $cmd.Source
        }
    }
    $py = Get-Command 'py' -ErrorAction SilentlyContinue
    if ($py) { return $py.Source }
    throw "未找到可用的 Python，请用 -Python 指定完整路径（例如 -Python D:\py\python.exe）"
}

function Invoke-Step([string]$Name, [string[]]$ArgList) {
    $script:StepIndex++
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    Write-Head ("[{0}/{1}] {2}" -f $script:StepIndex, $script:StepTotal, $Name) 'Cyan'
    Write-Host ("       {0} {1}" -f $script:Py, ($ArgList -join ' ')) -ForegroundColor DarkGray

    $oldPref = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & $script:Py @ArgList
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $oldPref
    }
    $sw.Stop()

    $script:Results += [pscustomobject]@{
        Step      = $Name
        Seconds   = [math]::Round($sw.Elapsed.TotalSeconds, 1)
        ExitCode  = $code
    }

    if ($code -ne 0) {
        Write-Host ''
        Write-Host ("步骤失败：{0}（exit {1}）" -f $Name, $code) -ForegroundColor Red
        Write-Host ("完整日志：{0}" -f $LogFile) -ForegroundColor Yellow
        throw "步骤失败：$Name"
    }
    Write-Host ("       OK  {0:N1}s" -f $sw.Elapsed.TotalSeconds) -ForegroundColor Green
}

function Show-Summary([System.Diagnostics.Stopwatch]$Total, [bool]$Succeeded) {
    Write-Head '流水线结果' ($(if ($Succeeded) { 'Green' } else { 'Red' }))
    $script:Results | Format-Table -AutoSize | Out-String -Width 200 | Write-Host

    $jobsCsv = Join-Path $Root 'data\raw_jobs.csv'
    $histCsv = Join-Path $Root 'data\raw_history.csv'
    $processed = Join-Path $Root 'data\processed\jobs_recent_1y.csv'
    if (Test-Path -LiteralPath $jobsCsv) {
        $n = @(Import-Csv -LiteralPath $jobsCsv).Count
        Write-Host ("raw_jobs.csv      : {0} 行" -f $n) -ForegroundColor Gray
    }
    if (Test-Path -LiteralPath $histCsv) {
        $n = @(Import-Csv -LiteralPath $histCsv).Count
        Write-Host ("raw_history.csv   : {0} 行" -f $n) -ForegroundColor Gray
    }
    if (Test-Path -LiteralPath $processed) {
        $n = @(Import-Csv -LiteralPath $processed).Count
        Write-Host ("近一年岗位         : {0} 行" -f $n) -ForegroundColor Gray
    }

    $state = if ($Succeeded) { '全部完成' } else { '中断/失败' }
    Write-Host ''
    Write-Host ("{0}，总耗时 {1:N1} 分钟" -f $state, $Total.Elapsed.TotalMinutes) `
        -ForegroundColor $(if ($Succeeded) { 'Green' } else { 'Red' })
    Write-Host ("日志：{0}" -f $LogFile) -ForegroundColor Gray
}

$swTotal = [System.Diagnostics.Stopwatch]::StartNew()
$ok = $false

try {
    try {
        Start-Transcript -Path $LogFile -Force | Out-Null
        $script:Transcribing = $true
    } catch {
        Write-Warning ("无法写入运行日志（{0}），继续执行。" -f $_.Exception.Message)
    }

    Write-Head '就业市场数据流水线' 'White'
    Write-Host ("项目目录：{0}" -f $Root) -ForegroundColor Gray
    Write-Host ("开始时间：{0}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss')) -ForegroundColor Gray

    $script:Py = Resolve-PythonPath $Python
    Write-Host ("Python  ：{0}" -f $script:Py) -ForegroundColor Gray
    & $script:Py '-c' 'import requests, bs4, openpyxl, pandas, numpy'
    if ($LASTEXITCODE -ne 0) {
        throw "Python 依赖缺失，请先执行：`"$script:Py`" -m pip install -r requirements.txt"
    }

    $CutoffValue = if ($Cutoff) { $Cutoff } else { (Get-Date).AddYears(-1).ToString('yyyy-MM-dd') }
    $TodayValue = Get-Date -Format 'yyyy-MM-dd'

    $steps = @()
    if (-not $SkipCrawl) {
        if ($History) {
            $steps += @{ Name = '采集 · 公考/考研历史'; Args = @('spider.py', '--source', 'history') }
        } elseif ($Fresh) {
            $steps += @{ Name = '采集 · 全新抓取岗位'; Args = @('spider.py', '--source', 'all', '--target', "$Target") }
        } else {
            $steps += @{ Name = '采集 · 断点续跑'; Args = @('spider.py', '--source', 'all', '--target', "$Target", '--resume') }
        }
    }
    $steps += @{ Name = '质检 · 字段/去重/真实性'; Args = @('qc.py', '--verify-sample', '10', '--collected-window', $TodayValue) }
    $steps += @{ Name = '建库 · SQLite'; Args = @('build_sqlite.py') }
    $steps += @{ Name = '整理 · 近一年数据'; Args = @('organize_recent_data.py', '--cutoff', $CutoffValue) }
    $steps += @{ Name = '格式化 · Excel 表'; Args = @('format_data_tables.py') }
    $steps += @{ Name = '校验 · SHA256/MANIFEST'; Args = @('verify_data_integrity.py') }
    $hasPytest = $false
    if (-not $SkipC) {
        $localPy = Join-Path $Root '.pytest_deps'
        if (Test-Path -LiteralPath $localPy) {
            $env:PYTHONPATH = $localPy + ';' + $env:PYTHONPATH
        }
        $oldPref = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        try {
            & $script:Py '-m' 'pytest' '--version' *> $null
            $hasPytest = ($LASTEXITCODE -eq 0)
        } catch {
            $hasPytest = $false
        } finally {
            $ErrorActionPreference = $oldPref
        }
        $steps += @{ Name = '清洗 · 角色C clean.py'; Args = @('src/clean/clean.py', '--data', 'data/processed', '--history', 'data/raw_history.csv', '--out', 'data/clean') }
        $steps += @{ Name = '分析 · 角色C stats.py（9 图 + KPI）'; Args = @('src/analysis/stats.py', '--data', 'data/clean', '--out', 'data/clean/agg') }
        $steps += @{ Name = '对账 · 角色C reconcile.py'; Args = @('src/analysis/reconcile.py', '--data', 'data/clean', '--out', 'data/clean/agg') }
        $steps += @{ Name = '契约自检 · 角色C verify_contract.py'; Args = @('src/analysis/verify_contract.py', '--root', '.') }
        $steps += @{ Name = '存储 · 角色C load_to_db.py（7 表 3 视图）'; Args = @('src/storage/load_to_db.py') }
        if ($hasPytest) {
            $steps += @{ Name = '测试 · 角色C pytest -q'; Args = @('-m', 'pytest', '-q') }
        } else {
            Write-Warning '未检测到 pytest，角色C测试回退到 unittest（请执行 pip install -r requirements-dev.txt 后使用 pytest）。'
            $steps += @{ Name = '测试 · 角色C unittest'; Args = @('-m', 'unittest', 'discover', '-s', 'tests', '-v') }
        }
    }
    $script:StepTotal = $steps.Count

    foreach ($s in $steps) {
        foreach ($f in @($s.Args[0])) {
            if ($f -like '-*') { continue }
            if (-not (Test-Path -LiteralPath (Join-Path $Root $f))) {
                throw "缺少脚本：$f"
            }
        }
    }

    if ($Fresh -and -not $SkipCrawl -and -not $History) {
        $dataDir = Join-Path $Root 'data'
        $jsonl = Join-Path $dataDir 'raw_jobs.jsonl'
        $index = Join-Path $dataDir 'jobs_index.json'
        foreach ($pair in @(@($jsonl, "raw_jobs_backup_${Stamp}.jsonl"),
                            @($index, "jobs_index_backup_${Stamp}.json"))) {
            if (Test-Path -LiteralPath $pair[0]) {
                $dest = Join-Path $dataDir $pair[1]
                Copy-Item -LiteralPath $pair[0] -Destination $dest -Force
                Write-Host ("已备份：{0} -> {1}" -f (Split-Path -Leaf $pair[0]), $pair[1]) -ForegroundColor Yellow
            }
        }
    }

    foreach ($s in $steps) {
        Invoke-Step $s.Name $s.Args
    }

    $ok = $true
}
catch {
    Write-Host ''
    Write-Host ("执行中止：{0}" -f $_.Exception.Message) -ForegroundColor Red
    Write-Host '已完成的步骤结果保留在 data\ 下；修复后可直接重跑本脚本，采集默认走断点续跑。' -ForegroundColor Yellow
    $ok = $false
}
finally {
    $swTotal.Stop()
    if ($script:Results.Count -gt 0 -or -not $ok) {
        Show-Summary $swTotal $ok
    }
    try {
        if ($script:Transcribing) { Stop-Transcript | Out-Null }
    } catch { }
}

if ($ok) { exit 0 } else { exit 1 }
