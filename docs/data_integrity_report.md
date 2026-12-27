# 数据完整性校验报告（整改后）

- 校验时间：2026-12-27 18:07:27；脚本：`verify_data_integrity.py`。
- 结论：**通过**（fatal=0，检查 40 项）。
- 截止日：2025-12-04；canonical 主表：`jobs_recent_1y_dedup.csv` 3,803 行；全量：`jobs_recent_1y.csv` 3,981 行。

## 1. 总量对账

| 环节 | 行数 | 说明 |
|---|---:|---|
| canonical raw 岗位 | 4,127 | W1 实习僧 832 + W2 1,200 + mohrss W1 1,200 + 分层 895 |
| raw 归档 fatal（salary_hi=0） | −46 | 保留 raw，不进 processed |
| mohrss 跨批同 job_id | −81 | 保留 crawled_at 较新的 strat 版 |
| 早于截止日 | −1 | mohrss:73445070 |
| 实习僧 W1/W2 record_id 重叠 | −18 | 保留 W2 本次 |
| 一年内全集 jobs_recent_1y | 3,981 | 3981=4127−46−81−1−18 |
| 业务键去重 | −178 | 140 组；唯一新剔除 mohrss:81850947 |
| canonical 分析主表 jobs_recent_1y_dedup | 3,803 | 3,803 + 324 = 4,127；3,981 − 178 = 3,803 |
| 历史 raw | 54 | history_recent_1y 18 + excluded history 36 |

## 2. 字段完整性（jobs_recent_1y 3,981 行）

| 字段 | 非空 | 缺失 | 完整率 |
|---|---:|---:|---:|
| `job_title` | 3981 | 0 | 100.0% |
| `company` | 3981 | 0 | 100.0% |
| `city` | 3981 | 0 | 100.0% |
| `salary_raw` | 3981 | 0 | 100.0% |
| `education` | 3981 | 0 | 100.0% |
| `experience` | 3981 | 0 | 100.0% |
| `collected_at` | 3981 | 0 | 100.0% |
| `publish_date` | 3167 | 814 | 79.55% |
| `industry` | 1200 | 2781 | 30.14% |
| `skills` | 1842 | 2139 | 46.27% |
| `record_hash` | 3981 | 0 | 100.0% |

说明：publish_date 缺失 814 条为实习僧 2026W1 归档，processed 已用 collected_at 作为 date_basis 并标 publish_date_missing=1；industry/skills 等空值表示源未提供/未命中，不猜填。
collected_at 全量统一 `YYYY-MM-DD HH:MM:SS`；业务去重去重后 publish_date 缺失 785（20.64%）。

## 3. 逐项检查

| 检查项 | 结果 | 详情 |
|---|---|---|
| jobs_recent rows = 3981 | ✅ PASS | actual=3981 |
| jobs_dedup rows = 3803 | ✅ PASS | actual=3803 |
| business duplicate diff = 178 | ✅ PASS | actual=178 |
| history_recent rows = 18 | ✅ PASS | actual=18 |
| history_full rows = 54 | ✅ PASS | actual=54 |
| history recent + excluded = full | ✅ PASS | 18 + 36 vs 54 |
| excluded total = 37 | ✅ PASS | actual=37 |
| excluded jobs = 1 | ✅ PASS | actual=1 |
| removed_records = 324 (4127 - 3803) | ✅ PASS | actual=324 |
| reconciliation assertions true | ✅ PASS | {'conservation_3803+324=4127': True, 'jobs_full_3981_minus_business_duplicates_178': True, 'history_18+36=54': True} |
| jobs record_id unique | ✅ PASS | rows=3981 unique=3981 |
| dedup record_id unique | ✅ PASS | rows=3803 unique=3803 |
| dedup == full non-duplicates | ✅ PASS | set equal |
| dedup has no business duplicates | ✅ PASS |  |
| all duplicate flags in 0/1 | ✅ PASS |  |
| duplicate flags count = 178 | ✅ PASS |  |
| new canonical fields exist | ✅ PASS | provenance_level,source_url_valid,publish_date_missing,record_hash,collected_at,date_basis |
| record_hash 64-hex all | ✅ PASS |  |
| provenance_level known | ✅ PASS | {'live_capture': 1200, 'legacy_archive': 2781} |
| collected_at format unified no T | ✅ PASS |  |
| publish_date missing == flag1 | ✅ PASS | missing=814, flag=814 |
| fallback date_basis consistent | ✅ PASS |  |
| live_capture source_url 100% valid | ✅ PASS |  |
| legacy missing URL explicit | ✅ PASS | mohrss 1967 full |
| core fields 100% non-empty | ✅ PASS | job_title,company,city,salary_raw,education,experience,collected_at,record_id,provenance_level,record_hash |
| all jobs have effective date | ✅ PASS | bad=0 |
| all jobs within one year cutoff | ✅ PASS | old=0 |
| no future jobs | ✅ PASS | future=0 today=2026-12-27 |
| salary anomalies documented (2 known) | ✅ PASS | min>max=['shixiseng:inn_g0ncd8kviimv']; out_of_range=['shixiseng:inn_nzs1jintkvdw'] |
| dedup retains 2 salary anomalies | ✅ PASS |  |
| qc overall PASS fatal=0 | ✅ PASS | {'status': 'PASS', 'fatal': 0, 'failed_rules': [], 'warnings': 2} |
| history ratio consistent | ✅ PASS | mismatch=0 |
| no phone/email in processed descriptions | ✅ PASS | pii=0 |
| no encoding residue in processed descriptions | ✅ PASS | polluted=0 |
| formatted jobs rows match | ✅ PASS | 3981 vs 3981 |
| formatted dedup rows match | ✅ PASS | 3803 vs 3803 |
| formatted history rows match | ✅ PASS | 18 vs 18 |
| sqlite counts match recent_1y.db | ✅ PASS | {"jobs_recent_1y": 3981, "jobs_recent_1y_dedup": 3803, "history_recent_1y": 18, "history_full": 54} |
| sqlite counts match jobs.db | ✅ PASS | {"jobs_recent_1y": 3981, "jobs_recent_1y_dedup": 3803, "history_recent_1y": 18, "history_full": 54} |
| excel row counts match | ✅ PASS | {"岗位明细": 3981, "岗位去重": 3803, "历史近一年": 18, "历史完整": 54, "剔除记录": 37} |

