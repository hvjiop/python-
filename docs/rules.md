# 岗位数据清洗规则（角色 C · RULE-R01 ~ RULE-R19）

> 每条规则都写明「做什么 / 为什么 / 怎么验证」，对应代码见 `src/clean/clean.py`，映射表见 `src/clean/dicts.py`。
> 规则编号在 `quality_report.json` 中生效：`rule_version: clean-v2`、`schema_version: clean-report-v2`；口径冲突时以本文档为准。
> 逐条「规则—函数/行号—测试—命中数据量—下游重跑」索引见同目录 `docs/规则索引.md`。

## 一、规则总表

| 编号 | 规则 | 处理方式 | 关键依据 / 示例 |
| --- | --- | --- | --- |
| RULE-R01 | 输入读取 | `dtype=str, keep_default_na=False`；保留 `record_id` 作为唯一键；所有字符串去首尾空白 | 避免 pandas 把 `"100-150"` 猜成日期、把空串变 `NaN`；岗位 3981 行、历史 54 行 |
| RULE-R02 | 关键字段缺失 | `job_title` / `salary_raw` / `city` 任一为空 → **删行**，写入异常清单 | 三条都是分析必备字段，缺了无法补全，只能删（本次 0 行） |
| RULE-R03 | 非关键字段缺失 | `industry` / `education` / `experience` 空值统一填「未标注」，不删行 | 保留样本量；本次 `industry` 填充 2781 行；「未标注」在分析层单独成档或排除 |
| RULE-R04 | 地区标准化 | `city` → `city_std` + `province` + `city_tier` + `city_note` | 「北京市-北京市」→（北京, 北京, 一线）；「省-石家庄市」→（石家庄, 河北, 二线）；仅到省 → `province_only`；原始 150 个取值→106 个标准城市/31 个省级单位，识别率 100% |
| RULE-R05 | 薪资解析 | 先看 `salary_unit` 提示，再按 `面议 / 区间 / 单值 / k / 万 / 月数` 解析；日薪 30–3000、月薪 800–150000 之外标 `salary_anomaly` | 「100-150/天」→ daily(100,150)；「5-8K·13薪」→ monthly(5000,8000,months=13)；「100-0/天」标 `salary_nonpositive`；可解析率 94.95%，面议 191，invalid 1 |
| RULE-R06 | 月等效 / 年薪 | `salary_month_equiv = salary_mid × 21.75`（仅日薪）；`annual_salary = salary_month_equiv × salary_months` | 日薪和月薪**绝不放进同一列比较**（契约 §2.4），月等效只用于地图人数与总量估算；覆盖 3611 行 |
| RULE-R07 | 时间标准化 / 发布时间缺失 | `collected_at` 统一 ISO 8601（`YYYY-MM-DDTHH:MM:SS`）；`publish_date` 缺失或不可解析 → 用 `collected_at` 兜底，`date_source` / `date_basis` 留痕 | 原始 `publish_date` 缺失 814 行（其中去重后保留 785 行，占 clean 3,803 行的 20.64%），兜底后 `publish_dt` 覆盖 100%，解析失败 0；`collected_at` 3803 行全部统一，失败 0 |
| RULE-R08 | 学历 / 经验标准化 | 映射到固定档位；`未标注` 保留，不猜 | 「本科及以上」→本科；「在校/实习」与「经验优先」分开，不合并；全职侧无学历/经验字段 |
| RULE-R09 | 岗位类别 | **沿用 B 提供的 `job_category`，C 不重新分类、不派生**；原样保留到 `clean_jobs.csv`，缺失留空 | 类别只做辅助维度，不参与核心指标；本次非空 1833 行、空 1970 行（51.8%） |
| RULE-R10 | 技能标签抽取 | `skills` 按 `\|` 拆分，对词典做**最长匹配**并统一到 96 个标准技能 | 「PS」不再映射 Photoshop（见第四节误命中治理） |
| RULE-R11 | 技能描述兜底 | `description_clean` 文本匹配；中文别名 ≥2 字，英文别名加词边界（`(?<![A-Za-z0-9])…(?![A-Za-z0-9])`）；`skills_norm` = 标签 ∪ 描述，`skills_desc` = 仅描述 | 「Python」「SQL」走边界匹配；「数据库」这类过泛词已从词典删除；零技能岗位 1833 行（48.2%） |
| RULE-R12 | 异常值 | 合理区间外的薪资只标 `salary_anomaly`；IQR(1.5) 只**统计规模**，不删除、不截断；原始 min/max 保留 | 本次薪资异常 2 行（`salary_outlier_low`），IQR 异常 147 行（4.07%），删除会让高薪样本消失 |
| RULE-R13 | AI 相关判定 | 岗位名 / 描述 / 技能任一命中 AI 词表 → `is_ai_related=1` | 宽口径 22.43%，敏感性见第三节 |
| RULE-R14 | 招聘人数 | `headcount` 取首个数字 | 「招5人」→5；空值或无法解析保留空（分析层按 1 计）；可解析 1191 行，缺失 68.68% |
| RULE-R15 | 岗位去重 | `job_title+company+city_std` 规范化去重，保留首条；重复次数存 `repost_count` | 去重 178 行；`repost_count` 最高 14，是「同一岗位重复发布≈招聘量」的信号 |
| RULE-R16 | 历史数据去重 | `category + job_or_school + year` 去重 | 考研/考公/考编各年一行（校线不参与国家线图）；本次 54→54，0 行删除 |
| RULE-R17 | 输出规范 | UTF-8 BOM；列顺序固定；缺失写空字段，不写 `NaN/NULL/-1` | 与契约 §2.3 一致，下游 pandas/JS 都能直接读；输出 `clean_data.csv`（3803×59）、`history_clean.csv`（54 行）、`anomaly_list.csv`、`quality_report.json` |
| RULE-R18 | 描述文本 PII 脱敏 | 手机号 / 座机 / 邮箱替换为 `[手机号已脱敏]` / `[电话已脱敏]` / `[邮箱已脱敏]`，**不删行**；`description` 与 `description_clean` 同步 | 本次命中 1 行（座机 1 处），脱敏后残留 0 行 |
| RULE-R19 | 描述编码与噪声清洗 | 修复字面十六进制转义（`x5c;n` 等）→ 标准 HTML 实体解码 / 无 `&` 实体名还原 → 去 HTML 标签、压空白、去尾部噪声 | 本次修复 57 行；修复前 `hex_escape` 452 处、`literal_entity` 24 处；修复后残留 0 处 |

