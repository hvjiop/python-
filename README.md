# 就业市场数据分析与可视化（Python 数据分析与可视化 · 课程大作业）

> **选题方向 A：区域就业市场与薪资竞争力分析**（主源：实习僧实习岗位；辅源：中国公共招聘网全职岗位与公开考学历史数据）
> 课程：Python 数据分析与可视化（6 周）　|　团队：4 人角色分工（A 项目经理/数据架构、B 数据采集、C 清洗分析、D 可视化前端）
> 最终数据基线：**3,803 条清洗岗位 + 54 条历史记录**　|　可视化：**离线单文件大屏 9 图 + 4 KPI**、**FastAPI 联动看板**　|　报告：PDF 分析报告 + 答辩 PPT
> C 角色整改（C-01~C-07）已交付：清洗规则 clean-v2、9 图/KPI/结论、契约 69 项、对账 50 项、AI 人工复核、SQLite 7 表 + 3 视图、真实流计算引擎（D-02 接入待完成）与 34 项 C 测试。

## 1. 项目成果速览

| 模块 | 最终成果 | 入口 |
|---|---|---|
| 数据采集 | 实习僧原始岗位 1,200 条 + 公共招聘网归档 1,843 条 + 实习僧归档 W1 785 条，合并流水线 3,981 条；清洗后 **3,803 条 × 59 列**；历史 54 条（近一年 18 条） | [spider.py](spider.py)、[data/clean/clean_data.csv](data/clean/clean_data.csv) |
| 清洗与分析 | clean-v2：去重 178 行、编码修复 57 行、时间统一、PII 脱敏、薪资异常标记；9 个图表聚合 + 4 张 KPI + 12 条结论；契约校验、三方对账与 AI 人工复核 | [clean.py](src/clean/clean.py)、[stats.py](src/analysis/stats.py)、[reconcile.py](src/analysis/reconcile.py)、[agg](data/clean/agg)、[统计结论.md](docs/统计结论.md) |
| 存储与流计算 | SQLite `data/db/employment.db`（7 表 + 3 视图，19 项存储检查）；真实滑窗流计算引擎 `src/stream/engine.py`（D-02 的 `/ws/realtime` 接入待完成） | [schema.sql](src/storage/schema.sql)、[load_to_db.py](src/storage/load_to_db.py)、[engine.py](src/stream/engine.py) |
| 可视化大屏 | 离线单文件 HTML：学历薪资、城市薪资箱线、经验散点、城市×行业热力、省份地图、技能词云、考研国家线、双期对比、来源薪资趋势，共 9 图 + 4 KPI；DataZoom / VisualMap / Toolbox / Tooltip 交互 | [就业市场分析大屏.html](report/就业市场分析大屏.html) |
| 程序版联动 | FastAPI 动态筛选（城市/学历/岗位类别/AI）、`/api/*` 与 `/ws/realtime` 演示原型（真实流引擎已由 C-06 交付，D-02 接入待完成）；双击 [启动可视化大屏.bat](启动可视化大屏.bat) 启动 | [app.py](src/dashboard/app.py)、[程序版使用说明](report/程序版使用说明.md) |
| 分析报告 | PDF 报告《就业市场数据分析报告》含选题、数据、清洗、九图解读、双期对比、洞察建议、局限与复现附录 | [就业市场数据分析报告.pdf](report/就业市场数据分析报告.pdf)、[报告源稿](report/就业市场数据分析报告.html) |
| 答辩材料 | 最终答辩 PPT、逐页讲稿、问答手册与彩排要点 | [就业市场数据分析_答辩.pptx](report/就业市场数据分析_答辩.pptx)、[演讲稿_答辩.md](docs/演讲稿_答辩.md)、[答辩问答手册.md](docs/答辩问答手册.md) |
| 过程与合规 | AI 协作日志（3 个真实排错案例）、数字对账表、交付路径清单、合规与版权声明、PII 扫描报告、贡献说明 | [AI协作日志.md](docs/AI协作日志.md)、[数字对账表.md](docs/数字对账表.md)、[合规与版权声明.md](docs/合规与版权声明.md) |
| 最终交付包 | 课程最终 zip（不含 `.git`；2~3 分钟演示视频缺口见包内清单，由 D-06 待补） | [就业市场数据分析与可视化_最终交付包.zip](就业市场数据分析与可视化_最终交付包.zip) |

