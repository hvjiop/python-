# 整改前旧输出归档（2026-12-27）

本目录仅留档，不参与 canonical 流水线：
- `clean_jobs.csv` / `clean_jobs_valid.csv` / `clean_history.csv`：旧 qc.py 只对 W2/历史原始文件做的清洗输出（旧口径：W2 1200→1175→1173；不是 3,803 分析主表）。
- `qc_jobs_issues.csv` / `qc_history_issues.csv`：旧版异常清单。
- `authenticity_sample.csv`：旧版线上回访抽样。

替代物：`data/processed/jobs_recent_1y_dedup.csv`（3,803 canonical 主表）、`data/processed/qc_report.json`、`data/processed/qc_issues.csv`、`data/processed/qc_missing_values.csv`。
