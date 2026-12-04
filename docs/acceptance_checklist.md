# 验收对照表（任务 1-5）

采集时间：2026-12-04 18:53—19:29（Asia/Shanghai）

## 任务 1 · 站点探查与反爬验证

| 验收项 | 结果 | 证据 |
|---|---|---|
| 第 1 周内完成 | ✅ 当日完成 | 本文件时间戳 |
| 页面结构分析 | ✅ 列表页/详情页选择器、SSR 结构、PUA 字体反爬 | `docs/site_survey_report.md` |
| 反爬策略记录 | ✅ 登录墙/验证码/频率限制/IP 封锁/WAF/字体反爬 | 同上第 2.4 节 |
| 最小 Demo 10-20 条 | ✅ 列表 20 条 + 详情 10 条 | `demo_probe.py`、`data/demo_sample.csv` |
| 字段可提取性 | ✅ 9 个字段逐项评估 | 同上第 7 节 |
| 源B 来源清单 | ✅ 国考/省考/事业单位/考研国家线/院校线 | 同上第 6 节 |
| 必要时调整数据源 | ✅ 放弃拉勾（WAF）、V2EX（不可达），主源改为实习僧 | 同上第 3-5 节 |

## 任务 2 · 爬虫工程开发

| 验收项 | 结果 | 证据 |
|---|---|---|
| 翻页 | ✅ `page=1..65`，1,299 个唯一 uuid | `spider.py` `collect_shixiseng` |
| 请求头伪装 | ✅ 真实 Chrome UA + Accept-Language + Referer | `HttpClient` |
| 合理延时 | ✅ 1.0-1.8 秒随机延时，单线程 | `--delay-min/--delay-max` |
| 异常捕获与重试 | ✅ 3 次重试；连续 8 次详情失败停止 | `spider.py` |
| 运行日志 | ✅ 每条 URL 的状态码/字节/耗时/是否 block | `logs/requests.jsonl`、`logs/spider.log` |
| 可重复运行 | ✅ `--resume` 断点续跑 | `data/raw_jobs.jsonl` |
| 严禁高频并发 | ✅ 无并发；1,308 次请求成功 1,301 次（99.46%），0 次 403/429/验证码 | `logs/requests.jsonl` |

## 任务 3 · 全量采集

| 验收项 | 结果 | 证据 |
|---|---|---|
| ≥1,000 条有效原始记录 | ✅ **1,200 条** | `data/raw_jobs.csv` |
| 覆盖 ≥6 个业务字段 | ✅ 9 个字段 | 字段完整率见 `docs/qc_report.md` |
| 岗位名字段 | ✅ 1,200/1,200 | 同上 |
| 薪资字段 | ✅ 1,200/1,200（含 155 条面议） | 同上 |
| 学历字段 | ✅ 1,200/1,200 | 同上 |
| 经验字段 | ✅ 1,200/1,200（790 条为“未标注”） | 源站未披露，未编造 |
| 城市字段 | ✅ 1,200/1,200 | 同上 |
| 技能字段 | ✅ 952/1,200（80.7%） | 描述未提技能时为空的弱字段 |
| 发布时间 | ✅ 2026-12-02 至 2026-12-04 | 全部为采集日前 3 天内 |
| 源B 历史数据 | ✅ 54 条 | `data/raw_history.csv` |
| 数据真实有效 | ✅ 10 条随机回访，标题+公司 10/10 匹配 | `data/authenticity_sample.csv` |

## 任务 4 · 数据落盘存储

| 验收项 | 结果 | 证据 |
|---|---|---|
| 源A 写入 `raw_jobs.csv` | ✅ 1,200 条 | `data/raw_jobs.csv` |
| 源B 写入 `raw_history.csv` | ✅ 54 条 | `data/raw_history.csv` |
| 字段命名/顺序一致 | ✅ 见字段字典 | `docs/data_dictionary.md` |
| 原始文本保留 | ✅ 只做 HTML 实体解码/PUA 剔除/空白归一 | `spider.py` |
| SQLite 进阶方案 | ✅ 4 张表 | `data/jobs.db`（jobs/history/clean_jobs/clean_history） |
| 支持多文件合并 | ✅ CSV 分源 + SQLite 同库 | 同上 |

## 任务 5 · 采集质量校验

| 验收项 | 结果 | 证据 |
|---|---|---|
| 字段完整性 | ✅ 逐字段缺失率 | `docs/qc_report.md` 第 1 节 |
| 去重 | ✅ 25 条重复，去重后 1,175 条 | 同上第 2 节 |
| 真实性抽查 | ✅ 10 条，标题+公司 10/10 | 同上第 4 节 |
| 薪资合理性 | ✅ 1K-100K 校验；1 条 5-10 元/天、1 条 100-0 元/天被标记 | `data/qc_jobs_issues.csv` |
| 招录/报名/竞争比 | ✅ 正整数、正值、复算校验；0 条异常 | `data/qc_history_issues.csv` |
| 清洗依据 | ✅ 去重键、阻断规则、异常口径 | `qc.py`、`docs/qc_report.md` |
| 清洗后数据 | ✅ `clean_jobs.csv` 1,175 条；`clean_jobs_valid.csv` 1,173 条 | `data/` |

## 已知缺口（如实说明）

1. **经验字段**：实习僧实习岗普遍不写经验要求，790/1,200 为“未标注”；这是源数据事实，不是漏采。
2. **技能字段**：站点无标准技能标签，`skills` 是从职位描述按词典抽取的弱字段；248 条描述未命中关键词。
3. **源B 数值字段**：国家线/合格线类记录天然没有招录/报名数；`recruit_num`/`apply_num`/`competition_ratio` 非空 14/54。未用 0 或推算值填充。
4. **拉勾/V2EX**：拉勾有阿里云 WAF，V2EX 当前网络不可达；已按任务 1 要求调整数据源，未破解 WAF。
5. **Git 仓库**：本地已写 `.git/config` 的 `origin`，但当前环境没有 git CLI/SSH key，未执行 commit/push。

## 复现命令

```powershell
pip install -r requirements.txt
python demo_probe.py
python spider.py --source shixiseng --target 1200 --pages 70 --resume
python spider.py --source history
python qc.py --verify-sample 10
python build_sqlite.py
```