## 2. 核心分析结论（口径见 [数字对账表.md](docs/数字对账表.md)）

1. **学历对实习日薪有明确溢价**：硕士日薪中位数 225 元/天 vs 本科 175 元/天，**高 50 元/天（+28.6%）**；均值 259.81 vs 197.13 元/天（n=183 / 1,108；图①样本合计 n=1,767）。
2. **AI 技能需求最突出**：技能词频中“人工智能”出现 **773 次（20.33%，多标签口径，n=3,803）** 居首，大模型 244 次，两者合计 1,017 次；AI 相关岗位宽口径占比 **22.43%（853/3,803）**。100 条分层人工复核（50 阳性 + 50 阴性）：精确率 0.40（95% CI 0.260–0.535）、召回率 1.00（1.000–1.000）、F1 0.571、准确率 0.70；宽口径宜作“含 AI 提及/工具”的上限，详见 [统计结论.md](docs/统计结论.md)。
3. **经验要求在实习日薪上差异不显著**：在校/实习 201.29 元/天（n=122）vs 经验优先 196.44 元/天（n=221），置换检验 p=0.68（图③）。
4. **地域高度集中，月薪样本偏湖北**：岗位省份 TOP3 为湖北 908、上海 678、北京 569（地图合计 3,793，不含全国/港澳 10 条）；月薪 Top10 城市中 9 城位于湖北，**仅作样本内描述，不可外推全国**（图②b/图⑤注释）。
5. **双期对比呈“放量、降价、技能标签收敛”**（W1 归档 785 条 → W2 新采集 1,175 条，描述性对比）：岗位数 **+49.68%**、日薪均值 **−9.49%**（210.19→190.24 元/天）、中位 −5.71%；占比类指标用百分点差：AI 岗位占比 **+0.89pp**、人工智能技能 +4.63pp、Python **−16.06pp**、一线城市 −3.89pp；描述文本平均技能数 **−28.14%**（4.94→3.55）。**注意：W1 为归档数据、`publish_date` 100% 缺失，双期仅作描述性分析，不代表因果。**
6. **考研热度高位盘整**：14 个学科国家线 2025→2026 呈 9 涨 3 跌 2 平，平均 +1.5 分；哲学 A 类 321→326（图⑦；五年趋势见 `docs/统计结论.md`）。

## 3. 快速开始

### 3.1 环境要求

- Python ≥ 3.10（本地验证环境 Python 3.14.3）；依赖已精确锁定：`requirements.txt` + `requirements.lock.txt`。
- 核心依赖：`pandas==2.3.3`、`numpy==1.26.4`、`pyecharts==1.2.1`、`fastapi==0.143.0`、`uvicorn==0.54.0`、`openpyxl==3.1.5` 等。
- 安装：

```powershell
python -m pip install -r requirements.txt
# 可选：uvicorn 下真实提供 WebSocket 连接需安装 websockets>=12.0；
# 接口/WS 测试还需测试客户端依赖（当前 starlette 要求 httpx2，缺失时相关用例自动跳过）
# python -m pip install "websockets>=12.0" "httpx2"
# 测试依赖：python -m pip install -r requirements-dev.txt
```

### 3.2 一键离线复现（推荐）

```powershell
powershell -ExecutionPolicy Bypass -File .\run_all.ps1 -SkipCrawl
```

该命令不访问网络，使用仓库现有 raw 数据依次执行 13 步：`qc.py → build_sqlite.py → organize_recent_data.py → format_data_tables.py → verify_data_integrity.py → src/clean/clean.py → src/analysis/stats.py → src/analysis/reconcile.py → src/storage/load_to_db.py → build_dashboard → verify_contract.py → compileall → unittest`。任一步失败立即停止并返回非零退出码；`-SkipC` 可只跑非 C 步骤；日志写入 `logs/run_all_*.log`。C 角色独立流水线实测 36.6 秒（6 步全部通过），完整 13 步耗时取决于本机依赖与环境。

