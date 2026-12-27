# 近一年数据整理说明（整改后 canonical 分析视图）

- 生成时间：2026-12-27 18:07:11
- 截止日：2025-12-04；一年内 = 岗位日期 >= 2025-12-04
- 输入：`data/raw_repaired/`（mohrss 修复件）与 `data/raw/`（其余 canonical raw）；不再读取 `_archive` sqlite、`data/raw_jobs.csv`、`data/clean_jobs*.csv`。
- 版本标识：`jobs_recent_1y_dedup.csv` 为唯一分析主表（3,803 行）；`jobs_recent_1y.csv` 是去重前全集，仅供对账。

## 输出文件

| 文件 | 行数 | 说明 |
|---|---:|---|
| `jobs_recent_1y.csv` | 3981 | 一年内岗位全集，按 record_id 去重 |
| `jobs_recent_1y_dedup.csv` | 3803 | canonical 分析主表，business_key 去重（剔除 178 条疑似重复） |
| `history_recent_1y.csv` | 18 | 历史数据严格保留 year>=2026 |
| `history_full.csv` | 54 | 完整历史数据，供多年趋势参考 |
| `excluded_older_than_1y.csv` | 37 | 因日期早于截止日剔除的记录清单 |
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

## provenance 分级

| provenance_level | 行数 | 含义 |
|---|---:|---|
| `legacy_archive` | 2781 | 历史归档，原始请求证据缺失，不宣称可逐条回访 |
| `live_capture` | 1200 | 本次爬虫实际采集，有请求日志佐证 |

## 新增/统一字段

| 字段 | 说明 |
|---|---|
| `record_id` | 统一主键：`mohrss:<job_id>` / `shixiseng:<uuid>` |
| `source` / `source_group` | 具体批次 / 数据源大类；分析时按 source_group 聚合 |
| `salary_raw` / `salary_min` / `salary_max` / `salary_unit` | 原始薪资与解析值；单位可能是元/月或元/天 |
| `education` / `experience` | 学历/经验；归档数据编码失效时统一“未标注” |
| `skills` | 从描述抽取的技能标签（`|` 分隔），mohrss 修复后会抽取更完整 |
| `publish_date` | 发布日期 `YYYY-MM-DD`；归档实习僧缺失，保持空字符串 |
| `collected_at` | 采集时间，统一 `YYYY-MM-DD HH:MM:SS`（无 T/空格混用） |
| `date_basis` | 一年内过滤采用哪个日期：publish_date 或 collected_at |
| `publish_date_missing` | 1 = publish_date 缺失，按 fallback 规则以 collected_at 作为日期依据；0 = 有发布日期 |
| `provenance_level` | live_capture / legacy_archive / curated_public_source |
| `source_url_valid` | source_url 通过 http(s) 合法性检查为 1；legacy mohrss 为 0 |
| `record_hash` | canonical raw 行 SHA256，可回查 raw 归档 |
| `is_business_duplicate` | 统一 business_key 下是否重复；1 为被剔除的疑似重复 |

## 口径（B-02/B-03 裁决，详见 docs/口径对齐与裁决记录.md）

1. 时间：`collected_at` 全量统一为 `YYYY-MM-DD HH:MM:SS`，`publish_date` 为 `YYYY-MM-DD`；任何解析失败都会在 QC 报出。
2. publish_date 缺失 814 条（均为实习僧 2026W1 归档），不臆造发布日期；`publish_date_missing=1`，日期依据为 `collected_at`，`date_basis=collected_at`。
3. 中国公共招聘网学历/经验编码大面积失效，不猜测映射；`education`/`experience` 统一“未标注”，原始编码保留。
4. record_id 去重：同一 record_id 优先本次 2026-12 采集、其次字段更全、采集时间更新。
5. business_key = source_group + NFKC/casefold 后去空白标点的岗位名 + 公司 + 去“市”后缀的城市；同一键保留日期更新、本次采集优先、字段更全的记录。旧口径 3,804 → 3,803，唯一新增剔除 `mohrss:81850947`。
6. 历史数据 `history_recent_1y.csv` 按年份严格保留 2026；2025 及更早保留在 `history_full.csv`。
7. 描述中的手机号、邮箱已脱敏；mohrss 归档文本污染已在 `raw_repaired` 层修复，processed 不再二次解码。
8. 公共招聘网 `area_raw`/`area_county` 存在省级/区县混用，`city` 可能落到省级；`area_code` 已保留，城市总量加权见 `data/processed/city_total.csv` 与交接卡。

## 剔除统计

- 超过一年或日期缺失剔除：1 条（1 条 mohrss）。
- 历史数据剔除：36 条（year < 2026，完整数据另存 `history_full.csv`）。
- 从 raw 行数到 3,981 / 3,803 的完整守恒对账见 `docs/对账与去重口径.md` 与 `data/processed/reconciliation.json`。
