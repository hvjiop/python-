# 就业市场数据分析与可视化

《Python 数据分析与可视化》课程大作业

用公开数据源分析就业市场的薪资结构、技能需求与区域分布，并通过 Pyecharts 构建交互式数据大屏。

---

## 项目概览

| 项 | 内容 |
|---|---|
| 选题方向 | 方向 A：区域就业市场与薪资竞争力分析 |
| 数据来源 | 中国公共招聘网（主）、实习僧（辅）、研招网（宏观） |
| 数据规模 | 主源 ≥1200 条 / 分层 ≥800 条 / 实习 ≥800 条 |
| 技术栈 | requests + BeautifulSoup + pandas + jieba + SQLite + pyecharts 1.2.1 |
| 团队规模 | 4 人 / 6 周 |

---

## 分析维度

### 截面分析（单时点）

| # | 维度 | 数据源 | 图表 |
|---|---|---|---|
| 1 | 学历 × 薪资相关性 | 实习僧 | 柱状图 |
| 2 | 城市薪资分布 | 公共招聘网 / 实习僧 | 箱线图 |
| 3 | 技能需求结构 | 实习僧 | 词云 |
| 4 | 城市 × 行业岗位密度 | 公共招聘网（分层） | 热力图 |
| 5 | 区域岗位分布 | 公共招聘网（分层） | 地图 |

### 双期对比（W2 / W4 两次采集）

| # | 维度 | 方法 | 图表 |
|---|---|---|---|
| 6 | 岗位结构变化 | 主键跨期追踪（持续/新增/下架） | Timeline |

### 宏观序列（官方多年数据）

| # | 维度 | 数据源 | 图表 |
|---|---|---|---|
| 7 | 考研国家线 5 年趋势 | 研招网 | 折线图 |
| 8 | 国考招录规模变化 | 公告人工整理 | 柱状图 |

---

## 目录结构

```
.
├── spider.py                  采集：实习僧岗位 + 公考/考研历史
├── qc.py                      质量校验与清洗（输出 clean_*.csv）
├── build_sqlite.py            CSV → SQLite（4 张表）
├── organize_recent_data.py    合并归档库与本次采集，按“近一年”整理
├── format_data_tables.py      生成 Excel / 中文表头 CSV
├── verify_data_integrity.py   24 项一致性校验 + SHA256 MANIFEST
├── build_presentation.py      生成 6 页答辩 PPT（需要 python-pptx）
├── demo_probe.py              最小采集 Demo（10-20 条）
├── run_all.ps1 / run_all.cmd  一键流水线
├── data/
│   ├── raw_jobs.csv           岗位原始数据
│   ├── raw_history.csv        公考/考研历史原始数据
│   ├── clean_jobs*.csv        去重/清洗后数据
│   ├── processed/             近一年整理数据（CSV + SQLite）
│   └── jobs.db                SQLite 库（不进 Git）
├── docs/                      项目文档与质检报告
├── report/                    分析报告与 PPT
├── logs/                      采集日志（requests.jsonl / spider.log）
└── _archive/                  归档（过程留档，不计入交付）
```

---

## 快速开始

### 环境依赖

```bash
pip install -r requirements.txt
```

核心依赖只有 `requests`、`beautifulsoup4`、`openpyxl`；生成 PPT 另需 `python-pptx`（可选）。

### 一键跑通

在项目根目录打开 PowerShell：

```powershell
.\run_all.ps1              # 断点续跑采集 + 质检 + 建库 + 整理 + 格式化 + 校验
.\run_all.ps1 -Fresh       # 先备份，再全量重采 1200 条
.\run_all.ps1 -SkipCrawl   # 不采集，只重跑下游
.\run_all.ps1 -History     # 只刷新公考/考研历史数据
```

也可以直接双击 `run_all.cmd`（结束时会暂停窗口）。

### 分步执行

```powershell
python spider.py --source all --target 1200      # 采集
python qc.py --verify-sample 10                  # 质检，产出 clean_*.csv
python build_sqlite.py                           # 建库 data/jobs.db
python organize_recent_data.py --cutoff 2025-12-06   # 近一年整理
python format_data_tables.py                     # Excel / 中文表头 CSV
python verify_data_integrity.py                  # 校验 + MANIFEST
python build_presentation.py                     # 可选：6 页 PPT
```

---

## 数据真实性保障

| 机制 | 做法 |
|---|---|
| **原始层只读** | 每份 raw CSV 配 `manifest.json`，记录 SHA256 |
| **每条可溯源** | 记录含 `source_url` / `crawled_at` / `crawl_batch` / `record_hash` |
| **请求日志** | `logs/` 记录每次请求的 URL、状态码、耗时、sleep 间隔 |
| **抽样截屏** | `data/raw/verify_shots/` 存 10 张网页截图，文件名对应记录 ID |
| **参数固化** | `crawl_config.json` 进 Git，两期采集参数一致 |
| **异常留档** | `data/clean/anomaly_list.csv` 保留原值，不静默删除 |

