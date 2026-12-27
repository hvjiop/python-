# 分工 C｜数据清洗与分析工程师

> **口径与路径校正提示（2026-12-27，A 维护）**：本文为历史阶段文档，部分路径/样本量/结论已被最终版本替代。引用前请以 docs/交付目录与路径清单.md、docs/接口契约.md（v2.0）、docs/数字对账表.md 与最终数据 data/clean/clean_data.csv（3,803 行）、data/clean/agg/ 为准；旧数字（如 1,173、1,043、42.9%、Python 29.3%）与旧路径（data/agg、src/spider/、src/storage/、logs/requests.jsonl、erify_shots、docs/team）不再代表最终状态。整改要求见 优化任务书/。


> **只读这一份就够。**
> 承担分值：数据预处理深度 **15 分** + 报告结论的数据支撑（间接影响 A 的 20 分）
> 排期统一看 [排期总表](../排期总表.md)，本文不重复
> 输出目录：`src/clean/`、`src/storage/`、`src/analysis/`、`data/clean/`、`data/agg/`、`data/db/`

---

## 一、你的角色定位

1. **你是全组当前最关键的瓶颈。** D 的大屏完全依赖你的 agg CSV，你晚一天，25 分项目就停一天。
2. **你最大的风险是清洗规则讲不清。** 答辩会「现场改一个清洗规则」，你必须做到：随便指一条规则，立刻说出它在哪个文件第几行、为什么这么定。
3. **你第一个要交的不是完美数据，是能让 D 开工的 2 个 CSV。** 先跑通，再完善。

---

## 二、你的交付物

| 阶段 | 交付物 | 路径 |
|---|---|---|
| W1 | **clean.py + clean_data.csv** | `src/clean/clean.py`、`data/clean/` |
| W1 | **chart1_edu_salary.csv** | `data/agg/` |
| W1 | **chart6_skill_wordcloud.csv** | `data/agg/` |
| W1 | **schema.sql（7 表 + 3 视图）** | `src/storage/schema.sql` |
| W1 | 地区映射 + 技能词典 + 停用词 | `src/clean/` |
| W1 | rules.md 初稿 | `docs/rules.md` |
| W2 | 建库并导入 raw | `data/db/employment.db` |
| W2 | **8 个 agg CSV 全齐** | `data/agg/` |
| W2 | features.py + 岗位大类归类 | `src/clean/` |
| W2 | EDA 报告 | `docs/EDA报告.md` |
| W3 | stats.py 统计分析 | `src/analysis/stats.py` |
| W3 | 相关性结论（带 p 值） | `docs/相关性结论.md` |
| W3 | **统计结论（带可信度）** | `docs/统计结论.md` |
| W4 | 双期对比 + chart8 | `docs/`、`data/agg/` |
| W5 | 现场改规则演示准备 | — |

---

## 三、五个必须处理的脏数据问题

### ① 地区映射（最重要，错了整张地图全错）

**问题**：`area_` 字段语义错乱。实测：查北京时返回 `area_="内蒙古自治区"`，但 `aab301=110101`（北京东城）。

**❌ 三种错误做法**：
```python
city = row["area_"]                    # 错，会得到"内蒙古自治区"
prov = row["acb202"].split("省")[0]    # 错，acb202 有 551 个地址字符串
```

**✅ 正确做法**：只用 `aab301` 行政区划码
```python
PROV = {"11":"北京","12":"天津","13":"河北","14":"山西","15":"内蒙古",
        "21":"辽宁","22":"吉林","23":"黑龙江","31":"上海","32":"江苏",
        "33":"浙江","34":"安徽","35":"福建","36":"江西","37":"山东",
        "41":"河南","42":"湖北","43":"湖南","44":"广东","45":"广西",
        "46":"海南","50":"重庆","51":"四川","52":"贵州","53":"云南",
        "54":"西藏","61":"陕西","62":"甘肃","63":"青海","64":"宁夏",
        "65":"新疆","71":"台湾","81":"香港","82":"澳门"}

province  = PROV[str(row["aab301"])[:2]]   # 实测 100% 覆盖
city_code = str(row["aab301"])[:4]
```

### ② 薪资解析（两种口径，绝不能混）

**D1**（已是数值）：
```python
salary_mid  = (row["acb241"] + row["acb242"]) / 2
salary_type = "monthly"
```

**D2**（字符串，只有三种格式）：
```python
import re
# "150/天" → 150 ； "250-300/天" → 275 ； "120-200/天" → 160
m = re.match(r"(\d+)(?:\s*-\s*(\d+))?\s*/\s*天", s)
if m:
    lo, hi = int(m.group(1)), int(m.group(2) or m.group(1))
    salary_day  = (lo + hi) / 2
    salary_type = "daily"
```

> **🔴 强制**：clean 层必须加 `salary_type` 列。
> 实习 200/天 × 22 = 4400/月，与正式岗中位 4750 看起来接近，但这个对比**误导**——实习不缴社保、无年终、工时不等于全职。混算会让报告结论全错。