> 一键角色 C 流水线（清洗 → 统计 → 对账 → 契约 → SQLite → 测试）：
> ```powershell
> powershell -ExecutionPolicy Bypass -File .\run_c_pipeline.ps1
> # 或双击 / 直接运行 .\run_c_pipeline.cmd
> ```
> 如需重新采集（依赖目标站点可访问）：去掉 `-SkipCrawl`，可加 `-Target 1200`；仅刷新历史数据用 `-History`。默认 `--cutoff 2025-12-04` 与本仓库提交数据快照一致，保证可重复。

### 3.3 常用单独命令

```powershell
python src/clean/clean.py                 # 生成 data/clean/clean_data.csv 与质量报告
python src/analysis/stats.py              # 生成 data/clean/agg 下 9 个图表聚合 + KPI + 结论
python src/analysis/reconcile.py          # 三方口径对账（50 项）
python src/analysis/verify_contract.py    # 契约校验（69 通过 / 0 失败）
python src/storage/load_to_db.py          # 重建 data/db/employment.db（7 表 + 3 视图）
python -m src.dashboard.build_dashboard   # 重建 report/就业市场分析大屏.html
python verify_data_integrity.py           # 25 项完整性校验（会刷新带时间戳的 MANIFEST/报告）
python -m unittest discover -s tests -v   # 全量回归测试（44 项；缺失 API 测试依赖时自动跳过）
python tools/check_links.py               # Markdown 相对链接检查
python tools/pii_scan.py                  # PII 扫描（手机号/邮箱/身份证）
```

### 3.4 查看大屏

- **离线单文件**：直接双击打开 [report/就业市场分析大屏.html](report/就业市场分析大屏.html)（内嵌 ECharts、词云插件、中国地图，无外链，断网可用）。
- **程序版**：双击 [启动可视化大屏.bat](启动可视化大屏.bat)（自动查找 `.venv` 或 PATH 中的 python），或手动：
  ```powershell
  python -m uvicorn src.dashboard.app:app --host 127.0.0.1 --port 8000
  ```
  浏览器访问 `http://127.0.0.1:8000/`。接口说明见 [docs/接口契约.md](docs/接口契约.md) 第 4 节。

## 4. 数据口径与真实性说明（如实披露）

- **唯一分析源**：`data/clean/clean_data.csv`（3,803 行 × 59 列）。`data/processed/` 为中间产物；processed 去重保留 3,804 行、clean 删除 178 行去重后保留 3,803 行，相差 1 行（`mohrss:81850947`），对外统一采用 3,803 行；C-02 已将 clean 侧去重主键规范为 `job_title+company+city_std` 并写入规则文档（[数字对账表](docs/数字对账表.md) C05）。
- **溯源现状**：原始数据分布在 `data/raw_jobs.csv`（1,200 条实习僧）、`data/raw_history.csv`（54 条）与 `_archive/prototype/data/` 归档（mohrss）；`source_url` 仅 shixiseng 有（51.5%），mohrss 1,843 条全为空（不得编造）。**旧版 README 声称已有的 raw manifest、`crawl_config.json`、请求日志、10 张 verify_shots 截屏目前实际缺失或未入库**（`logs/` 仅 .gitkeep 且日志被 `.gitignore` 排除），已作为 B-01 整改项登记，不再作不实宣称。
- **清洗后数据质量**：clean-v2 已修复编码污染 57 行（452 处十六进制转义 + 24 处字面实体，残留 0）、统一 `collected_at` ISO 格式（原始 T/空格 2,781/1,200 行）、脱敏 1 行固话 PII、保留并标记 2 条薪资异常。仍有 `publish_date` 在 clean 中缺失 785 行（19.72%，原始缺失 814 行）、`job_category` 缺失 51.8%、`education_std=未标注` 1,843 条（均为 mohrss 月薪岗，不代表真实学历缺失）。详见 [quality_report.json](data/clean/quality_report.json) 与 [rules.md](docs/rules.md)。
- **原始数据未经修改声明**：`data/raw_jobs.csv` 与 `data/raw_history.csv` 保持原始采集内容；清洗/修复均在派生文件中进行。
- **本地回放说明**：`src/stream/engine.py` 已实现真实滑动窗口、TPS、阈值告警、热词与确定性回放（C-06 已交付并测试）；当前 `/ws/realtime` 接口仍为课堂演示原型（每秒重读 CSV + 岗位数 ±3 随机抖动），待 D-02 接入真实引擎，在接入完成前所有材料均如实标注。