## 4. 已知异常

- 薪资下限 > 上限：1 条，`shixiseng:inn_g0ncd8kviimv`（salary_raw `100-0/天`，月薪估算下限 2,175 元、上限 0 元）。
- 月薪估算超出 1K–100K：1 条，`shixiseng:inn_nzs1jintkvdw`（salary_raw `5-10/天`，月薪估算 108.75–217.5 元）。
- 两条均保留在全集与去重主表，`is_business_duplicate` 不受影响；不静默删除/改写，统计与绘图时按 record_id 单独排除或说明。
- mohrss 1,843 条缺 source_url 属 legacy_archive 显式限制；实习僧 W1 785 条缺 publish_date 已 fallback 并标记；均不伪造。

## 5. 文件清单（SHA256）

| 文件 | 字节 | SHA256 |
|---|---:|---|
| `data/processed/jobs_recent_1y.csv` | 4,296,236 | `0391c9f8e7409ea3…` |
| `data/processed/jobs_recent_1y_dedup.csv` | 4,155,832 | `02bd2f4b41682cf5…` |
| `data/processed/history_recent_1y.csv` | 6,131 | `6687dc9da3a9e72e…` |
| `data/processed/history_full.csv` | 16,868 | `4a3efc34fe3263a4…` |
| `data/processed/excluded_older_than_1y.csv` | 5,566 | `ba72a1b170fa459a…` |
| `data/processed/removed_records.csv` | 83,279 | `6a57a20533daec4b…` |
| `data/processed/dedup_removed.csv` | 82,859 | `4a9eb1fc5d712348…` |
| `data/processed/dedup_exceptions.csv` | 733 | `bcf2e2dcc082fc74…` |
| `data/processed/city_total.csv` | 10,410 | `168c5c31a0f93b01…` |
| `data/processed/reconciliation.json` | 2,943 | `95fa4bf6e16c2a65…` |
| `data/processed/qc_report.json` | 14,693 | `e5478f836ded3287…` |
| `data/processed/recent_1y.db` | 10,678,272 | `e27af37b1abe7b43…` |
| `data/processed/formatted/jobs_recent_1y_formatted.csv` | 3,634,103 | `3afb760d638c8cbe…` |
| `data/processed/formatted/jobs_recent_1y_dedup_formatted.csv` | 3,522,572 | `be7a8e327c1818e3…` |
| `data/processed/formatted/history_recent_1y_formatted.csv` | 6,290 | `defaaff84af2e9d2…` |
| `data/processed/formatted/近一年就业数据整理表.xlsx` | 1,750,883 | `08514fd08b4d7770…` |

完整 SHA256 见 `data/processed/MANIFEST.json`。

## 6. 更多证据

- raw → processed 守恒：`data/processed/reconciliation.json`、`removed_records.csv`、`dedup_removed.csv`、`dedup_exceptions.csv`
- 质量规则：`data/processed/qc_report.json`、`docs/数据质量报告.md`；raw 校验：`report/verification/raw_archive_check.json`；证据链：`report/verification/evidence_check.json`。

