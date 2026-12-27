# 就业市场数据分析与可视化

《Python 数据分析与可视化》课程大作业 · 方向 A：区域就业市场与薪资竞争力分析

> **整改后口径（2026-12-27，基于提交 713f269 的 B 数据采集角色整改）**
> 本 README 已按仓库实物重写；旧版“每条都有 source_url / 参数一致 / raw 已修复”等过度声明已删除。旧规划文档保存在 `_archive/pre_remediation_docs/`，仅历史参考，不代表当前交付。

## 1. 当前权威产物（只用这一套）

| 层 | 路径 | 规模/说明 |
|---|---|---|
| canonical raw | `data/raw/`：5 个分来源 raw + `raw_data.csv` + 逐文件 `*.manifest.json` + `MANIFEST.json` | 岗位 raw **4,127**（实习僧 W1 832、W2 1,200、mohrss W1 1,200、mohrss 分层 895）；历史 raw **54** |
| raw 修复件 | `data/raw_repaired/` + `repair_log.csv` + `repair_diff.md` + `MANIFEST.json` | 仅修 mohrss 文本转义污染；raw 原始件不改；processed 只读修复件 |
| 证据 | `data/raw/evidence/`、`data/raw/verify_shots/`、`logs/requests.jsonl`（本地） | 真实请求日志归一化 1,851 行（含入批次 1,278）；**10 张** W2 抽样截屏 PNG；见 [采集证据说明](docs/采集证据说明.md) |
| 参数固化 | `crawl_config.json`（根） | `b-opt-2026-12-27-v1.0`；与 `spider.py`/CLI 读取值 20 项全一致 |
| 分析全集（对账用） | `data/processed/jobs_recent_1y.csv` | **3,981** 行（一年内，record_id 去重后） |
| **唯一分析主表** | `data/processed/jobs_recent_1y_dedup.csv` | **3,803** 行（统一业务键去重；引用数据/报告/图表都用它） |
| 历史 | `data/processed/history_recent_1y.csv` / `history_full.csv` | 18 / 54 条 |
| 质量与对账 | `data/processed/qc_report.json`、`docs/数据质量报告.md`、`data/processed/reconciliation.json`、`docs/对账与去重口径.md` | QC fatal=0、14 条规则 PASS；raw→主表逐条守恒 |
| 城市总量 | `data/processed/city_total.csv` | 33/36 城归档实测 total_jobs；济南/贵阳/西宁 unavailable，不估算 |
| 给 D 的交接 | `data/handoff/`、`docs/图表数据交接卡.md`、`docs/行业映射.md` | c4/c5/c6 可复算长表+口径/已知坑；D/A 签字待真人确认 |
| 交付展示 | `data/processed/formatted/`、`data/processed/recent_1y.db`、`data/jobs.db` | 均由 canonical processed 重建；不是上游输入 |
| 校验报告 | `report/verification/*.json` | raw archive PASS115 / config PASS20 / evidence PASS32；pytest 43 passed |

**核心对账：** raw 岗位 4,127 − 归档 fatal 46 − mohrss 跨批重复 81 − 早于截止日 1 − W1/W2 record_id 重叠 18 − 统一业务键重复 178 = **3,803**。等价：3,981 − 178 = 3,803；4,127 − 324 = 3,803。逐条清单 `data/processed/removed_records.csv`（324 行）、`dedup_removed.csv`（178 行）、`dedup_exceptions.csv`（唯一新增例外 `mohrss:81850947`，保留 `mohrss:81850945`）。

## 2. 数据真实性：现在到底有什么证据