## 5. 交付路径与文档索引

| 文档 | 作用 | 状态 |
|---|---|---|
| [docs/接口契约.md](docs/接口契约.md) | **v2.1 canonical 契约**：路径、agg 字段、单位、校验与 API | 已与代码对齐 |
| [docs/交付目录与路径清单.md](docs/交付目录与路径清单.md) | 实际目录 vs 任务书计划路径、历史文档校正说明 | 唯一事实版 |
| [docs/数字对账表.md](docs/数字对账表.md) | 30 项指标公式/数据源/n/权威值 + 10 项质量指标 + 10 项冲突关闭记录 | A-08 权威口径 |
| [docs/AI协作日志.md](docs/AI协作日志.md) | 3 个真实排错案例（pandas Categorical、pyecharts 1.2.1、编码漏检与伪实时） | 历史记录（C 轮次见文档内更新） |
| [docs/合规与版权声明.md](docs/合规与版权声明.md) + [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md) + [LICENSE](LICENSE) | 数据来源/使用边界、PII、地图与第三方许可 | 已提交（地图审图号与词云许可文本仍缺口，见声明） |
| [docs/PII扫描报告.md](docs/PII扫描报告.md) | raw + clean 18 个字段组合 PII 扫描，0 命中 | 已生成 |
| [docs/复现记录.md](docs/复现记录.md) | 环境版本、一键复现结果、校验/测试输出摘要 | 已生成 |
| [docs/就业市场数据分析报告.md](docs/就业市场数据分析报告.md) + [report/就业市场数据分析报告.pdf](report/就业市场数据分析报告.pdf) | 正式分析报告源稿与 PDF | A-03 |
| [docs/演讲稿_答辩.md](docs/演讲稿_答辩.md)、[docs/答辩问答手册.md](docs/答辩问答手册.md) | 答辩讲稿与 15 个高频问答（含数据真实性/局限） | A-05 |
| [docs/贡献说明.md](docs/贡献说明.md) | Git 历史贡献记录、各角色产出映射与待补提交说明 | A-06 |
| [docs/统计结论.md](docs/统计结论.md)、[docs/EDA报告.md](docs/EDA报告.md)、[docs/rules.md](docs/rules.md)、[docs/规则索引.md](docs/规则索引.md)、[docs/规则变更演示.md](docs/规则变更演示.md)、[docs/数据局限备查.md](docs/数据局限备查.md) | 分析结论、探索性分析、清洗规则及索引、规则变更演示、局限 | C-07 已同步 |
| [docs/数据存储规范.md](docs/数据存储规范.md)、[docs/维度定义.md](docs/维度定义.md) | 最终 7 表 + 3 视图规范与 3 条答辩 SQL、维度口径 | C-05/C-07 已同步 |
| [优化任务书_A_项目经理与数据架构.docx](优化任务书/优化任务书_A_项目经理与数据架构.docx) 等四份 | 整改标准（P0/P1/P2、验收硬指标） | 配套发布 |
| [分工/A_项目经理.md](分工/A_项目经理.md)、[分工/B_数据采集.md](分工/B_数据采集.md)、[分工/C_清洗分析.md](分工/C_清洗分析.md)、[分工/D_可视化.md](分工/D_可视化.md) | 课程 6 周角色分工历史记录（顶部已加路径/口径校正提示） | 历史留痕 |
| [report/程序版使用说明.md](report/程序版使用说明.md)、[report/第4周交付说明_可视化.md](report/第4周交付说明_可视化.md) | 程序版运行说明、第 4 周阶段记录 | 历史阶段 |
| [docs/排期总表.md](docs/排期总表.md)、[docs/数据字典.md](docs/数据字典.md)、[docs/决策记录.md](docs/决策记录.md)、[docs/acceptance_checklist.md](docs/acceptance_checklist.md) | 课程过程文档 | 历史阶段，引用前查校正说明 |