## 二、逐条补充说明（为什么这么定）

### RULE-R02 为什么删行而不是填「未标注」
`salary_raw`、`city`、`job_title` 是后续 9 张图与全部结论依赖的字段：缺薪资进不了薪资图，缺城市进不了城市图和地图，缺标题无法去重也无法判 AI。填「未标注」会让它们在图里变成无法解释的空档，因此直接删除并写入 `anomaly_list.csv` 留痕。本次数据三个字段都无缺失（0 行）。

### RULE-R05 薪资解析的优先级
1. `salary_unit`（元/天、元/月）是爬虫原始提示，优先级最高；
2. 其次看 `salary_raw` 里的单位后缀（`/天`、`/月`、`元/天`）；
3. 再次看量级：区间落在 30–3000 之间且带「/天」→ 日薪；带 k/万 → 月薪；
4. `面议` → `salary_type=negotiable`，**不填 0**；
5. 解析不出的保留原值、标 `salary_parse_status=invalid`（本次仅 1 条），不参与均值；
6. `min > max` 先交换并标 `swapped`，保留该行。

范围阈值（日薪 30–3000、月薪 800–150000）来自数据分布和常识：日薪低于 30 元/天已低于最低工资，高于 3000 元/天属于极少数专家岗；月薪 800 以下无意义，15 万以上多为高管，标异常但保留。

### RULE-R07 时间口径
- 输入 `collected_at` 混用空格分隔与 `T` 分隔（原数据 1200 行用空格、2781 行用 `T`），统一解析为 `YYYY-MM-DDTHH:MM:SS`；
- `publish_date` 原始缺失 814 行，全部集中在 `shixiseng_2026W1`；去重后保留 785 行，用 `collected_at` 兜底。因此报告同时保留两个口径：`publish_date_missing_in_raw` 为去重后 clean 行中的缺失数（785），`publish_date_missing_rate_pct` 以去重后 clean 3,803 行为分母（20.64%）；
- `date_source` / `date_basis` 取 `publish_date` 或 `collected_at`，`publish_dt`、`year`、`month` 由最终时间派生。

### RULE-R09 岗位类别为什么不做派生
B 已按 mohrss 职业分类提供 `job_category`（专业技术人员、生产制造及有关人员等），C 侧没有可靠的分类词表，且该字段只作辅助维度，重新分类会引入不可追溯的口径变化。因此 C 只原样透传：非空 1833 行、缺失 1970 行，缺失保持空串，不填「未标注」以免与真实类别混淆。

### RULE-R10/R11 技能抽取：标签优先、文本兜底、口径可拆
- 一期（shixiseng_2026W1）**没有 `skills` 标签**（814 条全空），只能靠描述文本挖；
- 另一期（shixiseng_2026-12）有标签也有描述；
- 因此额外输出一列 `skills_desc`（只由描述文本命中的技能），两期对比图（chart8）的「人工智能技能占比 / Python 占比 / 平均技能数」**统一用 `skills_desc`**，保证两期同口径；词云图（chart6）则用 `skills_norm`（标签+文本）以取全量信号；
- 最终标准技能 96 个，零技能岗位 1833 行（48.2%）。

### RULE-R12 为什么只统计不删除
岗位薪资天然长尾（高管、专家岗、销售提成），IQR 截断会系统性砍掉右尾，导致「高学历高薪」的结论被削弱。契约也要求原始 min/max 可复核，所以异常行保留，只在 `quality_report.json` 报告规模（147 行 / 4.07%）；合理区间外的薪资 2 行同样保留并标记。