| 机制 | 当前事实（可复算） |
|---|---|
| canonical raw 哈希/行数 | 每个 raw 数据文件（含合并 `raw_data.csv`）都有 manifest；`verify_raw_archive.py` 校验 sha256、行数、信封、record_hash 独立复算全 PASS |
| 每条信封 | 所有 raw 记录有 `record_id,source,crawl_batch,provenance_level,source_url,source_url_origin,crawled_at,crawled_at_origin,record_hash,schema_version`；processed 有 `record_hash,provenance_level,source_url_valid,publish_date_missing` |
| provenance 分级 | raw 岗位 4,127：`live_capture` 1,200（W2 实习僧）+ `legacy_archive` 2,927（W1 实习僧 + mohrss 两批）；历史 54 为 `curated_public_source`。dedup 主表：live 1,175 / legacy 2,628 |
| source_url | dedup 3,803 中有效 **1,960（51.5%）**：实习僧 1,960 全有；mohrss 1,843 全为空且显式 legacy。**不再声称每条可回访**；W1 实习僧 URL 是 uuid 规则重建，有 `source_url_origin` |
| 请求日志 | `data/raw/evidence/requests_raw_20261207.jsonl` 原样 1,851 行（真实 `logs/requests.jsonl` 拷贝）；归一化 `requests_log.jsonl` 新增 timestamp/elapsed/interval_s/batch_label；无 Cookie/Token。入 canonical 的 1,278 行（W2 1,276 + history 2）：ok 1,271 / failed 7 / blocked 0；其余重跑/演示日志真实保留但不混入本批次统计 |
| 抽样截屏 | `data/raw/verify_shots/` 10 张 1440×1500 PNG，可打开非空白；`screenshot_index.csv` 映射 record_id↔PNG；10/10 标题+公司严格匹配 raw。**如实披露**：由 2026-12-27 真实 HTTP 响应做静态快照（去 script/CSS 内联）后 Edge headless 渲染；其中 4 条页面当日已显示“当前职位已下线”，是事后复核不代表采集时状态。W1/mohrss 原截屏缺失不补造 |
| 参数固化 | `crawl_config.json` + `verify_crawl_config.py` 20 项 PASS；`spider.py` 实际读取 UA/interval/timeout/retries/target/pages。W1 参数不能完全还原，明确 legacy |
| 缺证不造 | `logs/` 中被 `.gitignore` 忽略的运行日志不冒充已跟踪；证据已复制在 `data/raw/evidence/` 进仓库。无原始日志的 legacy 批次 manifest 的 pages/interval=null |

## 3. 质量、编码与边界（必读）

- **编码**：raw mohrss 实测 43 行/421 个转义 token 污染（xff0c;/xff1a;/x7e;/x5c;n/ldquo;/rdquo;）；canonical processed（dedup）修复前 42 行 → 修复后 **0**。`docs/数据质量报告.md`/`repair_log.csv` 有前后对照。任务书写的“46 行”与实物不一致：46 恰是归档 SALARY_ZERO fatal 剔除行数，已在口径裁决中披露；未改数据凑数。
- **时间**：`collected_at`/`crawled_at` 全量统一 `YYYY-MM-DD HH:MM:SS`（不再混用 T/空格）；`publish_date` 为 `YYYY-MM-DD`。dedup 缺 `publish_date` **785/3,803=20.64%**（全为实习僧 W1 归档），已 `publish_date_missing=1`、`date_basis=collected_at` fallback，mismatch=0。
- **QC**：`qc.py` 离线运行，fatal=0、14 条规则全部 PASS；缺失/异常逐条 `qc_missing_values.csv`/`qc_issues.csv`。**2 条薪资异常保留并标记 warn**：`shixiseng:inn_g0ncd8kviimv`（100-0/天，min>max）、`shixiseng:inn_nzs1jintkvdw`（5-10/天，月薪估算108.75–217.5元），统计/画图按 record_id 排除或单列说明，未静默删除/改写。
- **缺失不补**：dedup 中 industry 缺 2,628（69.1%，仅 W2 有值）、skills 缺 2,010（52.9%）、job_category 缺 1,970（51.8%，仅 mohrss 有值）、headcount 缺 2,612（68.7%，仅 mohrss 有）、source_url 缺 1,843（48.5%）。`education/experience` 的 100% 非空含“未标注”占位，不是有效可用率。
- **双期只描述**：W1/W2 实习僧在采样框（关键词切片 vs 通用翻页）、UA、延时、字段抽取/时点上不同，W1 参数无法完全还原；**不支持“参数一致/仅日期不同”**。跨期覆盖与等级见 [跨期对比](docs/跨期对比.md)；仅低置信描述性分析。
- **城市总量/加权**：`city_total.csv` 33 城可用（归档实测 total_jobs 合计22,318、sampled_count合计895），3 城 unavailable；`weighted=false` 的 c5 未加权，不能写成真实岗位总量估计。加权需 A/C/D 确认 33 城覆盖缺口与权重。
- **行业**：仅实习僧 W2 `industry` 可用（17类，“不限”为特殊类）；mohrss `industry_code` 12码缺官方码表，只低置信经验推断/无法映射；`job_category` 是岗位类别不是行业。见 [行业映射](docs/行业映射.md)。
- **时效**：招聘信息具有时效，抓取/复核日期不同状态会变化；raw 是历史采集快照，不应把事后页面状态等同于采集时。

