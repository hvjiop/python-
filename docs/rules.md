# 岗位数据清洗规则（角色 C · RULE-R01 ~ RULE-R17）

> **口径与路径校正提示（2026-12-27，A 维护）**：本文为历史阶段文档，部分路径/样本量/结论已被最终版本替代。引用前请以 docs/交付目录与路径清单.md、docs/接口契约.md（v2.0）、docs/数字对账表.md 与最终数据 data/clean/clean_data.csv（3,803 行）、data/clean/agg/ 为准；旧数字（如 1,173、1,043、42.9%、Python 29.3%）与旧路径（data/agg、src/spider/、src/storage/、logs/requests.jsonl、erify_shots、docs/team）不再代表最终状态。整改要求见 优化任务书/。


> 每条规则都写明「做什么 / 为什么 / 怎么验证」，对应代码见 `src/clean/clean.py`，映射表见 `src/clean/dicts.py`。
> 规则编号在 `quality_report.json` 的 `rule_version: clean-v1` 中生效；口径冲突时以本文档为准。

## 一、规则总表

| 编号 | 规则 | 处理方式 | 关键依据 / 示例 |
| --- | --- | --- | --- |
| RULE-R01 | 输入读取 | `dtype=str, keep_default_na=False`；保留 `record_id` 作为唯一键 | 避免 pandas 把 `"100-150"` 猜成日期、把空串变 `NaN` |
| RULE-R02 | 关键字段缺失 | `job_title` / `salary_raw` / `city` 任一为空 → **删行**，写入异常清单 | 三条都是分析必备字段，缺了无法补全，只能删（本次 0 行） |
| RULE-R03 | 非关键字段缺失 | `industry` / `education` / `experience` 空值统一填「未标注」，不删行 | 保留样本量；「未标注」在分析层单独成档或排除 |
| RULE-R04 | 地区标准化 | `city` → `city_std` + `province` + `city_tier` + `city_note` | 「北京市-北京市」→（北京, 北京, 一线）；「省-石家庄市」→（石家庄, 河北, 二线）；仅到省 → `province_only` |
| RULE-R05 | 薪资解析 | 先看 `salary_unit` 提示，再按 `面议 / 区间 / 单值 / k / 万 / 月数` 解析；日薪 30–3000、月薪 800–150000 之外标 `salary_anomaly` | 「100-150/天」→ daily(100,150)；「5-8K·13薪」→ monthly(5000,8000,months=13)；「100-0/天」标 `salary_nonpositive` |
| RULE-R06 | 月等效 / 年薪 | `salary_month_equiv = salary_mid × 21.75`（仅日薪）；`annual_salary = salary_month_equiv × salary_months` | 日薪和月薪**绝不放进同一列比较**（契约 §2.4），月等效只用于地图人数与总量估算 |
| RULE-R07 | 发布时间缺失 | `publish_date` 空 → 用 `collected_at` 兜底，`date_source` 留痕 | shixiseng_2026W1 的 814 条全部缺 `publish_date`，兜底后时间覆盖 100% |
| RULE-R08 | 学历 / 经验标准化 | 映射到固定档位；`未标注` 保留，不猜 | 「本科及以上」→本科；「在校/实习」与「经验优先」分开，不合并 |
| RULE-R09 | 岗位类别 | 关键词规则命中 → 技术/产品/设计/运营/销售/职能/其他；未命中留空 | 类别只做辅助维度，不参与核心指标 |
| RULE-R10 | 技能标签抽取 | `skills` 按 `\|` 拆分，对词典做**最长匹配** | 「PS」不再映射 Photoshop（见第四节误命中治理） |
| RULE-R11 | 技能描述兜底 | `description` 文本匹配；中文别名 ≥2 字，英文别名加词边界 | 「Python」「SQL」走边界匹配；「数据库」这类过泛词已从词典删除 |
| RULE-R12 | 异常值 | IQR(1.5) 只**统计规模**，不删除、不截断；原始 min/max 保留 | 本次 IQR 异常 147 行（4.07%），删除会让高薪样本消失 |
| RULE-R13 | AI 相关判定 | 岗位名 / 描述 / 技能任一命中 AI 词表 → `is_ai_related=1` | 宽口径 22.43%，敏感性见第三节 |
| RULE-R14 | 招聘人数 | `headcount` 取首个数字 | 「招5人」→5；空值保留空（分析层按 1 计） |
| RULE-R15 | 岗位去重 | `job_title+company+city_std` 规范化去重，保留首条；重复次数存 `repost_count` | 去重 178 行；`repost_count` 最高 14，是「同一岗位重复发布≈招聘量」的信号 |
| RULE-R16 | 历史数据去重 | `category + job_or_school + year` 去重 | 考研/考公/考编各年一行（校线不参与国家线图） |
| RULE-R17 | 输出规范 | UTF-8 BOM；列顺序固定；缺失写空字段，不写 `NaN/NULL/-1` | 与契约 §2.3 一致，下游 pandas/JS 都能直接读 |

## 二、逐条补充说明（为什么这么定）

### RULE-R02 为什么删行而不是填「未标注」
`salary_raw`、`city`、`job_title` 是后续 8 张图全部依赖的字段：缺薪资进不了薪资图，缺城市进不了城市图和地图，缺标题无法去重也无法判 AI。填「未标注」会让它们在图里变成无法解释的空档，因此直接删除并写入 `anomaly_list.csv` 留痕。本次数据三个字段都无缺失（0 行）。