### RULE-R15 去重键为什么不含薪资
同一公司同一岗位在不同渠道反复发布（`repost_count` 最高 14 次）是招聘强度的信号，但会让「岗位数」虚高。以「标题+公司+城市」为业务主键去重，保留首条（输入顺序），并把重复次数存成 `repost_count` 供分析层选择是否加权。实际删除 178 行。

### RULE-R17 空值为什么必须留空
契约 §2.3 明确禁止 `NaN/NULL/-1`：前端 echarts 遇到 `NaN` 会整图空白，后端 pandas 读到 `-1` 会污染均值。统一写空字符串，由消费方决定填充策略。

### RULE-R18/R19 描述清洗顺序
先修编码（字面转义/实体），再去 HTML 标签、压空白、去尾部噪声，最后 PII 脱敏；处理结果同时写入 `description` 与 `description_clean`。本次编码修复 57 行、残留 0 处；PII 命中 1 行、脱敏后残留 0 行。`description_clean` 是技能兜底、AI 判定与描述质量报告的唯一输入。

## 三、AI 相关岗位口径敏感性（RULE-R13）

RULE-R13 是**宽口径**：标题、描述、技能标签任一命中即计入。为避免「AI 占比」被质疑虚高，做了三档敏感性测算：

| 口径 | 判定范围 | 占比 |
| --- | --- | --- |
| 标题口径 | 仅 `job_title` 命中 AI 词表 | **8.10%** |
| 技能口径 | 仅技能标签 / 技能文本命中 | **22.06%** |
| 宽口径（采用） | 标题 + 描述 + 技能 | **22.43%** |

结论：宽口径与技能口径几乎一致，说明「AI 相关」主要由技能要求驱动，而不是描述里的泛泛提及；标题口径只有 8.10%，可作为「AI 岗位」的保守下限。对外汇报必须注明采用哪一档。人工抽查 100 条（见 `data/clean/ai_validation_report.json`）显示宽口径精确率仅 0.40、召回率 1.00、F1 0.57，说明该口径更适合作为「AI 相关信号的上界」，不能当作精确的 AI 岗位标签。

## 四、误命中治理（词典调整记录）

| 词条 | 问题 | 处理 |
| --- | --- | --- |
| 「SQL数据库」 | 别名「数据库」过泛，任何提到数据库的描述都会命中，且与 SQL/MySQL 重复计数 | 删除该标准词，保留 SQL / MySQL / PostgreSQL |
| 「文案」别名「脚本」 | 技术岗「脚本」= shell 脚本，全部误判为文案岗 | 删除「脚本」别名 |
| 「Photoshop」别名「ps」 | 「PS」在中文语境常指附言/备注 | 删除「ps」别名 |
| 「计算机视觉」别名「cv」 | 「CV」= 简历（curriculum vitae），HR 岗大量出现 | 改为 `computer vision` |
| 「机器学习」别名「ml」 | 「ml」作为毫升单位会误命中 | 改为 `machine learning` |

调整后标准技能数 97 → **96**，AI 相关占比 23.82% → **22.43%**（去掉的是误命中，不是真实信号）。词边界前后对比见 `data/clean/skill_boundary_compare.csv`（Python / Java 等别名命中数变化，处理后测试覆盖边界场景）。

## 五、两期对比口径（chart8 专用）

- 两期只取 `source` 为 `shixiseng_2026W1`（去重后 785 条）与 `shixiseng_2026-12`（去重后 1175 条）的记录；
- **不能按 `batch` 分组**：`mohrss_2026W1` 与 `shixiseng_2026W1` 共用同一个 `batch` 值，混入全职岗会让「日薪均值」等指标失真（初版就踩过这个坑）；
- 技能类指标统一用 `skills_desc`（理由见 RULE-R10/R11）；
- 占比类指标的 `change_rate` 是**百分点差**（pp），量值类指标是**变化率**（%），图注需说明；`change_abs` / `change_unit` 记录绝对变化与单位。

## 六、复现方式

```bash
# 1) 清洗（在仓库根目录）
python src/clean/clean.py --data data/processed --history data/raw_history.csv --out data/clean

# 2) 分析（输出 9 张图 + KPI + agg_stats.json）
python src/analysis/stats.py --data data/clean --out data/clean/agg

# 3) 聚合对账与存储层
python src/analysis/reconcile.py
python src/storage/load_to_db.py

# 4) 一键验证
python -m unittest discover -s tests -v
.\run_c_pipeline.ps1
```

当前产物：`chart1..chart9` 共 9 个图 CSV + `kpi_cards.csv` + `agg_stats.json`（`data/clean/agg/`）；清洗产物 4 个文件（`clean_data.csv`、`history_clean.csv`、`anomaly_list.csv`、`quality_report.json`）；报告 3 个（`ai_validation_report.json`、`ai_validation_sample.csv`、`skill_boundary_compare.csv`）；数据库 `data/employment.db`（7 表 3 视图）。

验收自检：`clean_data.csv` 3803 行（≥1000）、`anomaly_list.csv` 180 条、9 图 + KPI 与契约 §2.2 一致、`reconcile_report.json` 全部 50 项通过、存储层 19 项检查通过、单元测试 34 项通过（pytest 可收集 unittest 用例）。
