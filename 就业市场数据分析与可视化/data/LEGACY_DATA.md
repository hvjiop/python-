# 数据目录标识（整改后）

## canonical（唯一口径）

| 路径 | 作用 | 谁是权威 |
|---|---|---|
| `data/raw/*_raw.csv` + `*.manifest.json` + `MANIFEST.json` | canonical raw 原件（含统一信封），raw 保持未修复 | `data/raw/MANIFEST.json` |
| `data/raw/raw_data.csv` | 岗位类 raw 合并视图（4,127 行） | 分来源 raw 文件 |
| `data/raw_repaired/` | mohrss 文本修复件 + repair_log + MANIFEST | `MANIFEST.json` |
| `data/raw/evidence/` | 真实请求日志归一化、日志原样拷贝、截屏快照、请求/截屏索引 | 各自 MANIFEST |
| `data/raw/verify_shots/` | 10 张抽样截屏 PNG（W2 2026-12） | `screenshot_index.csv` / `MANIFEST.json` |
| `data/processed/jobs_recent_1y_dedup.csv` | **唯一分析主表** 3,803 行 | `data/processed/MANIFEST.json` |
| `data/processed/jobs_recent_1y.csv` | 一年内全集 3,981 行，仅供对账 | 同上 |
| `data/processed/history_recent_1y.csv` / `history_full.csv` | 历史 18 / 54 条 | 同上 |
| `data/processed/city_total.csv` | 33/36 城归档真实总量 + 3 unavailable | `reconciliation.json` |
| `data/processed/removed_records.csv` 等 | 对账/去重逐条清单 | `reconciliation.json` |
| `data/handoff/` | 给 D 的 c4/c5/c6 派生交接表（不是 raw/不是新主表） | `data/handoff/MANIFEST.json` |

## legacy（不再作为分析输入）

- `data/raw_jobs.csv`、`data/raw_history.csv`：整改前的 W2/历史原始输入文件，现**仅**被 `build_raw_archive.py` 当作 canonical raw 的来源底稿读取（只读），下游一律读 `data/raw` / `data/raw_repaired`。
- `data/raw_jobs.jsonl`、`data/raw_jobs_20261204.jsonl`、`data/jobs_index*.json`：抓取过程断点/索引，本地缓存，不入 Git、不参与任何分析/统计。
- `data/demo_sample.csv`：历史 demo 样张，非交付统计。
- `data/history_seed.csv`：`spider.py --source history` 的人工核对种子输入，当前 raw_history 的底稿之一；不是分析主表。
- `data/jobs.db`：已由 `build_sqlite.py` 从 canonical processed 重建；与 `data/processed/recent_1y.db` 同表同数。
- 旧 `data/clean_jobs.csv`、`clean_jobs_valid.csv`、`clean_history.csv`、`qc_jobs_issues.csv`、`qc_history_issues.csv`、`authenticity_sample.csv` 已移入 `_archive/pre_remediation_outputs_20261227/`；旧 `data/clean_jobs*.csv` 仅代表旧 W2 清洗产物（1,175/1,173 行），**不再**是 canonical，不再被任何脚本当输入。
- `data/processed/formatted/` 与 `data/processed/recent_1y.db`、`data/jobs.db` 均由 canonical 重新生成，是交付/展示视图，不是 raw，也不作为去重上游。
- `_archive/pre_remediation_docs/` 保存整改前规划/旧口径文档，仅历史参考；当前口径以仓库 README 与 `docs/` 新文档为准。
