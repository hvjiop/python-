# 数据完整性校验报告

- 校验时间：2026-12-04 20:40:19
- 结论：**通过**（致命问题 0 项，已记录异常 2 条）
- 一年内截止日：2025-12-04

## 1. 总量对账

| 环节 | 行数 | 说明 |
|---|---:|---|
| 公共招聘网 clean_mohrss | 2,049 | 按 job_id 去重后 1,968 |
| 实习僧归档 2026W1 | 832 | 唯一 uuid |
| 本次实习僧采集 | 1,200 | 唯一 uuid |
| 合并原始记录 | 4,000 | 1,968 + 832 + 1,200 |
| 一年内过滤 | 3,999 | 剔除 1 条 2025-03-04 |
| record_id 去重 | 3,981 | 归档与本次重复 uuid 18 条 |
| 业务键去重标记 | 3,804 | 另标记 177 条疑似重复 |

## 2. 字段完整性（jobs_recent_1y）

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

说明：`publish_date` 缺失的 814 条是实习僧 2026W1 归档，已用 `collected_at` 作为 `date_basis`；`industry`/`skills` 为空表示归档来源未提供，不用推测值填充。

## 3. 校验结果

| 检查项 | 结果 | 详情 |
|---|---|---|
| jobs_recent rows = 3981 | ✅ | actual=3981 |
| jobs_dedup rows = 3804 | ✅ | actual=3804 |
| business duplicate diff = 177 | ✅ | actual=177 |
| history_recent rows = 18 | ✅ | actual=18 |
| history_full rows = 54 | ✅ | actual=54 |
| history recent + excluded = full | ✅ | 18 + 36 vs 54 |
| excluded total = 37 | ✅ | actual=37 |
| excluded jobs = 1 | ✅ | actual=1 |
| jobs record_id unique | ✅ | rows=3981 unique=3981 |
| dedup sheet has no business duplicates | ✅ | non_zero=0 |
| all duplicate flags in 0/1 | ✅ | values=['0', '1'] |
| core fields 100% non-empty | ✅ | fields=job_title,company,city,salary_raw,education,experience,collected_at |
| all jobs have effective date | ✅ | bad=0 |
| all jobs within one year | ✅ | old=0 |
| no future jobs | ✅ | future=0 |
| salary anomalies documented | ✅ | min>max=1, out_of_range=1 |
| history ratio consistent | ✅ | mismatch=0 |
| no phone/email in descriptions | ✅ | pii=0 |
| formatted jobs rows match | ✅ | 3981 vs 3981 |
| formatted dedup rows match | ✅ | 3804 vs 3804 |
| formatted history rows match | ✅ | 18 vs 18 |
| sqlite jobs rows match | ✅ | 3981 |
| sqlite dedup rows match | ✅ | 3804 |
| sqlite history rows match | ✅ | {'jobs_recent_1y': 3981, 'jobs_recent_1y_dedup': 3804, 'history_recent_1y': 18, 'history_full': 54} |
| excel row counts match | ✅ | {"岗位明细": 3981, "岗位去重": 3804, "历史近一年": 18, "历史完整": 54, "剔除记录": 37} |

## 4. 已知异常

- 薪资下限 > 上限：1 条，记录 ID：shixiseng:inn_g0ncd8kviimv。
- 月薪估算超出 1K-100K：1 条，记录 ID：shixiseng:inn_nzs1jintkvdw。
- 上述异常保留在数据中，未删除/改写，供分析时按 `record_id` 排除或单独说明。

## 5. 文件清单（SHA256）

| 文件 | 字节 | SHA256 |
|---|---:|---|
| `data/processed/jobs_recent_1y.csv` | 3,965,566 | `881c3402b466c9f9…` |
| `data/processed/jobs_recent_1y_dedup.csv` | 3,840,330 | `91887aa684c5d4c0…` |
| `data/processed/history_recent_1y.csv` | 6,131 | `d0b8f009545f1f00…` |
| `data/processed/history_full.csv` | 16,868 | `358f54c11cf54a6c…` |
| `data/processed/excluded_older_than_1y.csv` | 5,566 | `ba72a1b170fa459a…` |
| `data/processed/recent_1y.db` | 9,777,152 | `04d32cba383eb624…` |
| `data/processed/formatted/jobs_recent_1y_formatted.csv` | 3,635,504 | `5ac66aaed29c0486…` |
| `data/processed/formatted/jobs_recent_1y_dedup_formatted.csv` | 3,524,165 | `1cf59db7926e0847…` |
| `data/processed/formatted/history_recent_1y_formatted.csv` | 6,290 | `64493c6568d1d528…` |
| `data/processed/formatted/近一年就业数据整理表.xlsx` | 1,750,301 | `dd74abf607efe15d…` |

完整 SHA256 见 `data/processed/MANIFEST.json`。

## 6. 结论

- 核心字段（岗位名、公司、城市、薪资原文、学历、经验、采集时间）100% 非空。
- 岗位、历史、排除记录、CSV、SQLite、Excel 六处行数一致。
- 未发现电话/邮箱泄露；日期均不早于一年截止日；历史竞争比复算一致。
- 学历/经验编码失效、行业/技能缺失属于源数据限制，保持空值/“未标注”，未编造。