## 6. 已知局限与整改待办（对应四份优化任务书）

| 事项 | 当前状态 | 对应任务书 |
|---|---|---|
| 原始数据 manifest、日志、截屏、crawl_config、信封字段、source_url 补齐 | 未完成（本轮如实披露并改掉 README 旧声明） | B-01 / B-02 / B-05 |
| 清洗编码污染、时间格式混用、去重规则统一、双期可比性声明 | **C-02 已完成**（57 行编码修复、collected_at ISO 统一、去重 178 行与 clean-v2 规则）；B 侧 raw 溯源与双期数据可比性文档仍按 B 任务书推进 | B-02 / B-03；C-02 已完成 |
| 实时 WS 真实流计算（滑窗/TPS/阈值告警/热词 + deque + 重连） | **C-06 引擎已完成并测试**；`/ws/realtime` 仍为演示原型，D-02 接入待完成 | C-06 已完成；D-02 待完成 |
| 2~3 分钟系统演示录屏、D 角色缺失文档、图表/大屏进一步视觉与安全/API 加固 | 视频缺失；其余见任务书 | D-02~D-06 |
| 统计/文本口径验证（AI 人工标注 Precision/Recall、置信区间、多重比较、reconcile） | **C-03/C-04 已完成**（AI 100 条复核、精确率/召回率与 bootstrap CI、多重比较说明、单测） | C-03 / C-04 已完成 |
| SQLite 7 表 + 3 视图与存储校验 | **C-05 已完成**（19 项检查、3 条答辩 SQL、可删除重建） | C-05 已完成 |
| 测试体系、规则文档、统计结论、EDA/接口/存储文档同步 | **C-07 已完成**（34 项 C 测试 + 10 项 A/D 回归，共 44 项；规则索引/规则变更演示/一键流水线） | C-07 已完成 |
| 第三方许可缺口（echarts-wordcloud LICENSE.txt、china.json 审图号/来源） | 已在合规声明中如实标注，公开/商用前必须补齐或替换 | A-07 / D-06 |
| 历史文档旧路径/旧数字全文清理 | README/契约/清单/核心 C 文档已校正；部分过程性历史文档保留阶段记录并加校正说明 | C-07 / A-01 核心已同步 |

## 7. 团队分工与 Git 说明

- 实际课程分工与历史产出见 [分工](分工) 与 [docs/贡献说明.md](docs/贡献说明.md)。历史提交作者为 `buzhidaonie2`、`role-d`、`role-c`；本轮 A 角色整改（报告/PPT/AI 日志/契约/复现链路/合规/交付包及必要集成修复）由 `hvjiop` 完成并推送。
- 分支：`main`；服务地址：`git@github.com:hvjiop/python-.git`（远端 `origin`）。
- 产物生成纪律：`data/clean/**` 与 `data/db/**` 由 C 脚本生成、`data/raw/**` 归 B、`report/就业市场分析大屏.html` 归 D；生成物禁止手改，统一 `run_all.ps1 -SkipCrawl` 复现；C 角色可单独运行 `run_c_pipeline.ps1`。
- 详细 Git 并行协作方案见四份优化任务书执行附录及团队协作约定；最终交付包制作于 `就业市场数据分析与可视化_最终交付包.zip`。

## 8. 许可与引用

本项目自写代码与文档采用 MIT License（见 [LICENSE](LICENSE)）；原始数据版权归原网站/发布方所有，仅用于课程教学分析，不随本项目 LICENSE 再授权。第三方组件与地图合规说明见 [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)。引用分析结论请标注数据来源、样本量 n、口径与局限性（方法模板见报告与 [docs/统计结论.md](docs/统计结论.md)）。