## 4. 快速开始 / 复跑

环境：Python 3.14（本机 `D:\py\python.exe` 已装 requests/bs4/openpyxl/pytest/Pillow）；`pip install -r requirements.txt`。B 新增代码仅用标准库/requests/bs4/openpyxl/Pillow（截屏生成脚本还需要本机 Microsoft Edge；日常离线校验不需要网络/Edge）。

```powershell
# 全离线重跑（不重新联网采集；证据重生成截屏需要缓存响应，不包含在此命令）
.\run_all.ps1 -SkipCrawl -Cutoff 2025-12-04 -Python D:\py\python.exe

# 分步：canonical raw → 修复 → 分析视图 → 对账 → 质检
D:\py\python.exe build_raw_archive.py
D:\py\python.exe repair_raw.py
D:\py\python.exe organize_recent_data.py --cutoff 2025-12-04
D:\py\python.exe build_reconciliation.py
D:\py\python.exe qc.py

# 校验/证据/交接
D:\py\python.exe verify_raw_archive.py
D:\py\python.exe verify_crawl_config.py
D:\py\python.exe verify_evidence.py
D:\py\python.exe build_handoff.py
D:\py\python.exe build_industry_mapping.py
D:\py\python.exe build_source_docs.py
D:\py\python.exe build_sqlite.py
D:\py\python.exe format_data_tables.py
D:\py\python.exe verify_data_integrity.py

# 测试（43 passed）
D:\py\python.exe -m pytest -q tests

# 离线 fixture 全链路（真实响应裁剪；输出 report/offline_fixture_run，不是真实采集）
D:\py\python.exe -m src.spider --fixtures-dir tests/fixtures --source all
D:\py\python.exe -m src.spider --fixtures-dir tests/fixtures --dry-run
```

联网采集仍由 `spider.py`（root 兼容实现）执行，`python -m src.spider --source shixiseng|history|all` 会委托它；`src/spider/cli.py` 是统一入口 + 离线 fixture 实现。不要为了截图/演示高频抓站。`build_screenshots.py` 仅从已保存的本机真实响应缓存重渲染，不重新抓站；`build_evidence.py` 从 `logs/requests.jsonl` 原样归档。

## 5. 目录结构（整改后新增/关键）

```
README.md                      本文件（权威索引/口径）
crawl_config.json              固化参数 v1.0
spider.py                      联网采集实现（兼容入口）
src/spider/                    parsers.py 纯解析器 + cli.py 统一入口 + __init__/__main__
src/pipeline/                  common.py 口径/哈希 + qc_rules.py 编码/QC规则
build_raw_archive.py           raw canonical + manifests
repair_raw.py                  raw_repaired 修复件
organize_recent_data.py        canonical 分析视图（时间/flag/business_key）
build_reconciliation.py        对账/去重/城市总量/跨源跨期
qc.py                          离线质量规则与报告
build_evidence.py              真实请求日志归档/归一化
build_screenshots.py           截屏证据重建（需 .tmp/shots_work 缓存 + Edge）
build_handoff.py               给 D 的 c4/c5/c6 聚合
build_industry_mapping.py      行业映射
build_source_docs.py           源可行性 + 20 条样本
verify_raw_archive.py          校验 raw manifest/sha/record_hash/evidence一致性
verify_crawl_config.py         config↔代码值对照
verify_evidence.py             日志/截屏证据链校验
verify_data_integrity.py       processed/SQLite/Excel/manifest 校验
build_sqlite.py / format_data_tables.py  由 canonical 重建展示副本
run_all.ps1 / run_all.cmd      一键离线流水线（含 pytest）
tests/                         test_spider_parsers.py / test_qc_rules.py / test_qc_pipeline.py + fixtures
data/raw/ · data/raw_repaired/ · data/processed/ · data/handoff/   见 data/LEGACY_DATA.md
_archive/                      只读底稿 + 旧文档/旧输出归档（历史参考）
report/verification/           各校验脚本 JSON 结果
report/offline_fixture_run/    离线 fixture 演示产物（非真实采集）
```

