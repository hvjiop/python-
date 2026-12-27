# 分工 B｜数据采集工程师（整改后实际交付手册）

> 2026-12-27 整改版。原始角色任务书（W1–W5 规划）保存在 `_archive/pre_remediation_docs/分工_B_数据采集_原始.md`，仅历史参考；其中“参数一字不改/每条 URL/raw 已修复”等表述已按实物更正。当前口径以本文件、根 README 与 `docs/` 新文档为准。

## 一、当前负责与已交付

| 交付物 | 实际路径 | 状态/实测 |
|---|---|---|
| canonical raw 归档 | `data/raw/*_raw.csv`、`raw_data.csv`、逐文件 `*.manifest.json`、`MANIFEST.json` | 岗位 raw 4,127 + 历史 54；哈希/行数/信封/record_hash 校验 PASS115 |
| raw 文本修复层 | `data/raw_repaired/`、`repair_log.csv`、`repair_diff.md` | raw mohrss 43 行/421 tokens 污染；repaired 残留 0；processed 42→0 |
| 证据链 | `data/raw/evidence/`、`data/raw/verify_shots/`、`crawl_config.json` | 日志 1,851 行归一化（入批1,278）；10 张真实响应静态快照 PNG；config 20项通过 |
| 分析 canonical | `data/processed/jobs_recent_1y.csv` 3,981、`jobs_recent_1y_dedup.csv` 3,803 | 统一时间/flag/business_key；旧 3,804 唯一新增剔除 81850947 |
| 对账/城市总量 | `reconciliation.json`、`removed_records.csv`、`dedup_removed.csv`、`dedup_exceptions.csv`、`city_total.csv` | 4,127−324=3,803；33/36 城可用，3 城 unavailable |
| 质量报告与测试 | `qc.py`、`qc_report.json`、`qc_issues.csv`、`qc_missing_values.csv`、`tests/` | fatal=0、14 规则 PASS、2 条薪资异常保留标记；pytest 43 passed |
| 文档 | `docs/采集证据说明.md`、`数据质量报告.md`、`对账与去重口径.md`、`源可行性.md`、`行业映射.md`、`跨源一致性.md`、`跨期对比.md`、`口径对齐与裁决记录.md` | 真实数字自动导出，无待补空白 |
| 给 D 的交接 | `data/handoff/`、`docs/图表数据交接卡.md` | c4/c5/c6 可用长表+样本量/过滤/已知坑；D/A 签字待真人 |
| 爬虫工程 | `src/spider/parsers.py`、`cli.py`、`__init__.py`、`__main__.py`、`tests/fixtures/` | 离线 fixture：shixiseng list20/detail1/mohrss2/kaoyan69，哲学A [314,323,333,321,326] |

## 二、唯一入口与参数（crawl_config.json v1.0）

- 联网：`python -m src.spider --source shixiseng|history|all` 委托根 `spider.py` 既有实现；根 `spider.py` 保留兼容，也是实际联网解析实现。
- 离线：`python -m src.spider --fixtures-dir tests/fixtures --source all`（写 `report/offline_fixture_run/`，非真实采集）；`--limit`、`--dry-run`、`--config`、`--out` 可用。
- 生效参数：UA Chrome/120（与 W1 归档 UA池不同）、单线程、interval 1.0–1.8s、timeout25、retries3、proxy=false、target1200、max_pages80；`verify_crawl_config.py` 比对代码读取值 20 项 PASS。
- 参数来源：W2 由代码/日志观察；W1/mohrss 为 legacy 归档，只能从归档代码“声明”或完全不可还原，不能宣称两期一格不差。详见 [跨期对比](../docs/跨期对比.md)。
- 合规：仅公开页面，不登录、不绕过验证码/WAF、不采简历/联系方式、未用代理池；robots 探活只是记录不等同授权，见 [源可行性](../docs/源可行性.md)。站点可能间歇超时，别高频重试/并发。

## 三、关键口径（不要再写错）

1. raw 是 4,127 岗位行（不是3,981）；3,981 是一年内 record_id 全集；**3,803 才是唯一分析主表**。去重键 `source_group|NFKC(casefold(job_title))去空标点|同法(company)|同法(city)去尾缀市`，保留优先级沿用旧排序；唯一新增例外 `mohrss:81850947` 被剔除、`mohrss:81850945` 保留。逐条见 `docs/对账与去重口径.md`。
2. raw 不改，修复只写 `raw_repaired`；processed 只读修复件，clean 层不要重复解码。
3. provenance：W1 实习僧 + mohrss 两批 legacy（无原始日志/截屏，mohrss source_url 空）；W2 实习僧 live（source_url100%）；历史 curated_public_source。dedup URL 覆盖51.5%不是100%。
4. 时间：collected_at/crawled_at 全 `YYYY-MM-DD HH:MM:SS`；publish_date 为 `YYYY-MM-DD`，缺785（dedup）→ `publish_date_missing=1`、`date_basis=collected_at`，不编日期。
5. 薪资异常2条保留并标记 warn：`shixiseng:inn_g0ncd8kviimv`、`shixiseng:inn_nzs1jintkvdw`，不删不改。
6. 行业只用 shixiseng W2 `industry`（17类）；mohrss industry_code 缺官方码表只低置信/无法映射；job_category 是岗位类别不是行业。见 [行业映射](../docs/行业映射.md)。
7. 双期仅低置信描述性；不能写“参数一致/仅文件名日期不同”。chart2 “9/10湖北”本仓库无法复现，数据侧说明见 [图表数据交接卡](../docs/图表数据交接卡.md)。
8. c5 地图 3,803−全国7−香港3=3,793；未加权；city_total 33/36可用，3城 unavailable 不估算。
9. 截屏是 2026-12-27 真实响应静态快照渲染，非直播抓屏；其中4条已显示“当前职位已下线”，仅事后佐证，W1/mohrss 无截屏不补造。

## 四、一键复跑与验收

```powershell
.\run_all.ps1 -SkipCrawl -Cutoff 2025-12-04 -Python D:\py\python.exe
D:\py\python.exe -m pytest -q tests
# 关键结果：report/verification/raw_archive_check.json PASS115
#           config_consistency.json PASS20
#           evidence_check.json PASS32, 10 screenshots
#           data/processed/qc_report.json PASS fatal0, data/processed/MANIFEST.json 40 checks
```

- raw → processed 完整步骤与脚本见根 [README](../README.md)。旧 clean_jobs*.csv 等已移 `_archive/pre_remediation_outputs_20261227/`，不再作为输入；`data/LEGACY_DATA.md` 列明 canonical/legacy。
- 待真人确认（不伪造）：A/C 对去重、双期降级、加权口径；D 对 c4/c5/c6 签字；A 负责报告/PPT定稿改用新口径并撤下旧过度声明。详见 [口径对齐与裁决记录](../docs/口径对齐与裁决记录.md)。
- 未完成/缺口：无真实 kaoyan raw（仅解析器+fixture）；无 city_total 加权图；D 原图表文件/C 原 clean_data 不在仓库，B 只交可复算数据与口径，不替 D 改图或替 C 签收。
