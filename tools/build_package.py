# -*- coding: utf-8 -*-
"""生成课程最终交付 zip（A-06）：排除 .git/缓存/旧日志/旧版本材料，包内附交付包清单。"""
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "就业市场数据分析与可视化_最终交付包.zip"

ROOT_FILES = [
    "README.md", "LICENSE", "THIRD_PARTY_LICENSES.md", "requirements.txt",
    "requirements.lock.txt", "run_all.ps1", "启动可视化大屏.bat",
    "spider.py", "qc.py", "build_sqlite.py", "organize_recent_data.py",
    "format_data_tables.py", "verify_data_integrity.py",
]

DIRS = ["src", "tests", "tools", "docs", "分工", "优化任务书"]

# data 目录：保留规范数据与来源归档，排除旧流水线产物与可重建本地库/临时文件
DATA_FILES = [
    "data/raw_jobs.csv", "data/raw_history.csv",
    "data/clean/clean_data.csv", "data/clean/quality_report.json",
    "data/clean/anomaly_list.csv",
]
DATA_DIRS = ["data/clean/agg", "data/processed"]

# report 目录：只放最终版本 + 最终截图；旧版 6 页 PPT 与旧单图截图不进最终包
REPORT_FILES = [
    "report/就业市场分析大屏.html",
    "report/就业市场数据分析报告.pdf",
    "report/就业市场数据分析报告.html",
    "report/就业市场数据分析_答辩.pptx",
    "report/screenshots/大屏全览.png",
    "report/screenshots/程序版联动大屏.png",
    "report/程序版使用说明.md",
    "report/第4周交付说明_可视化.md",
]

# 归档：仅纳入公共招聘网/实习僧 W1 原始 JSON 作为溯源证据（不含 22MB 历史 employment.db）
ARCHIVE_FILES = [
    "_archive/prototype/data/mohrss_2026W1.json",
    "_archive/prototype/data/mohrss_stratified.json",
    "_archive/prototype/data/shixiseng_2026W1.json",
]

EXCLUDE_DIR_NAMES = {".git", "__pycache__", ".venv", "venv", ".tools", ".tmp", ".pytest_cache"}
EXCLUDE_SUFFIX = {".pyc", ".pyo", ".log", ".tmp", ".miora"}


def walk(base: Path):
    for p in sorted(base.rglob("*")):
        if not p.is_file():
            continue
        if any(part in EXCLUDE_DIR_NAMES for part in p.parts):
            continue
        if p.suffix in EXCLUDE_SUFFIX:
            continue
        yield p


def collect():
    files = []
    for rel in ROOT_FILES + DATA_FILES + REPORT_FILES + ARCHIVE_FILES:
        p = ROOT / rel
        if p.exists():
            files.append(p)
        else:
            print(f"[warn] missing: {rel}")
    for d in DIRS + DATA_DIRS:
        base = ROOT / d
        if base.exists():
            files.extend(walk(base))
    # 报告截图仅纳入 fig_chart*.png（旧版单图 PNG 不入包）
    for p in sorted((ROOT / "report" / "screenshots").glob("fig_chart*.png")):
        files.append(p)
    # 去重保序
    seen = set()
    out = []
    for p in files:
        key = p.resolve()
        if key not in seen:
            seen.add(key)
            out.append(p)
    return out