### ③ 缺失值

| 情况 | 处理 | rules.md 里写的理由 |
|---|---|---|
| `acb222` 招聘人数缺失（约 13%） | 补 1，打 `headcount_imputed=1` | 保守估计，避免虚高 |
| 薪资单端缺失 | 用同岗位类别中位数补 | 保留样本量 |
| 薪资双端缺失 | 剔除 | 无法推断 |
| 地区无法映射 | 归「未知」，**不猜** | 猜地区是造假嫌疑 |
| 描述过短（<10字符） | 保留在薪资分析，排除出词云 | 同一数据不同子集，要说明 |

### ④ 异常值（剔除但留档）

```python
异常规则：
  salary_max < salary_min      上下限颠倒
  salary_min < 500             远低于最低工资
  salary_max > 200000          明显异常

处理：从 clean 剔除，写入 anomaly_list.csv（保留原值 + 异常类型 + 处理动作）
```

> **绝不静默删除。** 答辩被问「你删了哪些数据」，你要能拿出清单。

### ⑤ 技能抽取（最容易做出假结果）

**🔴 头号陷阱：`ai` 会误命中**

实测裸匹配 `'ai' in text` 命中率 30%，但它会命中：
```
detail  maintain  email  domain  available  wait  training  contain
```

**✅ 必须用词边界**：
```python
def match_skill(text, skill):
    if skill in ("ai", "go", "r", "c"):
        return re.search(rf"(?<![a-zA-Z]){re.escape(skill)}(?![a-zA-Z])", text, re.I)
    return skill in text.lower()
```

> **你必须报告修正前后数字**：「裸匹配 251 条，加边界后 ? 条」。这是你专业度的证明。
> 同理注意：`c++`（正则元字符要转义）、`r`（单字母极危险）、`go`（英文常用词）。

---

## 四、SQLite 建库（第 1 周交 schema.sql）

完整表结构见 [数据存储规范.md](../数据存储规范.md)。你的核心工作：

```
data/db/employment.db
├── raw_mohrss / raw_shixiseng / raw_kaoyan / city_total    ← 从 raw CSV 导入，只增不改
├── clean_mohrss / clean_shixiseng                          ← 可 DROP 重建
├── anomaly_list / validation_issues                         ← 质量层
└── v_edu_salary / v_province_jobs / v_two_wave_diff        ← 视图，答辩演示用
```

**两条规则**：
- `raw_*` 表**只增不改**，导入用 `INSERT OR IGNORE`
- `clean_*` 表每次清洗可 `DROP` 重建，保证幂等

**答辩兜底的三条 SQL**（现场能敲出来最好）：
```sql
-- 学历溢价
SELECT education, COUNT(*) n, ROUND(AVG(salary_day),1) avg_day
FROM clean_shixiseng GROUP BY education ORDER BY avg_day DESC;

-- 地理集中度
SELECT province, COUNT(*) n,
       ROUND(100.0*COUNT(*)/(SELECT COUNT(*) FROM clean_mohrss),1) pct
FROM clean_mohrss GROUP BY province ORDER BY n DESC LIMIT 10;

-- 两期存活
SELECT status, COUNT(*) FROM v_two_wave_diff GROUP BY status;
```

---

## 五、agg CSV 列名（写死，逐字符一致）

```
chart1_edu_salary.csv:         education, salary_avg, salary_median, sample_count
chart2_city_salary_box.csv:    city, p10, p25, p50, p75, p90, sample_count
chart3_exp_salary.csv:         job_id, exp_level, salary_mid, job_category
chart4_city_industry_heat.csv: city, industry, job_count, headcount_sum
chart5_province_map.csv:       province, job_count, headcount_sum, city_total_weighted
chart6_skill_wordcloud.csv:    skill, freq, ratio
chart7_kaoyan_line.csv:        year, subject, type_a, type_b
chart8_two_wave_compare.csv:   metric, wave1_value, wave2_value, change_rate
kpi_cards.csv:                 metric_name, value, unit, note
```

**数据规则**：
- 小写 + 下划线，不许中文列名、不许空格
- 数值列纯数字，不许 `"4500元"` / `"8-10K"` / `"暂无"`
- 缺失写空字段，不许 `NaN` / `NULL` / `-1`
- **UTF-8 with BOM**

**chart5 的加权（重要）**：
```python
# stratified 是每城采 40 条的均匀设计，但真实总量差 3700 倍
# （长春 3787 vs 大连 1）直接画会得出"大连和长春一样多"
city_total_weighted = job_count / sampled_count * city_total
```

---

## 六、清洗流程标准顺序（不能乱）