复算哈希：
```bash
certutil -hashfile data/raw/mohrss_W1_20261207.csv SHA256
```

---

## 已知数据局限

| 局限 | 影响 | 应对 |
|---|---|---|
| 公共招聘网学历字段 98.7% 为默认值 | 学历维度不可用 | 改用实习僧数据 |
| 公共招聘网描述字段中位仅 6 字符 | 词云不可用 | 改用实习僧描述正文 |
| `area_` 字段语义错乱 | 地区映射不可信 | 只用 `aab301` 行政区划码 |
| 原始翻页采集湖北占 79.6% | 地图失真 | 补做城市分层采集 |
| 无招聘历史快照 | 无法做多年趋势 | 招聘只做双期对比，宏观用官方数据 |
| 国考竞争人数不可获取 | 该指标删除 | 只保留招录规模 |

详见 [数据字典](docs/数据字典.md) 与 [数据局限备查](docs/数据局限备查.md)。

---

## 文档索引

| 文档 | 内容 |
|---|---|
| [数据字典](docs/数据字典.md) | 每个字段的实测分布、可用性、失效原因 |
| [接口契约](docs/接口契约.md) | 采集→清洗→可视化三处交接标准 |
| [维度定义](docs/维度定义.md) | 8 个分析维度的口径与数据源 |
| [数据存储规范](docs/数据存储规范.md) | CSV + SQLite 三层结构、表结构、Git 策略 |
| [排期总表](docs/排期总表.md) | 六周任务分解与依赖关系 |
| [决策记录](docs/决策记录.md) | 每个设计选择的结论与理由 |
| [洞察假设](docs/洞察假设.md) | 9 条待验证假设与报告主线 |

### 分工文件

| 角色 | 文件 |
|---|---|
| A 项目经理 & 数据架构 | [docs/team/A_项目经理.md](docs/team/A_项目经理.md) |
| B 数据采集工程师 | [docs/team/B_数据采集.md](docs/team/B_数据采集.md) |
| C 清洗与分析工程师 | [docs/team/C_清洗分析.md](docs/team/C_清洗分析.md) |
| D 可视化工程师 | [docs/team/D_可视化.md](docs/team/D_可视化.md) |

### 可视化交付（角色 D · 第 4–5 周）

可视化层严格只读 `data/clean/agg/` 的聚合结果与 `data/clean/clean_data.csv` 明细，不修改任何指标口径。

**一、静态大屏（离线单文件）**

双击 [就业市场分析大屏.html](report/就业市场分析大屏.html) 即可打开，ECharts、词云插件、中国地图全部内嵌，断网也能完整演示。含 4 张 KPI 卡片 + 9 张交互图表：

| # | 图表 | 类型 | 分析维度 |
|---|---|---|---|
| 1 | 学历 × 薪资 | 柱状图 | 学历与月薪均值/中位数 |
| 2 | 城市薪资分布 | 箱线图 | 各城市薪资离散度 |
| 2b | 城市月薪中位数 | 柱状图 | 各城市月薪中位数排序 |
| 3 | 经验 × 薪资 | 散点图 + 均值线 | 经验要求与日薪关系 |
| 4 | 城市 × 行业岗位密度 | 热力图 | 行业分布热度 |
| 5 | 区域岗位分布 | 地图（含南海诸岛） | 31 省级岗位量 |
| 6 | 技能需求 | 词云 | 技能词频 |
| 7 | 考研国家线趋势 | 折线图 | 近 5 年国家线 |
| 8 | 双期岗位变化 | 柱状图（红涨绿跌） | W2/W4 关键指标变化率 |

每图配 Tooltip / Toolbox（数据视图、下载、还原）；折线图带 DataZoom，热力图与地图带 VisualMap。核心单图在 [report/charts/](report/charts/)，截图在 [report/screenshots/](report/screenshots/)。

**二、程序版联动看板（FastAPI）**

运行时直接调用仓库脚本（`charts.build_all()` / `data_loader` / `filter_engine`），非静态数据：

```bash
pip install -r requirements.txt
python -m uvicorn src.dashboard.app:app --host 127.0.0.1 --port 8000
# 浏览器打开 http://127.0.0.1:8000/
```

- 筛选联动：城市 / 学历 / 岗位类别 / AI 开关，500ms 节流 + `setOption()` 增量更新
- WebSocket 实时监控：每秒推送聚合结果（岗位数、AI 占比、平均技能数、日薪/月薪中位数、城市 Top5）
- 交互式 API 文档：启动后访问 `/docs`

Windows 用户可直接双击根目录 [启动可视化大屏.bat](启动可视化大屏.bat)（或桌面同名文件），自动启动服务并打开浏览器。

**三、源码与文档**