MANIFEST = """# 最终交付包清单（就业市场数据分析与可视化）

> 生成日期：2026-12-27　|　配套：`README.md`、`docs/数字对账表.md`、`docs/交付目录与路径清单.md`

## 一、本包内容

| 目录/文件 | 内容 |
|---|---|
| `README.md` | 项目总览、快速开始、口径与真实性披露、文档索引、待整改项 |
| `src/` | 清洗（clean）、分析（analysis）、可视化与 FastAPI（dashboard）全部源码 |
| `spider.py`、`qc.py`、`build_sqlite.py`、`organize_recent_data.py`、`format_data_tables.py`、`verify_data_integrity.py` | 采集与数据流水线脚本 |
| `run_all.ps1`、`启动可视化大屏.bat` | 一键离线全链路（11 步）；Windows 程序版启动器 |
| `requirements.txt` / `requirements.lock.txt` | 精确锁定依赖（pandas 2.3.3、pyecharts 1.2.1 等） |
| `data/raw_jobs.csv`、`data/raw_history.csv` | 原始采集（1,200 条实习僧岗位 + 54 条历史） |
| `data/processed/` | 中间数据（3,981→去重 3,804、最近一年、formatted、MANIFEST、recent_1y.db 等） |
| `data/clean/` | **唯一分析源** `clean_data.csv`（3,803 × 59）、质量报告、规则、`agg/`（9 图聚合 + 4 KPI + agg_stats） |
| `report/` | 最终 PDF 报告（21 页）、报告 HTML、离线大屏 HTML、9 张单图 HTML、12 页答辩 PPT、最新截图（大屏全览/程序版/9 张图表裁剪） |
| `docs/` | 接口契约 v2.0、交付目录清单、数字对账表、AI 协作日志、合规与版权声明、PII 扫描报告、贡献说明、复现记录、答辩问答、演讲稿、演示流程、报告源稿及历史过程文档（含校正提示） |
| `优化任务书/` | A/B/C/D 四份整改任务书（docx） |
| `分工/` | 四角色课程分工历史文档（含校正提示） |
| `tests/test_repro.py`、`tools/` | 10 项回归测试；链接检查、PII 扫描、报告/PPT/PDF/打包脚本 |
| `_archive/prototype/data/*.json` | 公共招聘网与实习僧 W1 原始归档 JSON（溯源证据） |

## 二、有意排除项（仓库中仍可查历史）

- `.git/`、`.venv/`、`__pycache__/`、`*.pyc`、`*.log`（含 `logs/run_all_*.log` 与空日志）。
- 旧流水线产物 `data/clean_jobs.csv`、`data/clean_jobs_valid.csv`、`data/clean_history.csv`、本地 `data/jobs.db`（与 canonical 口径冲突/可重建）。
- `_archive/prototype/data/employment.db`（22 MB 历史库）及 `_archive` 中其他非必要原型文件。
- `report/就业市场数据分析_6页.pptx`（12 月 4 日旧版答辩，旧数字 1,173/42.9%/29.3%）、旧版单图截图 `chart1_*.png` 等（已被最终图表裁剪图替代）。
- `build_presentation.py`、`demo_probe.py` 等早期辅助脚本（历史仓库保留）。

## 三、验收命令（解压后于根目录执行）

```powershell
python -m pip install -r requirements.txt
powershell -ExecutionPolicy Bypass -File .\\run_all.ps1 -SkipCrawl   # 期望退出码 0，约 0.5–2.5 分钟
python src/analysis/verify_contract.py       # 通过 54 项，失败 0 项
python -m unittest discover -s tests -v      # 10 项通过
python tools/check_links.py                  # missing=0（zip 未含部分链接除外）
python tools/pii_scan.py                     # PII 命中 0
```

## 四、如实声明的缺口（不伪称完成）

1. **D-06 2–3 分钟演示视频**：当前缺失，未伪造录屏；本包提供 `docs/演示流程.md` 现场演示脚本与离线大屏供答辩使用。
2. **WS 实时接口**：`/ws/realtime` 当前为演示原型（每秒重读 CSV + 岗位数 ±3 随机抖动），非真实流计算；真实流引擎待 C-06/D-02。
3. **采集证据链**：raw manifest、crawl_config、请求日志、10 张 verify_shots 当前缺失/未入库；`source_url` 仅 51.5%，公共招聘网 1,843 条全空（B-01/B-03）。
4. **数据质量待办**：46 行描述含十六进制转义残留、`collected_at` 混用 T/空格、`job_category` 缺失 51.8%、`publish_date` 缺失 785 行（B-02/C-02）。
5. **历史文档**：部分过程文档仍含旧路径/旧数字，已在文首加校正提示，全文同步挂 C-07。
6. **第三方合规**：中国地图仅课堂演示（无审图号元数据）；echarts-wordcloud 原 LICENSE 文本未归档（A-07/D-06 待补）。
7. 环境：本审计机未安装 `pytest`/`websockets`（pip 联网超时）；测试用 unittest + TestClient，离线复现不受影响。
"""


def main():
    files = collect()
    with zipfile.ZipFile(OUT, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for p in files:
            arc = p.relative_to(ROOT).as_posix()
            z.write(p, arc)
        z.writestr("交付包清单.md", MANIFEST.encode("utf-8"))
    size_mb = OUT.stat().st_size / 1024 / 1024
    print(f"ZIP={OUT} files={len(files)+1} size={size_mb:.2f} MB")
    # 解压验证：CRC 测试
    with zipfile.ZipFile(OUT) as z:
        bad = z.testzip()
        print("testzip:", "OK" if bad is None else f"BAD {bad}")
        names = z.namelist()
        must = [
            "README.md", "LICENSE", "THIRD_PARTY_LICENSES.md", "requirements.txt",
            "src/analysis/stats.py", "src/dashboard/charts.py",
            "data/clean/clean_data.csv", "data/clean/agg/chart8_two_wave_compare.csv",
            "report/就业市场数据分析报告.pdf", "report/就业市场数据分析_答辩.pptx",
            "report/就业市场分析大屏.html", "report/screenshots/大屏全览.png",
            "docs/数字对账表.md", "docs/AI协作日志.md", "docs/复现记录.md", "docs/贡献说明.md",
            "docs/合规与版权声明.md", "docs/PII扫描报告.md", "交付包清单.md",
        ]
        missing = [m for m in must if m not in names]
        wrong = [n for n in names if "__pycache__" in n or n.startswith(".git/") or n.endswith(".log")]
        print("must missing:", missing or "none")
        print("excluded leaked:", wrong or "none")
        print("top-level entries:", sorted({n.split('/')[0] for n in names}))


if __name__ == "__main__":
    main()