## 6. 文档索引（当前有效）

| 文档 | 内容 |
|---|---|
| [采集证据说明](docs/采集证据说明.md) | raw/修复件/日志/截屏/manifest/provenance/证据缺口与复算命令 |
| [数据质量报告](docs/数据质量报告.md) | 编码/时间/缺失/薪资/去重/逐规则 PASS-FAIL；同内容旧链接 [qc_report](docs/qc_report.md) |
| [对账与去重口径](docs/对账与去重口径.md) | 4,127→3,803 守恒、81850947 例外、历史 54 对账、逐条清单 |
| [跨源一致性](docs/跨源一致性.md) | 按来源覆盖/缺失真实统计、使用边界 |
| [跨期对比](docs/跨期对比.md) | W1/W2 参数逐项差异、覆盖与可比性等级、建议图注 |
| [口径对齐与裁决记录](docs/口径对齐与裁决记录.md) | D01–D10 裁决、待 A/C/D 真人确认事项，不伪造签字 |
| [源可行性](docs/源可行性.md) · [20 条样本](docs/源可行性_20条样本.csv) | URL/探活/robots 实测/风险/真实样本 |
| [行业映射](docs/行业映射.md) | shixiseng 17 类全处置；mohrss 12 码可解释/无法映射原因 |
| [图表数据交接卡](docs/图表数据交接卡.md) | c4/c5/c6 数据路径、字段、过滤、样本量、已知坑、签字栏 |
| [数据完整性校验报告](docs/data_integrity_report.md) | 40 项校验 PASS，manifest 哈希 |
| [数据目录标识](data/LEGACY_DATA.md) | canonical vs legacy；旧 clean_jobs/formatted 处置 |

## 7. 待确认与未关闭事项（如实列出）

- **签字待真人**：本环境单人整改，无法代替 D/A/C 签字；`docs/图表数据交接卡.md` 的 D 接收签字、A 的项目确认仍为空。`口径对齐与裁决记录.md` 列明需 A/C/D 确认的去重、双期降级、加权口径、报告/PPT 注记等。
- **原始证据缺口不可补**：W1 实习僧、mohrss 两批无原始请求日志/截屏/逐次参数；已 legacy 降级，不宣称可回访。W2 截屏是事后静态快照且 4 条已显示下线，不能再声称“当前在招”。
- **报告/PPT 发布稿**：旧 `report/就业市场数据分析_6页.pptx`、旧演讲稿、旧图表预览图是整改前产物（旧口径），已移入 `_archive/pre_remediation_report/` 与 `_archive/pre_remediation_docs/`，当前 `report/` 只放校验结果/离线 fixture 证据；`build_presentation.py` 是旧生成器，不在 run_all 内。A 主笔定稿时应按新口径重做；B 不负责替 A 定稿。
- **未交付真实 kaoyan raw**：只补了离线解析器与真实片段 fixture（14 学科，哲学 A 2022→2026=[314,323,333,321,326]）；历史 54 条里不包含所有考研多年线，不能把 fixture 当采集交付。D3 若要正式出图仍需 A/B 决定补采。
- **未实现 city_total 加权图**：仅交数据与说明，c5 当前交接为未加权岗位条数；不得把旧“加权修正”说法当真。
- **原任务书中的图表文件/旧 clean_data.csv 不在仓库**：本仓库无 D 的 dashboard/chart 文件、无 C 的 data/clean/clean_data.csv，因此无法替 D 实际改图或签收 C 输出；仅交可复算数据+对齐口径。
