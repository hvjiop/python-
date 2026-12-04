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
├── src/
│   ├── spider/                 爬虫（4 个数据源）
│   ├── storage/                SQLite 建库与导入
│   ├── clean/                  清洗与特征工程
│   ├── analysis/               统计分析
│   └── dashboard/              可视化大屏
│       ├── charts/             每个图表一个模块
│       ├── assets/             echarts 本地化资源
│       ├── index.html          最终大屏
│       └── build_page.py       页面拼装
├── data/
│   ├── raw/                    原始数据（CSV + manifest）
│   ├── clean/                  清洗后数据
│   ├── agg/                    图表数据（8 CSV + KPI）
│   └── db/                     SQLite 库（不进 Git）
├── docs/                       项目文档
│   └── team/                   四份分工文件
├── report/                     数据分析报告
├── ppt/                        立项与答辩 PPT
├── demo/                       演示录屏
├── logs/                       采集日志
└── _archive/                   归档（过程留档，不计入交付）
```

---

## 快速开始

### 环境依赖

```bash
pip install -r requirements.txt
```

**关键版本**：`pyecharts==1.2.1`（注意：1.2.1 没有 `Tab` 和 `DraggablePageLayout`，大屏需手写 HTML 拼装）

### 一键跑通

```bash
# 1. 采集（每源约 2-3 分钟）
python src/spider/spider_mohrss.py
python src/spider/spider_mohrss_stratified.py
python src/spider/spider_shixiseng.py
python src/spider/spider_kaoyan.py

# 2. 建库并导入
python src/storage/load_to_db.py

# 3. 清洗
python src/clean/clean.py

# 4. 生成图表数据
python src/clean/features.py

# 5. 生成大屏
python src/dashboard/build_page.py
# 输出：src/dashboard/index.html（断网可直接打开）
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
