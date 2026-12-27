# 招聘岗位 × 公考/考研历史数据采集项目

对应任务 1-5：站点探查 → 爬虫工程 → 全量采集 → 数据落盘 → 质量校验。

- 主数据源：**实习僧**（公开实习岗位）
- 历史数据源：国家公务员局公告/华图统计表、事业单位联考公开报道、教育部考研国家线公开转录、院校复试线报道
- 采集时间：**2026-12-04 18:53—19:29**（全部数据在 36 分钟内完成，满足“一周内完成数值采集”）
- 代码仓库：`git@github.com:hvjiop/python-.git`（本地 `.git/config` 已配置 origin）
- 采集方式：`requests + BeautifulSoup`，单线程，随机延时 1.0-1.8 秒，失败重试 3 次，逐 URL 日志
- 合规声明：只抓公开页面；不登录、不采集简历/联系方式、不绕过验证码或 WAF、不并发轰炸

---

## 1. 快速开始

```powershell
# 1) 安装依赖（本项目在 Python 3.14 + requests 2.34 / bs4 4.15 下验证）
pip install -r requirements.txt

# 2) 最小可抓取性 Demo（1 页列表 + 10 条详情）
python demo_probe.py

# 3) 采集岗位：目标 1200 条（含去重余量），详情页补齐字段
python spider.py --source shixiseng --target 1200 --pages 70 --resume

# 4) 采集历史数据（华图国考 + 考研国家线 + 人工核对种子）
python spider.py --source history

# 5) 质量校验（默认回访 10 条原始页面）
python qc.py --verify-sample 10

# 6) 可选：写入 SQLite
python build_sqlite.py
```

如果中途中断，直接加 `--resume` 重跑：列表索引在 `data/jobs_index.json`，明细断点在 `data/raw_jobs.jsonl`。

---

## 2. 目录结构

```
.
├─ spider.py                  # 采集主脚本（源A + 源B）
├─ demo_probe.py              # 任务1 最小 Demo
├─ qc.py                      # 任务5 质量校验 + 报告生成
├─ build_sqlite.py            # 可选：CSV -> SQLite
├─ requirements.txt
├─ data/
│  ├─ jobs_index.json         # 列表页索引（uuid + 列表字段）
│  ├─ raw_jobs.jsonl          # 明细断点（逐条追加，可 resume）
│  ├─ raw_jobs.csv            # 源A 原始岗位数据（交付物）
│  ├─ raw_history.csv         # 源B 原始历史数据（交付物）
│  ├─ history_seed.csv        # 人工核对的公开历史数据（带来源 URL）
│  ├─ clean_jobs.csv          # 去重后岗位（附质检标记）
│  ├─ clean_jobs_valid.csv    # 去重且无阻断性问题
│  ├─ clean_history.csv       # 去重后历史数据
│  ├─ qc_jobs_issues.csv      # 岗位异常清单
│  ├─ qc_history_issues.csv   # 历史数据异常清单
│  ├─ authenticity_sample.csv # 真实性回访抽样
│  ├─ demo_sample.csv         # 最小 Demo 样例
│  └─ jobs.db                 # 可选 SQLite
├─ docs/
│  ├─ site_survey_report.md   # 任务1 站点探查报告
│  ├─ data_dictionary.md      # 字段字典
│  └─ qc_report.md            # 任务5 校验报告（自动生成）
└─ logs/
   ├─ spider.log              # 运行日志（每条 URL 的成功/失败/耗时）
   └─ requests.jsonl          # 结构化请求日志
```

---

## 3. 数据规模与字段

### 源A 岗位

- `raw_jobs.csv`：**1,200 条**原始岗位；按“岗位名+公司+城市”去重后 **1,175 条**，其中 1,173 条无阻断性问题
- 必含字段：`job_title`、`company`、`salary_raw`、`education`、`experience`、`city`、`skills`、`industry`、`publish_date`
- 附加字段：`job_id`、`source_url`、`collected_at`、`days_per_week`、`duration`、`description`，便于回访与复现
- 每条记录均可通过 `source_url` 回到原始详情页核对
- 发布时间分布：2026-12-02 至 2026-12-04，全部为采集日前 3 天内新刷新岗位
- 字段完整率：岗位名/公司/薪资/学历/经验/城市/行业/发布时间均为 100%；`skills` 80.7%（描述未提技能时为空）

### 源B 历史数据

- `raw_history.csv`：**54 条**（2019-2026 国考全国汇总 8 条；2024-2026 国考合格线 9 条；2025 省考 23 省联考汇总 1 条；2024 事业单位联考 5 条；2025-2026 考研国家线 28 条；2025 院校复试线 3 条）
- 字段：`category`、`job_or_school`、`recruit_num`、`apply_num`、`competition_ratio`、`score_line`、`year`
- 附加字段：`region`、`source`、`source_url`、`collected_at`、`note`
- 未披露字段保持为空，不推算、不编造

