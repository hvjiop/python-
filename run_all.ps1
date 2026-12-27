#Requires -Version 5.1
<#
.SYNOPSIS
    一键跑通就业市场数据项目全链路（采集可选 → 数据流水线 → 清洗分析 → 大屏构建 → 校验/测试）。

.DESCRIPTION
    默认步骤：
      1. （可选）爬虫采集：不加 -SkipCrawl 时执行；-SkipCrawl 则完全离线使用仓库已有 raw 数据。
      2. 数据流水线：qc.py → build_sqlite.py → organize_recent_data.py → format_data_tables.py → verify_data_integrity.py
      3. 清洗与分析：src/clean/clean.py → src/analysis/stats.py → src/analysis/reconcile.py
      4. 数据存储：src/storage/load_to_db.py（7 表 + 3 视图，重建 data/db/employment.db）
      5. 可视化构建：python -m src.dashboard.build_dashboard
      6. 质量闸门：verify_contract.py → compileall → unittest 测试集
    任一步骤非零退出立即停止，并返回非零退出码。

.PARAMETER SkipCrawl
    跳过网络采集，使用仓库现有原始数据离线复现全链路（推荐离线复现/答辩演示使用）。

.PARAMETER Fresh
    全新采集（仅在不加 -SkipCrawl 时生效）。

.PARAMETER History
    只刷新公考/考研历史数据（仅在不加 -SkipCrawl 时生效）。

.PARAMETER Target
    采集目标岗位数，默认 1200。

.PARAMETER Cutoff
    “近一年”截止日（yyyy-MM-dd），默认 2025-12-04（与仓库已提交数据快照一致）。

.PARAMETER Python
    可选：指定 Python 解释器路径；默认依次查找 .venv、py、PATH 中的 python。

.EXAMPLE
    .\run_all.ps1 -SkipCrawl
    离线复现：清洗 → 分析 → 建大屏 → 契约校验 → 单元测试。
#>
[CmdletBinding()]
param(
    [switch]$SkipCrawl,
    [switch]$Fresh,
    [switch]$History,
    [int]$Target = 1200,
    [string]$Cutoff = "2025-12-04",
    [string]$Python = ""
)

$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
if (-not $Root) { $Root = Split-Path -Parent $MyInvocation.MyCommand.Path }
Set-Location -LiteralPath $Root

try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false) } catch { }
$env:PYTHONIOENCODING = 'utf-8'

$LogDir = Join-Path $Root 'logs'
if (-not (Test-Path -LiteralPath $LogDir)) { New-Item -ItemType Directory -Path $LogDir | Out-Null }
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
        if (-not (Test-Path -LiteralPath $Explicit)) { throw "指定的 Python 不存在：$Explicit" }
        return (Resolve-Path -LiteralPath $Explicit).Path
    }
    $candidates = @(
        (Join-Path $Root '.venv\Scripts\python.exe'),
        (Join-Path $Root 'venv\Scripts\python.exe')
    )
    foreach ($c in $candidates) {
        if (Test-Path -LiteralPath $c) { return $c }
    }
    foreach ($name in @('python', 'python3')) {
        $cmd = Get-Command $name -ErrorAction SilentlyContinue
        if ($cmd -and $cmd.Source -and $cmd.Source -notlike '*WindowsApps*') { return $cmd.Source }
    }
    $py = Get-Command 'py' -ErrorAction SilentlyContinue
    if ($py) { return $py.Source }
    throw "未找到可用的 Python，请安装 Python 3.10+ 或用 -Python 指定解释器路径。"
}

function Invoke-Step([string]$Name, [string[]]$ArgList) {
    $script:StepIndex++
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    Write-Head ("[{0}/{1}] {2}" -f $script:StepIndex, $script:StepTotal, $Name) 'Cyan'
    Write-Host ("       {0} {1}" -f $script:Py, ($ArgList -join ' ')) -ForegroundColor DarkGray
    & $script:Py @ArgList
    $code = $LASTEXITCODE
    $sw.Stop()
    $script:Results += [pscustomobject]@{ Step = $Name; Seconds = [math]::Round($sw.Elapsed.TotalSeconds, 1); ExitCode = $code }
    if ($code -ne 0) {
        Write-Host ("步骤失败：{0}（exit {1}）" -f $Name, $code) -ForegroundColor Red
        Write-Host ("完整日志：{0}" -f $LogFile) -ForegroundColor Yellow
        throw "步骤失败：$Name"
    }
    Write-Host ("       OK  {0:N1}s" -f $sw.Elapsed.TotalSeconds) -ForegroundColor Green
}

