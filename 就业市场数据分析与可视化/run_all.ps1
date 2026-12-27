#Requires -Version 5.1
<#
.SYNOPSIS
    一键跑完整改后的 canonical 数据流水线：采集（可选）→ raw 归档 → 编码修复 → 分析主表 → 对账 → QC → 证据/配置校验 → 交接聚合 → 建库/格式化 → 完整性校验 → 测试。

.DESCRIPTION
    所有步骤默认串行执行，任一步失败立即停止并返回非 0 退出码。
    默认 -SkipCrawl 之外的联网采集行为保持原样（root spider.py）；离线复测建议：
    .\run_all.ps1 -SkipCrawl -Cutoff 2025-12-04 -Python D:\py\python.exe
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
#>
[CmdletBinding()]
param(
    [switch]$Fresh,
    [switch]$SkipCrawl,
    [switch]$History,
    [int]$Target = 1200,
    [string]$Cutoff = "",
    [string]$Python = ""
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

    & $script:Py @ArgList
    $code = $LASTEXITCODE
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
    & $script:Py '-c' 'import requests, bs4, openpyxl'
    if ($LASTEXITCODE -ne 0) {
        throw "Python 依赖缺失，请先执行：`"$script:Py`" -m pip install -r requirements.txt"
    }

    # 整改后固化截止日，保证 3,981/3,803 口径可复算；旧版默认取“今天往前一年”会漂移
    $CutoffValue = if ($Cutoff) { $Cutoff } else { '2025-12-04' }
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
    $steps += @{ Name = '归档 · canonical raw + manifest'; Args = @('build_raw_archive.py') }
    $steps += @{ Name = '修复 · raw_repaired 编码（保留 raw）'; Args = @('repair_raw.py') }
    $steps += @{ Name = '整理 · 近一年 canonical 分析视图'; Args = @('organize_recent_data.py', '--cutoff', $CutoffValue) }
    $steps += @{ Name = '对账 · 去重/城市总量/跨源跨期'; Args = @('build_reconciliation.py') }
    $steps += @{ Name = '质检 · 编码/时间/URL/薪资/去重（离线）'; Args = @('qc.py') }
    if (Test-Path -LiteralPath (Join-Path $Root 'logs\requests.jsonl')) {
        $steps += @{ Name = '证据 · 真实请求日志归一化/归档'; Args = @('build_evidence.py') }
    }
    $steps += @{ Name = '校验 · raw manifest/record_hash'; Args = @('verify_raw_archive.py') }
    $steps += @{ Name = '校验 · crawl_config 与代码一致'; Args = @('verify_crawl_config.py') }
    $steps += @{ Name = '校验 · 日志与截屏证据链'; Args = @('verify_evidence.py') }
    $steps += @{ Name = '交接 · D 图表数据 c4/c5/c6'; Args = @('build_handoff.py') }
    $steps += @{ Name = '文档 · 行业映射'; Args = @('build_industry_mapping.py') }
    $steps += @{ Name = '文档 · 源可行性/20 条样本'; Args = @('build_source_docs.py') }
    $steps += @{ Name = '建库 · data/jobs.db'; Args = @('build_sqlite.py') }
    $steps += @{ Name = '格式化 · Excel/CSV'; Args = @('format_data_tables.py') }
    $steps += @{ Name = '校验 · 完整性/SHA256/MANIFEST'; Args = @('verify_data_integrity.py') }
    $steps += @{ Name = '测试 · pytest 回归'; Args = @('-m', 'pytest', '-q', 'tests') }
    $script:StepTotal = $steps.Count

    foreach ($s in $steps) {
        foreach ($f in @($s.Args[0])) {
            if ($f -like '*.py' -and -not (Test-Path -LiteralPath (Join-Path $Root $f))) {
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
