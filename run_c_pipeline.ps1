#Requires -Version 5.1
<#
.SYNOPSIS
    角色 C 一键流水线：清洗 → 统计聚合 → 对账 → 契约自检 → SQLite 装载 → 测试。

.DESCRIPTION
    适用于已有原始数据 data/processed/jobs_recent_1y.csv 与 data/raw_history.csv 的环境，
    不会重新抓取数据。任一步骤失败立即停止并返回非 0 退出码；日志写入 logs\run_c_pipeline_<时间戳>.log。

.PARAMETER Python
    Python 解释器路径；默认自动查找 D:\py\python.exe，其次 PATH 里的 python。

.PARAMETER SkipDb
    跳过 SQLite 存储层装载（只跑清洗、统计、对账、契约与测试）。

.PARAMETER SkipTests
    跳过单元测试（只重跑数据产物）。

.PARAMETER Demo
    额外运行规则变更演示（约 50 秒，只在临时目录执行，不改写 data/clean 生产产物）。

.EXAMPLE
    .\run_c_pipeline.ps1
#>
[CmdletBinding()]
param(
    [string]$Python = "",
    [switch]$SkipDb,
    [switch]$SkipTests,
    [switch]$Demo
)

$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
if (-not $Root) { $Root = Split-Path -Parent $MyInvocation.MyCommand.Path }
Set-Location -LiteralPath $Root
try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false) } catch { }
$env:PYTHONIOENCODING = 'utf-8'

function Resolve-PythonPath([string]$Explicit) {
    if ($Explicit) {
        if (-not (Test-Path -LiteralPath $Explicit)) { throw "指定的 Python 不存在：$Explicit" }
        return (Resolve-Path -LiteralPath $Explicit).Path
    }
    foreach ($c in @('D:\py\python.exe', 'D:\py\python3.exe')) {
        if (Test-Path -LiteralPath $c) { return $c }
    }
    foreach ($name in @('python', 'python3')) {
        $cmd = Get-Command $name -ErrorAction SilentlyContinue
        if ($cmd -and $cmd.Source -and $cmd.Source -notlike '*WindowsApps*') { return $cmd.Source }
    }
    throw "未找到可用的 Python，请用 -Python 指定完整路径"
}

$LogDir = Join-Path $Root 'logs'
if (-not (Test-Path -LiteralPath $LogDir)) { New-Item -ItemType Directory -Path $LogDir | Out-Null }
$LogFile = Join-Path $LogDir ('run_c_pipeline_' + (Get-Date -Format 'yyyyMMdd_HHmmss') + '.log')
$script:Py = Resolve-PythonPath $Python
$script:Results = @()
$script:StepIndex = 0
$script:StepTotal = 0

function Write-Log([string]$Text) {
    Add-Content -LiteralPath $LogFile -Value $Text -Encoding UTF8
}

function Write-Head([string]$Text) {
    Write-Host ''
    Write-Host ('=' * 72) -ForegroundColor DarkGray
    Write-Host $Text -ForegroundColor Cyan
    Write-Host ('=' * 72) -ForegroundColor DarkGray
    Write-Log $Text
}

function Invoke-Step([string]$Name, [string[]]$ArgList) {
    $script:StepIndex++
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    Write-Head ("[{0}/{1}] {2}" -f $script:StepIndex, $script:StepTotal, $Name)
    Write-Host ("       {0} {1}" -f $script:Py, ($ArgList -join ' ')) -ForegroundColor DarkGray
    Write-Log ("       {0} {1}" -f $script:Py, ($ArgList -join ' '))
    $oldPref = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & $script:Py @ArgList 2>&1 | Tee-Object -FilePath $LogFile -Append
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $oldPref
    }
    $sw.Stop()
    $script:Results += [pscustomobject]@{ Step = $Name; Seconds = [math]::Round($sw.Elapsed.TotalSeconds, 1); ExitCode = $code }
    if ($code -ne 0) {
        Write-Host ("步骤失败：{0}（exit {1}）" -f $Name, $code) -ForegroundColor Red
        Write-Log ("步骤失败：{0}（exit {1}）" -f $Name, $code)
        throw "步骤失败：$Name"
    }
    Write-Host ("       OK  {0:N1}s" -f $sw.Elapsed.TotalSeconds) -ForegroundColor Green
    Write-Log ("       OK  {0:N1}s" -f $sw.Elapsed.TotalSeconds)
}