$swTotal = [System.Diagnostics.Stopwatch]::StartNew()
$ok = $false
try {
    try { Start-Transcript -Path $LogFile -Force | Out-Null; $script:Transcribing = $true } catch { }

    Write-Head '就业市场数据项目 · 一键全链路' 'White'
    Write-Host ("项目目录：{0}" -f $Root) -ForegroundColor Gray
    Write-Host ("开始时间：{0}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss')) -ForegroundColor Gray

    $script:Py = Resolve-PythonPath $Python
    Write-Host ("Python  ：{0}" -f $script:Py) -ForegroundColor Gray
    & $script:Py '-c' 'import pandas, numpy, pyecharts, fastapi, uvicorn, openpyxl'
    if ($LASTEXITCODE -ne 0) {
        throw "Python 依赖缺失，请先执行：`"$script:Py`" -m pip install -r requirements.txt"
    }

    $CollectedWindow = '2026-12-04'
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
    # 离线复现时不访问网络：--verify-sample 0
    $verifySample = if ($SkipCrawl) { '0' } else { '10' }
    $steps += @{ Name = '质检 · 字段/去重/真实性'; Args = @('qc.py', '--verify-sample', $verifySample, '--collected-window', $CollectedWindow) }
    $steps += @{ Name = '建库 · SQLite'; Args = @('build_sqlite.py') }
    $steps += @{ Name = '整理 · 近一年数据'; Args = @('organize_recent_data.py', '--cutoff', $Cutoff) }
    $steps += @{ Name = '格式化 · Excel 表'; Args = @('format_data_tables.py') }
    $steps += @{ Name = '校验 · SHA256/MANIFEST'; Args = @('verify_data_integrity.py') }
    $steps += @{ Name = '清洗 · clean_data'; Args = @('src/clean/clean.py') }
    $steps += @{ Name = '分析 · 9 图聚合 + KPI'; Args = @('src/analysis/stats.py') }
    $steps += @{ Name = '对账 · agg vs clean 重算'; Args = @('src/analysis/reconcile.py') }
    $steps += @{ Name = '存储 · SQLite 7 表 + 3 视图'; Args = @('src/storage/load_to_db.py') }
    $steps += @{ Name = '可视化 · 构建离线大屏'; Args = @('-m', 'src.dashboard.build_dashboard') }
    $steps += @{ Name = '契约校验 · verify_contract'; Args = @('src/analysis/verify_contract.py') }
    $steps += @{ Name = '语法检查 · compileall'; Args = @('-m', 'compileall', '-q', 'src', 'spider.py', 'qc.py', 'build_sqlite.py', 'organize_recent_data.py', 'format_data_tables.py', 'verify_data_integrity.py') }
    $steps += @{ Name = '测试 · unittest'; Args = @('-m', 'unittest', 'discover', '-s', 'tests', '-v') }
    $script:StepTotal = $steps.Count

    foreach ($s in $steps) {
        $first = $s.Args[0]
        if ($first -notmatch '^-' -and $first -notmatch '^src/' -and -not (Test-Path -LiteralPath (Join-Path $Root $first))) {
            throw "缺少脚本：$first"
        }
    }

    foreach ($s in $steps) { Invoke-Step $s.Name $s.Args }
    $ok = $true
}
catch {
    Write-Host ("执行中止：{0}" -f $_.Exception.Message) -ForegroundColor Red
    $ok = $false
}
finally {
    $swTotal.Stop()
    Write-Head '流水线结果' ($(if ($ok) { 'Green' } else { 'Red' }))
    if ($script:Results.Count -gt 0) {
        $script:Results | Format-Table -AutoSize | Out-String -Width 200 | Write-Host
    }
    Write-Host ("{0}，总耗时 {1:N1} 秒" -f ($(if ($ok) { '全部完成' } else { '中断/失败' }), $swTotal.Elapsed.TotalSeconds)) -ForegroundColor $(if ($ok) { 'Green' } else { 'Red' })
    Write-Host ("日志：{0}" -f $LogFile) -ForegroundColor Gray
    try { if ($script:Transcribing) { Stop-Transcript | Out-Null } } catch { }
}
if ($ok) { exit 0 } else { exit 1 }