```
1. 读 raw CSV（D1 + 分层 + D2）
2. 主键去重（D1 用 acb200，D2 用 uuid）
3. 类型转换（薪资转数值、日期转 datetime）
4. 地区映射（aab301 前2位→省，前4位→市）
5. 学历映射（D2）
6. 缺失值处理（按第③节规则表）
7. 异常值检测（剔除 + 留档）
8. 特征计算（salary_mid / salary_day / job_category）
9. 技能抽取（词边界匹配 + 停用词过滤）
10. 输出 clean_data.csv + anomaly_list.csv
11. 聚合出 8 个 agg CSV
```

> **先去重再补缺失**，否则补完的重复记录去不掉。

---

## 七、技能词典与停用词（照抄起步）

**skill_dict.txt**：
```
[语言] python, java, sql, c++, javascript, typescript, go, php, r, scala
[AI] 大模型, LLM, 机器学习, 深度学习, NLP, 自然语言处理, 计算机视觉,
     AIGC, 微调, RAG, 提示工程, transformer, 强化学习, 神经网络
[框架] django, flask, fastapi, vue, react, spring, springboot, pytorch,
      tensorflow, pandas, numpy, sklearn, spark, hadoop
[工具] docker, kubernetes, git, linux, mysql, redis, mongodb, elasticsearch, nginx
[数据] 数据分析, 数据挖掘, 数据可视化, 数据仓库, 埋点, ab测试, tableau, powerbi, excel
[产品运营] 产品经理, 需求分析, 原型, axure, 竞品分析, 用户增长, 社群运营, 内容运营
```

**stopwords.txt**（不建这个，词云全是噪音）：
```
岗位职责 任职要求 熟悉 优先 具备 能力 工作 负责 相关 经验 要求 掌握
了解 熟练 使用 参与 完成 进行 能够 良好 具有 团队 沟通 学习 一定
公司 项目 以上 学历 本科 硕士 不限 专业 计算机 每周 至少 实习 招聘
我们 你的 可以 需要 支持 推动 协助 跟进 落地 优化 设计 开发 维护
任职 职责 描述 介绍 内容 方面 情况 问题 过程 结果 基础 背景 方向
```

> **Excel 要不要列入？** 列入。实测命中率约 13%，
> 这个数字本身有洞察力：**AI 时代 Excel 仍是实习市场高频技能之一**。

---

## 八、统计结论怎么写（给 A 的弹药）

**格式必须是这样**，A 才知道哪里能说硬话：

```
结论 1：学历溢价
  数据：本科 n=500 中位 175；硕士 n=105 中位 250
  溢价率：+42.9%
  显著性：Mann-Whitney U 检验 p=?
  可信度：高（两组样本量充足）
  建议措辞："硕士组日薪中位数较本科组高 42.9%"

结论 2：大模型技能渗透
  数据：大模型 118 条 + 人工智能 114 条（有重叠，去重后 ?）
  可信度：中（需去重确认）
  建议措辞："大模型相关技能出现在 ?% 的实习岗位中"
```

> **不要只给数字不给可信度。** 标了「中」的地方，A 就不会说硬话。

---

## 九、验收清单

```text
W1 □ clean_data.csv  □ chart1出  □ chart6出（ai已修正）
   □ schema.sql（7表+3视图）  □ region_map  □ skill_dict+stopwords  □ rules.md初稿
W2 □ employment.db可重建  □ 8个agg全齐  □ 列名逐字符对  □ EDA报告  □ sample_count核对
W3 □ stats.py  □ 相关性带p值  □ 统计结论带可信度评级
W4 □ 跨期三类分析  □ chart8出  □ 技能两期对比
W5 □ 能演示改规则  □ 能解释每条规则理由  □ 配合A核对数字
W6 □ 能报任意结论的n  □ 能讲 ai 误命中修正过程
```

**数据库自查**：
```text
□ 删掉 .db 后能完整重建（schema.sql + load_to_db.py）
□ raw_* 表记录数与 raw CSV 行数一致
□ clean_* 表含 salary_type 列
□ 3 个视图 SELECT 有结果
□ anomaly_list 每条能追到 record_id
```

---

## 十、卡住了怎么办

| 卡点 | 应对 |
|---|---|
| 不知从哪下手 | **W1 只做 clean_data + chart1 + chart6 三件事**，别想一次做完 |
| B 的数据没来 | 用 `_archive/probe/` 里的样本先跑通流程，B 到了换输入路径 |
| 地区映射对不上 | 第③节①给了完整 PROV 字典，直接抄 |
| 薪资解析出错 | D2 格式就三种，正则覆盖这三种即可 |
| 分词效果差 | **改用技能词典匹配，不做全分词**。更可控 |
| 相关性不显著 | **如实报告**。「不显著」本身是发现 |
| D 说列名不对 | 打开第五节清单，逐字符比对 |
| SQLite FULL OUTER JOIN 报错 | 旧版不支持（<3.39），用两次 LEFT JOIN + UNION 改写 |

---

## 十一、一句话记住

> **你是全组瓶颈。W1 只交三样：`clean_data.csv` + `chart1` + `chart6`。**
> **交了 D 才能开工，不交全组等你。**