$ok = $false
$swTotal = [System.Diagnostics.Stopwatch]::StartNew()
$hasPytest = $false
try {
    Write-Head '角色 C 数据清洗/分析/存储流水线'
    Write-Log ("开始时间：{0}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'))
    Write-Host ("Python：{0}" -f $script:Py) -ForegroundColor Gray
    Write-Log ("Python：{0}" -f $script:Py)

    & $script:Py '-c' 'import pandas, numpy'
    if ($LASTEXITCODE -ne 0) {
        throw "缺少 pandas/numpy，请先执行：`"$script:Py`" -m pip install -r requirements.txt"
    }

    # 本地 .pytest_deps 作为 pytest 的兜底（未写入仓库依赖时也能运行），不存在则忽略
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

    $steps = @(
        @{ Name = '清洗 · clean.py'; Args = @('src/clean/clean.py', '--data', 'data/processed', '--history', 'data/raw_history.csv', '--out', 'data/clean') },
        @{ Name = '分析 · stats.py（9 图 + KPI）'; Args = @('src/analysis/stats.py', '--data', 'data/clean', '--out', 'data/clean/agg') },
        @{ Name = '对账 · reconcile.py'; Args = @('src/analysis/reconcile.py', '--data', 'data/clean', '--out', 'data/clean/agg') },
        @{ Name = '契约自检 · verify_contract.py'; Args = @('src/analysis/verify_contract.py', '--root', '.') }
    )
    if (-not $SkipDb) {
        $steps += @{ Name = '存储 · load_to_db.py（7 表 3 视图）'; Args = @('src/storage/load_to_db.py') }
    }
    if (-not $SkipTests) {
        if ($hasPytest) {
            $steps += @{ Name = '测试 · pytest -q'; Args = @('-m', 'pytest', '-q') }
        } else {
            Write-Warning '未检测到 pytest，回退到 unittest（请执行 pip install -r requirements-dev.txt 后使用 pytest）。'
            $steps += @{ Name = '测试 · unittest discover'; Args = @('-m', 'unittest', 'discover', '-s', 'tests', '-v') }
        }
    }
    if ($Demo) {
        $steps += @{ Name = '规则变更演示 · rule_change_demo.py'; Args = @('scripts/rule_change_demo.py') }
    }
    $script:StepTotal = $steps.Count

    foreach ($s in $steps) {
        if ($s.Args[0] -notlike '-m') {
            if (-not (Test-Path -LiteralPath (Join-Path $Root $s.Args[0]))) { throw "缺少脚本：$($s.Args[0])" }
        }
    }
    foreach ($s in $steps) { Invoke-Step $s.Name $s.Args }

    Write-Head '角色 C 流水线完成'
    $summaryText = $script:Results | Format-Table -AutoSize | Out-String -Width 200
    Write-Host $summaryText
    Write-Log $summaryText
    $elapsedText = ("总耗时：{0:N1} 秒；日志：{1}" -f $swTotal.Elapsed.TotalSeconds, $LogFile)
    Write-Host $elapsedText -ForegroundColor Gray
    Write-Log $elapsedText
    $ok = $true
} catch {
    Write-Host ''
    Write-Host ("执行中止：{0}" -f $_.Exception.Message) -ForegroundColor Red
    Write-Host ("日志：{0}" -f $LogFile) -ForegroundColor Yellow
    Write-Log ("执行中止：{0}" -f $_.Exception.Message)
} finally {
    $swTotal.Stop()
}
if ($ok) { exit 0 } else { exit 1 }
