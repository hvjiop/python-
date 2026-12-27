# 字段字典（Data Dictionary）

## 1. 源A 岗位数据 `raw_jobs.csv` / `clean_jobs.csv`

> 前 9 个字段为项目经理定义的业务字段，CSV 中严格按此顺序排列；其后为采集/解析辅助字段。

| 字段 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|
| `job_title` | string | 是 | 岗位名称，详情页 `.new_job_name` | `全球优才寒假实践生—人工智能组` |
| `company` | string | 是 | 公司/机构名称，详情页 `.com-name` | `珠海·横琴2027年全球知名高校优秀青年` |
| `salary_raw` | string | 是 | 薪资原始文本，不改写；“薪资面议”保留 | `150-180/天`、`薪资面议` |
| `education` | string | 是 | 学历要求 | `本科`、`硕士`、`不限` |
| `experience` | string | 是 | 经验要求；原文未写则为“未标注” | `未标注`、`经验优先`、`不限` |
| `city` | string | 是 | 工作城市 | `上海` |
| `skills` | string | 否 | 技能标签，多个用 `\|` 分隔；由描述关键词抽取 | `Python\|SQL\|数据分析` |
| `industry` | string | 是 | 行业，来自列表页 SSR 的 `industry` | `互联网/游戏/软件` |
| `publish_date` | string | 是 | 岗位刷新时间，`YYYY-MM-DD HH:MM:SS` | `2026-12-04 15:52:22` |
| `job_id` | string | 是 | 实习僧岗位唯一 ID，来自详情页 URL | `inn_kfieyyrrvtpd` |
| `salary_min` | number | 否 | 薪资下限，数值型；面议为空 | `150` |
| `salary_max` | number | 否 | 薪资上限，数值型；面议为空 | `180` |
| `salary_unit` | string | 否 | 薪资单位 | `元/天`、`K/月` |
| `source` | string | 是 | 数据源标识 | `shixiseng` |
| `source_url` | string | 是 | 原始页面 URL，可回访核验 | `https://www.shixiseng.com/intern/inn_...` |
| `collected_at` | string | 是 | 采集时间（Asia/Shanghai） | `2026-12-04 19:20:00` |
| `days_per_week` | string | 否 | 每周实习天数 | `5天／周` |
| `duration` | string | 否 | 实习时长 | `实习3个月` |
| `description` | string | 否 | 职位描述原文（HTML 实体解码、去 PUA 图标、保留换行） | `职位描述：...` |

### 清洗附加字段（仅 `clean_jobs.csv`）

| 字段 | 说明 |
|---|---|
| `_flags` | 该记录的质检标记列表，如 `['missing:skills']`、`['duplicate']` |
| `_salary_status` | `parsed` / `negotiable` / `unparseable` |
| `_salary_monthly_k_min` | 按每月 21.75 个工作日折算的月薪下限（K） |
| `_salary_monthly_k_max` | 折算月薪上限（K） |

## 2. 源B 历史数据 `raw_history.csv` / `clean_history.csv`

> 前 7 个字段为任务要求的业务字段，CSV 中严格按此顺序排列；其后为来源与口径辅助字段。

| 字段 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|
| `category` | string | 是 | 类别：`考公` / `考编` / `考研` | `考公` |
| `job_or_school` | string | 是 | 岗位名、汇总口径、院校专业或分数线类别 | `2026年国家公务员考试（全国汇总）` |
| `recruit_num` | int | 否 | 招录/招聘人数；未披露为空 | `38119` |
| `apply_num` | int | 否 | 报名/报考人数；未披露为空 | `3718000` |
| `competition_ratio` | float | 否 | 竞争比，按 `apply_num / recruit_num` 复算 | `97.54` |
| `score_line` | string | 否 | 分数线；国考为“总分/行测”，考研为总分 | `105/60`、`323` |
| `year` | int | 是 | 数据年份 | `2026` |
| `region` | string | 否 | 地区/范围 | `全国`、`全国A区`、`青海` |
| `source` | string | 是 | 来源名称 | `华图教育-国考报名人数统计` |
| `source_url` | string | 是 | 来源 URL，可回访核验 | `https://...` |
| `collected_at` | string | 是 | 采集时间 | `2026-12-04 19:01:03` |
| `note` | string | 否 | 口径说明、缺失说明、单科线等 | `报名人数/招录人数；竞争比按报名÷招录计算。` |

### 清洗附加字段（仅 `clean_history.csv`）

| 字段 | 说明 |
|---|---|
| `_flags` | 质检标记，如 `missing:apply_num`、`ratio_mismatch`、`duplicate` |

## 3. 口径约定

1. **原始优先**：`raw_jobs.csv`、`raw_history.csv` 不做数值改写；只做 HTML 实体解码、PUA 图标字符剔除、空白归一。
2. **薪资**：`salary_raw` 保留原文；`salary_min/max/unit` 是解析辅助字段。质检时统一折算为月薪 K：
   - `元/天`：× 21.75 ÷ 1000
   - `元/月`：÷ 1000
   - `K/月`：不变
3. **经验**：实习岗位多数不写经验要求，统一记为“未标注”，不推断。
4. **技能**：站点没有标准技能标签，`skills` 是从职位描述按关键词词典抽取的弱字段；为空表示描述未命中，不代表无技能要求。
5. **竞争比**：源B 有报名与招录时，一律按“报名 ÷ 招录”复算；原表“最终比例”若采用过审口径，会与复算值不同，`note` 中说明。
6. **空值**：公开来源未披露的字段保持空字符串，不用 0 或推算值填充。
