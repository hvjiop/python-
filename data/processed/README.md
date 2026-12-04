# 一年内数据整理说明

- 生成时间：2026-12-04 20:20:15
- 截止日：2025-12-04；一年内 = 日期 >= 2025-12-04
- 原始归档保留在 `_archive/prototype/data/` 与 `data/raw_*.csv`，本目录是分析用近期视图。

## 输出文件

| 文件 | 行数 | 说明 |
|---|---:|---|
| `jobs_recent_1y.csv` | 3981 | 全部一年内岗位，按 record_id 去重 |
| `jobs_recent_1y_dedup.csv` | 3804 | 再按“岗位名+公司+城市”去重 |
| `history_recent_1y.csv` | 18 | 历史数据严格保留 year>=2026 |
| `history_full.csv` | 54 | 完整历史数据，供多年趋势参考 |
| `excluded_older_than_1y.csv` | 37 | 被剔除的记录清单 |
| `recent_1y.db` | — | 上述 4 张表的 SQLite 版本 |

## 岗位来源

| source | 行数 |
|---|---:|
| `shixiseng_2026-12` | 1200 |
| `mohrss_2026W1` | 1119 |
| `mohrss_2026W1_strat` | 848 |
| `shixiseng_2026W1` | 814 |

| source_group | 行数 |
|---|---:|
| `shixiseng` | 2014 |
| `mohrss` | 1967 |

## 主要字段

| 字段 | 说明 |
|---|---|
| `record_id` | 统一主键：`mohrss:<job_id>` 或 `shixiseng:<uuid>` |
| `source` / `source_group` | 具体批次 / 数据源大类（mohrss、shixiseng） |
| `job_title` / `company` / `city` | 岗位、公司、城市 |
| `salary_raw` / `salary_min` / `salary_max` / `salary_unit` | 原始薪资与解析值；单位可能是元/月或元/天 |
| `education` / `experience` | 学历/经验；归档数据编码失效时统一“未标注” |
| `skills` | 从描述抽取的技能标签（`|` 分隔） |
| `publish_date` / `collected_at` / `date_basis` | 发布时间、采集时间、采用哪个日期做一年内判断 |
| `description` | 已脱敏的职位描述 |
| `headcount` / `job_category` | 招聘人数 / 岗位类别（公共招聘网） |
| `is_business_duplicate` | 同一 source_group 内“岗位名+公司+城市”是否重复 |

## 口径

1. 岗位优先使用 `publish_date`；实习僧 2026W1 归档没有发布时间，使用 `crawl_time` 并记入 `collected_at`，`date_basis=collected_at`。
2. 中国公共招聘网的学历/经验编码大面积失效，不猜测映射；`education`/`experience` 统一为“未标注”，原始编码保留在 `education_code`/`experience_code`。
3. 同一 `record_id` 只保留一条：优先本次 2026-12 采集，其次字段更全、采集时间更新。
4. `is_business_duplicate=1` 表示同一 source_group 内“岗位名+公司+城市”重复；`jobs_recent_1y_dedup.csv` 已剔除这些行，但保留多岗位/多招聘人数的可能性请谨慎使用。
5. 历史数据 `history_recent_1y.csv` 按年份严格保留 2026；2025 年及更早的记录在 `history_full.csv` 中保留，避免丢失趋势数据。
6. 描述中的手机号、邮箱已脱敏。
7. 公共招聘网 `area_raw`/`area_county` 存在“省级/区县”混用，`city` 可能落到省级；`area_code` 已保留，便于后续按 GB/T 2260 映射到地市。

## 剔除统计

- 岗位剔除：1 条（超过一年或日期缺失）。
- 历史数据剔除：36 条（year < 2026，完整数据另存 `history_full.csv`）。

## 数据完整性

运行 `python verify_data_integrity.py` 可复核：

- 岗位 3,981 条、去重 3,804 条、历史近一年 18 条、历史完整 54 条、剔除 37 条。
- 核心字段（岗位名、公司、城市、薪资原文、学历、经验、采集时间）100% 非空。
- CSV / SQLite / Excel 三处行数一致。
- 2 条已记录的薪资异常保留不改写，记录 ID 见 `docs/data_integrity_report.md`。
- SHA256 清单：`data/processed/MANIFEST.json`。