字段口径见 [docs/data_dictionary.md](docs/data_dictionary.md)。

---

## 4. 采集实现要点

1. **SSR 解析**：实习僧列表页数据在 `window.__NUXT__`，是“函数参数 + 对象字面量”而非 JSON。`spider.py` 内置 `JsLiteralParser`，解析参数映射后还原岗位数组。
2. **字体反爬处理**：列表页标题含 PUA 图标字符，会吃掉“一”等汉字；流程设计为“列表页发现 uuid → 详情页取 `.new_job_name`”，并在清洗时剔除 PUA 码点。
3. **限速与重试**：所有请求经过 `HttpClient`，随机延时 1.0-1.8 秒；失败重试 3 次；连续 8 次详情失败自动停止，避免把封禁误判为“没数据”。
4. **日志与断点**：每条请求写 `logs/requests.jsonl`（URL、状态码、字节数、耗时、是否 block、错误）；明细逐条追加 `raw_jobs.jsonl`，支持 `--resume`。
5. **原始优先**：只做 HTML 实体解码、PUA 剔除、空白归一；不改写薪资/学历/经验原文。
6. **源B 采集**：华图国考表用 `BeautifulSoup` 解析；考研国家线通过 GitHub API 读取公开 CSV 转录；国考合格线/事业单位/院校线用带 URL 的种子表 `history_seed.csv` 逐条录入，全部可回访。

---

## 5. 质量校验（`qc.py`）

- **完整性**：逐字段统计非空/缺失/缺失率
- **去重**：岗位名 + 公司 + 城市（归一化）；历史数据 category + job_or_school + year
- **数值合理性**：薪资折算月薪 K，合理区间 1K-100K；面议不判异常；招录/报名为正整数，竞争比为正数并复算
- **真实性抽查**：随机抽取 N 条，回访原始页面比对标题/公司/薪资/城市/学历
- **输出**：`data/qc_jobs_issues.csv`、`data/qc_history_issues.csv`、`docs/qc_report.md`

---

## 6. 已知限制

1. 实习岗位普遍不标注经验要求，`experience` 大量为“未标注”；这是源数据事实，不是漏采。
2. `skills` 是从职位描述抽取的弱字段，站点没有标准技能标签；为空不代表岗位无技能要求。
3. 拉勾有阿里云 WAF，V2EX 在当前网络不可达，GitHub 网络不稳定；因此源A 以实习僧为主，详见站点探查报告。
4. 源B 的研招网/多数院校分数线是图片，当前只收录可直接文本核验的国家线与 3 所院校线；更大规模的院校报录比需要 OCR 或授权数据。
5. 实习僧页面结构可能改版；若选择器失效，只需修改 `spider.py` 中 `parse_list_page` / `parse_detail_page`。

---

## 7. 交付物对照

| 任务 | 交付物 | 位置 |
|---|---|---|
| 任务1 站点探查 | 站点探查报告、最小 Demo | `docs/site_survey_report.md`、`demo_probe.py`、`data/demo_sample.csv` |
| 任务2 爬虫工程 | 采集脚本 | `spider.py` |
| 任务3 全量采集 | 原始岗位/历史数据 | `data/raw_jobs.csv`、`data/raw_history.csv` |
| 任务4 数据落盘 | CSV + 可选 SQLite | `data/*.csv`、`data/jobs.db` |
| 任务5 质量校验 | 校验记录、异常清单、报告 | `qc.py`、`data/qc_*_issues.csv`、`docs/qc_report.md` |

逐项验收对照见 [docs/acceptance_checklist.md](docs/acceptance_checklist.md)。

---

## 8. 数据来源引用

- 实习僧岗位列表/详情：`https://www.shixiseng.com/`
- 国考报名统计（华图）：`https://yn.huatu.com/zt/2020gjgwyksw/gkbmrs/`
- 2026 国考合格线（国家公务员局，北京市政府转载）：`https://www.beijing.gov.cn/fuwu/bmfw/sy/jrts/tzxx/202601/t20260116_4437053.html`
- 2025 国考合格线（光明网）：`https://m.gmw.cn/2025-01/15/content_1303948394.htm`
- 2024 国考合格线（光明网）：`https://m.gmw.cn/2024-01/14/content_1303630770.htm`
- 2024 事业单位联考（腾讯新闻转载北青报/华图）：`https://news.qq.com/rain/a/20240330A040GU00`
- 2025/2026 考研国家线公开转录：`https://github.com/Dear-jia/ai-for-unidata`
- 北京大学 2025 复试线：`https://mtoutiao.xdf.cn/kaoyan/202503/14168080.html`
- 清华大学 2025 复试线：`https://mtoutiao.xdf.cn/kaoyan/202503/14113280.html`
- 浙江大学 2025 复试线：`https://mtoutiao.xdf.cn/kaoyan/202512/15062485.html`