| 文件 | 说明 |
|---|---|
| [src/dashboard/theme.py](src/dashboard/theme.py) | 深色商务配色与统一交互组件 |
| [src/dashboard/data_loader.py](src/dashboard/data_loader.py) | 聚合数据加载 |
| [src/dashboard/charts.py](src/dashboard/charts.py) | 9 张图表构建 |
| [src/dashboard/build_dashboard.py](src/dashboard/build_dashboard.py) | 单文件离线大屏生成 |
| [src/dashboard/filter_engine.py](src/dashboard/filter_engine.py) | 筛选实时聚合引擎 |
| [src/dashboard/app.py](src/dashboard/app.py) | FastAPI 后端 |
| [src/dashboard/static/index.html](src/dashboard/static/index.html) | 联动前端页面 |
| [第4周交付说明](report/第4周交付说明_可视化.md) / [程序版使用说明](report/程序版使用说明.md) | 详细交付与使用说明 |

地图使用含完整疆域（台湾省、南海诸岛）的标准中国地图，数据仅落在 31 个省级区域，无境外地图源。

---

## 数据来源声明

本项目数据来源于以下公开渠道，仅用于课程学习与学术分析：

- 中国公共招聘网（`job.mohrss.gov.cn`）— 人力资源和社会保障部主办
- 实习僧（`www.shixiseng.com`）— 公开实习岗位信息
- 中国研究生招生信息网（`yz.chsi.com.cn`）— 教育部主办

采集遵守合理频率限制（单线程，间隔 1.0-1.8 秒/请求），未使用代理池，未对目标站点造成压力。

---

## 数据整理（一年内）

脚本：[organize_recent_data.py](organize_recent_data.py)

合并来源：

- `_archive/prototype/data/employment.db` 中的 `clean_mohrss`（中国公共招聘网）与 `clean_shixiseng`（实习僧 2026W1）
- `data/raw_jobs.csv`（本次实习僧采集）
- `data/raw_history.csv`（公考/考编/考研历史）

截止日：**2025-12-04**（2026-12-04 往前一年）。

| 输出 | 行数 | 说明 |
|---|---:|---|
| [jobs_recent_1y.csv](data/processed/jobs_recent_1y.csv) | 3,981 | 全部一年内岗位，按 record_id 去重 |
| [jobs_recent_1y_dedup.csv](data/processed/jobs_recent_1y_dedup.csv) | 3,804 | 再按岗位名+公司+城市去重 |
| [history_recent_1y.csv](data/processed/history_recent_1y.csv) | 18 | 历史数据严格保留 2026 年 |
| [history_full.csv](data/processed/history_full.csv) | 54 | 完整历史数据，供多年趋势使用 |
| [excluded_older_than_1y.csv](data/processed/excluded_older_than_1y.csv) | 37 | 被剔除的 1 条岗位 + 36 条历史记录 |
| [recent_1y.db](data/processed/recent_1y.db) | — | 上述 4 张表的 SQLite 版本 |

口径、字段和限制见 [data/processed/README.md](data/processed/README.md)。

表格格式版：

- [近一年就业数据整理表.xlsx](data/processed/formatted/近一年就业数据整理表.xlsx)：7 个工作表，中文表头、A3 横向、冻结表头/筛选、月薪估算列
- [jobs_recent_1y_formatted.csv](data/processed/formatted/jobs_recent_1y_formatted.csv)：中文表头 + 完整职位描述
- [表格格式说明](data/processed/formatted/README.md)
- 预览：[岗位明细](docs/preview_jobs.png)、[历史数据](docs/preview_history.png)

生成脚本：[format_data_tables.py](format_data_tables.py)。

## 本次数据采集实现（2026-12-04）

| 项目 | 结果 |
|---|---|
| 岗位原始数据 | [raw_jobs.csv](data/raw_jobs.csv)，1,200 条 |
| 历史数据 | [raw_history.csv](data/raw_history.csv)，54 条 |
| 采集脚本 | [spider.py](spider.py) |
| 最小 Demo | [demo_probe.py](demo_probe.py)、[demo_sample.csv](data/demo_sample.csv) |
| 质量校验 | [qc.py](qc.py)、[qc_report.md](docs/qc_report.md) |
| 站点探查 | [site_survey_report.md](docs/site_survey_report.md) |
| 字段字典 | [data_dictionary.md](docs/data_dictionary.md) |
| 验收对照 | [acceptance_checklist.md](docs/acceptance_checklist.md) |
| 详细使用说明 | [data_pipeline_readme.md](docs/data_pipeline_readme.md) |
| SQLite | [jobs.db](data/jobs.db)（可由 `build_sqlite.py` 重建） |

- 数据采集窗口：2026-12-04 18:53—19:29，单线程，1.0-1.8 秒随机延时。
- 1,200 条岗位按“岗位名+公司+城市”去重后 1,175 条，有效 1,173 条。
- 发布时间全部在 2026-12-02 至 2026-12-04，均在采集日前 7 天内。
- 真实性抽查 10 条，标题+公司 10/10 匹配；1,308 次请求成功 1,301 次，0 次 403/429/验证码。