### RULE-R05 薪资解析的优先级
1. `salary_unit`（元/天、元/月）是爬虫原始提示，优先级最高；
2. 其次看 `salary_raw` 里的单位后缀（`/天`、`/月`、`元/天`）；
3. 再次看量级：区间落在 30–3000 之间且带「/天」→ 日薪；带 k/万 → 月薪；
4. `面议` → `salary_type=negotiable`，**不填 0**；
5. 解析不出的保留原值、标 `salary_parse_status=invalid`（本次仅 1 条），不参与均值。

范围阈值（日薪 30–3000、月薪 800–150000）来自数据分布和常识：日薪低于 30 元/天已低于最低工资，高于 3000 元/天属于极少数专家岗；月薪 800 以下无意义，15 万以上多为高管，标异常但保留。

### RULE-R10/R11 技能抽取：标签优先、文本兜底、口径可拆
- 一期（shixiseng_2026W1）**没有 `skills` 标签**（814 条全空），只能靠描述文本挖；
- 另一期（shixiseng_2026-12）有标签也有描述。
- 因此额外输出一列 `skills_desc`（只由描述文本命中的技能），两期对比图（chart8）的「人工智能技能占比 / Python 占比 / 平均技能数」**统一用 `skills_desc`**，保证两期同口径；词云图（chart6）则用 `skills_norm`（标签+文本）以取全量信号。

### RULE-R12 为什么只统计不删除
岗位薪资天然长尾（高管、专家岗、销售提成），IQR 截断会系统性砍掉右尾，导致「高学历高薪」的结论被削弱。契约也要求原始 min/max 可复核，所以异常行保留，只在 `quality_report.json` 报告规模（147 行 / 4.07%）。

### RULE-R15 去重键为什么不含薪资
同一公司同一岗位在不同渠道反复发布（`repost_count` 最高 14 次）是招聘强度的信号，但会让「岗位数」虚高。以「标题+公司+城市」为业务主键去重，保留首条（输入顺序），并把重复次数存成 `repost_count` 供分析层选择是否加权。

### RULE-R17 空值为什么必须留空
契约 §2.3 明确禁止 `NaN/NULL/-1`：前端 echarts 遇到 `NaN` 会整图空白，后端 pandas 读到 `-1` 会污染均值。统一写空字符串，由消费方决定填充策略。

## 三、AI 相关岗位口径敏感性（RULE-R13）

RULE-R13 是**宽口径**：标题、描述、技能标签任一命中即计入。为避免「AI 占比」被质疑虚高，做了三档敏感性测算：

| 口径 | 判定范围 | 占比 |
| --- | --- | --- |
| 标题口径 | 仅 `job_title` 命中 AI 词表 | **8.10%** |
| 技能口径 | 仅技能标签 / 技能文本命中 | **22.06%** |
| 宽口径（采用） | 标题 + 描述 + 技能 | **22.43%** |

结论：宽口径与技能口径几乎一致，说明「AI 相关」主要由技能要求驱动，而不是描述里的泛泛提及；标题口径只有 8.10%，可作为「AI 岗位」的保守下限。对外汇报必须注明采用哪一档。

## 四、误命中治理（词典调整记录）

| 词条 | 问题 | 处理 |
| --- | --- | --- |
| 「SQL数据库」 | 别名「数据库」过泛，任何提到数据库的描述都会命中，且与 SQL/MySQL 重复计数 | 删除该标准词，保留 SQL / MySQL / PostgreSQL |
| 「文案」别名「脚本」 | 技术岗「脚本」= shell 脚本，全部误判为文案岗 | 删除「脚本」别名 |
| 「Photoshop」别名「ps」 | 「PS」在中文语境常指附言/备注 | 删除「ps」别名 |
| 「计算机视觉」别名「cv」 | 「CV」= 简历（curriculum vitae），HR 岗大量出现 | 改为 `computer vision` |
| 「机器学习」别名「ml」 | 「ml」作为毫升单位会误命中 | 改为 `machine learning` |

调整后标准技能数 97 → **96**，AI 相关占比 23.82% → **22.43%**（去掉的是误命中，不是真实信号）。

## 五、两期对比口径（chart8 专用）

- 两期只取 `source` 为 `shixiseng_2026W1`（去重后 785 条）与 `shixiseng_2026-12`（去重后 1175 条）的记录；
- **不能按 `batch` 分组**：`mohrss_2026W1` 与 `shixiseng_2026W1` 共用同一个 `batch` 值，混入全职岗会让「日薪均值」等指标失真（初版就踩过这个坑）；
- 技能类指标统一用 `skills_desc`（理由见 RULE-R10/R11）；
- 占比类指标的 `change_rate` 是**百分点差**（pp），量值类指标是**变化率**（%），图注需说明。

## 六、复现方式

```bash
# 1) 清洗（在仓库根目录）
python src/clean/clean.py --data data/processed --history data/raw_history.csv --out data/clean

# 2) 分析（输出 8 张图 + KPI + agg_stats.json）
python src/analysis/stats.py --data data/clean --out data/clean/agg
```

验收自检：8 个 `chart*.csv` + `kpi_cards.csv` 共 9 个文件、列名与契约 §2.2 一致、`clean_data.csv` 3803 行、`anomaly_list.csv` 非空。