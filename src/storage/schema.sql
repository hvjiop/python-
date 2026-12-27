-- ============================================================================
-- 就业数据存储层 schema（C-05 最终方案）
-- 数据库：data/db/employment.db
-- 7 张表 + 3 个视图；字段与 canonical CSV / 文档一致。
-- 重建命令：
--   python src/storage/load_to_db.py --db data/db/employment.db
-- 规则：raw_* 只增不改（INSERT OR IGNORE）；clean_*/anomaly/validation 每次重建。
-- ============================================================================

-- ---------------------------------------------------------------------------
-- 1) 原始层：B 交付的统一 raw 快照（未清洗、未去重）
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS raw_jobs (
    record_id             TEXT PRIMARY KEY,
    source                TEXT,
    source_name           TEXT,
    source_group          TEXT,
    job_title             TEXT,
    company               TEXT,
    city                  TEXT,
    salary_raw            TEXT,
    salary_min            REAL,
    salary_max            REAL,
    salary_unit           TEXT,
    education             TEXT,
    experience            TEXT,
    industry              TEXT,
    skills                TEXT,
    publish_date          TEXT,
    collected_at          TEXT,
    date_basis            TEXT,
    description           TEXT,
    headcount             REAL,
    job_category          TEXT,
    source_url            TEXT,
    days_per_week         TEXT,
    duration              TEXT,
    education_code        TEXT,
    experience_code       TEXT,
    industry_code         TEXT,
    area_code             TEXT,
    batch                 TEXT,
    is_business_duplicate TEXT
);
CREATE INDEX IF NOT EXISTS idx_raw_jobs_source ON raw_jobs(source);
CREATE INDEX IF NOT EXISTS idx_raw_jobs_batch  ON raw_jobs(batch);
CREATE INDEX IF NOT EXISTS idx_raw_jobs_city   ON raw_jobs(city);

-- 2) 原始层：历史趋势数据（考研/考公/考编）
CREATE TABLE IF NOT EXISTS raw_history (
    category         TEXT NOT NULL,
    job_or_school    TEXT NOT NULL,
    recruit_num      TEXT,
    apply_num        TEXT,
    competition_ratio TEXT,
    score_line       TEXT,
    year             TEXT NOT NULL,
    region           TEXT NOT NULL,
    source           TEXT,
    source_url       TEXT,
    collected_at     TEXT,
    note             TEXT,
    PRIMARY KEY (category, job_or_school, year, region)
);
CREATE INDEX IF NOT EXISTS idx_raw_history_year ON raw_history(year);

-- ---------------------------------------------------------------------------
-- 3) 清洗层：canonical clean_data（3,803 行，含 salary_type）
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS clean_jobs (
    record_id             TEXT PRIMARY KEY,
    job_title             TEXT,
    company               TEXT,
    city                  TEXT,
    city_std              TEXT,
    province              TEXT,
    city_tier             TEXT,
    city_note             TEXT,
    salary_raw            TEXT,
    salary_min            REAL,
    salary_max            REAL,
    salary_type           TEXT NOT NULL,
    salary_months         INTEGER,
    salary_mid            REAL,
    salary_month_equiv    REAL,
    annual_salary         REAL,
    salary_parse_status   TEXT,
    salary_anomaly        TEXT,
    education             TEXT,
    education_std         TEXT,
    education_rank        INTEGER,
    experience            TEXT,
    experience_std        TEXT,
    exp_years             REAL,
    industry              TEXT,
    skills_raw            TEXT,
    skills_norm           TEXT,
    skills_desc           TEXT,
    skill_categories      TEXT,
    skill_count           INTEGER,
    skill_count_desc      INTEGER,
    is_ai_related         INTEGER,
    description_clean     TEXT,
    publish_date          TEXT,
    publish_dt            TEXT,
    year                  INTEGER,
    month                 INTEGER,
    source                TEXT,
    source_group          TEXT,
    job_category          TEXT,
    headcount             REAL,
    headcount_num         REAL,
    days_per_week         TEXT,
    duration              TEXT,
    area_code             REAL,
    date_basis            TEXT,
    repost_count          INTEGER,
    source_name           TEXT,
    salary_unit           TEXT,
    skills                TEXT,
    collected_at          TEXT,
    description           TEXT,
    source_url            TEXT,
    education_code        REAL,
    experience_code       REAL,
    industry_code         REAL,
    batch                 TEXT,
    is_business_duplicate INTEGER,
    date_source           TEXT
);
CREATE INDEX IF NOT EXISTS idx_clean_jobs_source     ON clean_jobs(source);
CREATE INDEX IF NOT EXISTS idx_clean_jobs_batch      ON clean_jobs(batch);
CREATE INDEX IF NOT EXISTS idx_clean_jobs_province   ON clean_jobs(province);
CREATE INDEX IF NOT EXISTS idx_clean_jobs_city_tier  ON clean_jobs(city_tier);
CREATE INDEX IF NOT EXISTS idx_clean_jobs_salary     ON clean_jobs(salary_type, salary_mid);
CREATE INDEX IF NOT EXISTS idx_clean_jobs_ai         ON clean_jobs(is_ai_related);

-- 4) 清洗层：历史趋势数据（54 行）
CREATE TABLE IF NOT EXISTS clean_history (
    category         TEXT NOT NULL,
    job_or_school    TEXT NOT NULL,
    recruit_num      TEXT,
    apply_num        TEXT,
    competition_ratio TEXT,
    score_line       TEXT,
    year             TEXT NOT NULL,
    region           TEXT NOT NULL,
    source           TEXT,
    source_url       TEXT,
    collected_at     TEXT,
    note             TEXT,
    PRIMARY KEY (category, job_or_school, year, region)
);
CREATE INDEX IF NOT EXISTS idx_clean_history_year ON clean_history(year);

-- ---------------------------------------------------------------------------
-- 5) 异常清单（保留原始值，只做标记；与 anomaly_list.csv 同构）
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS anomaly_list (
    record_id TEXT,
    type      TEXT,
    field     TEXT,
    original  TEXT,
    action    TEXT
);
CREATE INDEX IF NOT EXISTS idx_anomaly_record ON anomaly_list(record_id);
CREATE INDEX IF NOT EXISTS idx_anomaly_type   ON anomaly_list(type);

-- ---------------------------------------------------------------------------
-- 6) 质量问题/校验记录（异常清单 + AI 人工复核预测差异）
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS validation_issues (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    batch       TEXT,
    table_name  TEXT,
    rule_name   TEXT,
    severity    TEXT,
    record_id   TEXT,
    detail      TEXT,
    checked_at  TEXT
);
CREATE INDEX IF NOT EXISTS idx_validation_record ON validation_issues(record_id);
CREATE INDEX IF NOT EXISTS idx_validation_rule   ON validation_issues(rule_name);

-- ---------------------------------------------------------------------------
-- 7) AI 人工复核样本（100 条，含人工标签）
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ai_validation_sample (
    record_id     TEXT PRIMARY KEY,
    source        TEXT,
    job_title     TEXT,
    predicted     INTEGER,
    matched_terms TEXT,
    evidence_text TEXT,
    manual_label  INTEGER,
    manual_reason TEXT,
    reviewer      TEXT
);
CREATE INDEX IF NOT EXISTS idx_ai_sample_source ON ai_validation_sample(source);

-- ============================================================================
-- 3 个答辩视图：可直接运行，并与 agg CSV 对账
-- ============================================================================

-- 视图 1：学历 × 日薪（对齐 chart1_edu_salary.csv）
DROP VIEW IF EXISTS v_edu_salary;
CREATE VIEW v_edu_salary AS
WITH base AS (
    SELECT education_std, CAST(salary_mid AS REAL) AS v
    FROM clean_jobs
    WHERE salary_type = 'daily'
      AND salary_mid IS NOT NULL
      AND education_std IN ('大专', '本科', '硕士', '博士', '不限')
),
ranked AS (
    SELECT education_std, v,
           ROW_NUMBER() OVER (PARTITION BY education_std ORDER BY v) AS rn,
           COUNT(*)    OVER (PARTITION BY education_std)          AS n
    FROM base
)
SELECT education_std AS education,
       COUNT(*)     AS sample_count,
       ROUND(AVG(v), 2) AS salary_avg,
       ROUND(AVG(CASE WHEN rn IN ((n + 1) / 2, (n + 2) / 2) THEN v END), 2) AS salary_median
FROM ranked
GROUP BY education_std
HAVING COUNT(*) >= 10
ORDER BY CASE education_std
             WHEN '大专' THEN 1 WHEN '本科' THEN 2 WHEN '硕士' THEN 3
             WHEN '博士' THEN 4 ELSE 5 END;

-- 视图 2：省份 × 岗位数/招聘人数（对齐 chart5_province_map.csv，31 行补 0）
DROP VIEW IF EXISTS v_province_jobs;
CREATE VIEW v_province_jobs AS
WITH prov(province, ord) AS (
    VALUES ('北京', 1), ('天津', 2), ('河北', 3), ('山西', 4), ('内蒙古', 5),
           ('辽宁', 6), ('吉林', 7), ('黑龙江', 8), ('上海', 9), ('江苏', 10),
           ('浙江', 11), ('安徽', 12), ('福建', 13), ('江西', 14), ('山东', 15),
           ('河南', 16), ('湖北', 17), ('湖南', 18), ('广东', 19), ('广西', 20),
           ('海南', 21), ('重庆', 22), ('四川', 23), ('贵州', 24), ('云南', 25),
           ('西藏', 26), ('陕西', 27), ('甘肃', 28), ('青海', 29), ('宁夏', 30),
           ('新疆', 31)
),
agg AS (
    SELECT c.province,
           COUNT(*) AS job_count,
           SUM(CASE WHEN c.headcount_num IS NULL OR CAST(c.headcount_num AS REAL) < 1
                    THEN 1 ELSE CAST(c.headcount_num AS REAL) END) AS headcount_sum
    FROM clean_jobs c
    WHERE c.province IN (SELECT province FROM prov)
    GROUP BY c.province
)
SELECT p.province,
       COALESCE(a.job_count, 0) AS job_count,
       CAST(COALESCE(a.headcount_sum, 0) AS INTEGER) AS headcount_sum
FROM prov p
LEFT JOIN agg a ON a.province = p.province
ORDER BY p.ord;

-- 视图 3：两期变化（对齐 chart8_two_wave_compare.csv；shixiseng 两期）
DROP VIEW IF EXISTS v_two_wave_diff;
CREATE VIEW v_two_wave_diff AS
WITH w1 AS (SELECT * FROM clean_jobs WHERE source = 'shixiseng_2026W1'),
w2 AS (SELECT * FROM clean_jobs WHERE source = 'shixiseng_2026-12'),
d1 AS (SELECT CAST(salary_mid AS REAL) AS v FROM w1
       WHERE salary_type = 'daily' AND salary_mid IS NOT NULL),
d2 AS (SELECT CAST(salary_mid AS REAL) AS v FROM w2
       WHERE salary_type = 'daily' AND salary_mid IS NOT NULL),
dv1 AS (SELECT v, ROW_NUMBER() OVER (ORDER BY v) AS rn, COUNT(*) OVER () AS n FROM d1),
dv2 AS (SELECT v, ROW_NUMBER() OVER (ORDER BY v) AS rn, COUNT(*) OVER () AS n FROM d2),
med1 AS (SELECT AVG(v) AS med FROM dv1 WHERE rn IN ((n + 1) / 2, (n + 2) / 2)),
med2 AS (SELECT AVG(v) AS med FROM dv2 WHERE rn IN ((n + 1) / 2, (n + 2) / 2)),
c1 AS (SELECT COUNT(*) AS cnt FROM w1),
c2 AS (SELECT COUNT(*) AS cnt FROM w2),
m AS (
    SELECT
        (SELECT cnt FROM c1) AS n1,
        (SELECT cnt FROM c2) AS n2,
        (SELECT COUNT(*) FROM d1) AS dn1,
        (SELECT COUNT(*) FROM d2) AS dn2,
        (SELECT ROUND(AVG(v), 2) FROM d1) AS davg1,
        (SELECT ROUND(AVG(v), 2) FROM d2) AS davg2,
        (SELECT ROUND(med, 2) FROM med1) AS dmed1,
        (SELECT ROUND(med, 2) FROM med2) AS dmed2,
        (SELECT ROUND(AVG(CASE WHEN is_ai_related = 1 THEN 100.0 ELSE 0 END), 2) FROM w1) AS ai1,
        (SELECT ROUND(AVG(CASE WHEN is_ai_related = 1 THEN 100.0 ELSE 0 END), 2) FROM w2) AS ai2,
        (SELECT ROUND(AVG(CASE WHEN skills_desc LIKE '%人工智能%' THEN 100.0 ELSE 0 END), 2) FROM w1) AS sk1,
        (SELECT ROUND(AVG(CASE WHEN skills_desc LIKE '%人工智能%' THEN 100.0 ELSE 0 END), 2) FROM w2) AS sk2,
        (SELECT ROUND(AVG(CASE WHEN skills_desc LIKE '%Python%' THEN 100.0 ELSE 0 END), 2) FROM w1) AS py1,
        (SELECT ROUND(AVG(CASE WHEN skills_desc LIKE '%Python%' THEN 100.0 ELSE 0 END), 2) FROM w2) AS py2,
        (SELECT ROUND(AVG(CASE WHEN city_tier = '一线' THEN 100.0 ELSE 0 END), 2) FROM w1) AS tier1,
        (SELECT ROUND(AVG(CASE WHEN city_tier = '一线' THEN 100.0 ELSE 0 END), 2) FROM w2) AS tier2,
        (SELECT ROUND(AVG(CAST(skill_count_desc AS REAL)), 2) FROM w1
         WHERE skill_count_desc IS NOT NULL) AS cnt1,
        (SELECT ROUND(AVG(CAST(skill_count_desc AS REAL)), 2) FROM w2
         WHERE skill_count_desc IS NOT NULL) AS cnt2,
        (SELECT COUNT(*) FROM w1 WHERE skill_count_desc IS NOT NULL) AS cn1,
        (SELECT COUNT(*) FROM w2 WHERE skill_count_desc IS NOT NULL) AS cn2
)
SELECT '岗位数' AS metric,
       CAST(n1 AS REAL) AS wave1_value, CAST(n2 AS REAL) AS wave2_value,
       ROUND(CAST(n2 AS REAL) - CAST(n1 AS REAL), 2) AS change_abs,
       CASE WHEN n1 = 0 THEN 0.0 ELSE ROUND((CAST(n2 AS REAL) - CAST(n1 AS REAL)) / CAST(n1 AS REAL) * 100, 2) END AS change_rate,
       'relative_pct' AS change_unit, '个' AS unit, n1, n2,
       'W1 与 2026-12 两期 shixiseng 岗位数' AS note
FROM m
UNION ALL
SELECT '日薪均值', davg1, davg2, ROUND(davg2 - davg1, 2),
       CASE WHEN davg1 = 0 THEN 0.0 ELSE ROUND((davg2 - davg1) / davg1 * 100, 2) END,
       'relative_pct', '元/天', dn1, dn2, '仅 salary_type=daily 且 salary_mid 有效'
FROM m
UNION ALL
SELECT '日薪中位数', dmed1, dmed2, ROUND(dmed2 - dmed1, 2),
       CASE WHEN dmed1 = 0 THEN 0.0 ELSE ROUND((dmed2 - dmed1) / dmed1 * 100, 2) END,
       'relative_pct', '元/天', dn1, dn2, '仅 salary_type=daily 且 salary_mid 有效'
FROM m
UNION ALL
SELECT 'AI 相关岗位占比', ai1, ai2, ROUND(ai2 - ai1, 2), ROUND(ai2 - ai1, 2), 'pp', '%', n1, n2,
       '分母为各期全部岗位；占比类：change_abs/change_rate 均为百分点(pp)，相对变化 '
       || printf('%.2f', CASE WHEN ai1 = 0 THEN 0.0 ELSE ROUND((ai2 - ai1) / ai1 * 100, 2) END) || '%'
FROM m
UNION ALL
SELECT '人工智能技能占比', sk1, sk2, ROUND(sk2 - sk1, 2), ROUND(sk2 - sk1, 2), 'pp', '%', n1, n2,
       '仅描述文本挖掘口径 skills_desc；分母为各期全部岗位；占比类：change_abs/change_rate 均为百分点(pp)，相对变化 '
       || printf('%.2f', CASE WHEN sk1 = 0 THEN 0.0 ELSE ROUND((sk2 - sk1) / sk1 * 100, 2) END) || '%'
FROM m
UNION ALL
SELECT 'Python 技能占比', py1, py2, ROUND(py2 - py1, 2), ROUND(py2 - py1, 2), 'pp', '%', n1, n2,
       '仅描述文本挖掘口径 skills_desc；分母为各期全部岗位；占比类：change_abs/change_rate 均为百分点(pp)，相对变化 '
       || printf('%.2f', CASE WHEN py1 = 0 THEN 0.0 ELSE ROUND((py2 - py1) / py1 * 100, 2) END) || '%'
FROM m
UNION ALL
SELECT '一线城市岗位占比', tier1, tier2, ROUND(tier2 - tier1, 2), ROUND(tier2 - tier1, 2), 'pp', '%', n1, n2,
       '分母为各期全部岗位；占比类：change_abs/change_rate 均为百分点(pp)，相对变化 '
       || printf('%.2f', CASE WHEN tier1 = 0 THEN 0.0 ELSE ROUND((tier2 - tier1) / tier1 * 100, 2) END) || '%'
FROM m
UNION ALL
SELECT '平均技能数', cnt1, cnt2, ROUND(cnt2 - cnt1, 2),
       CASE WHEN cnt1 = 0 THEN 0.0 ELSE ROUND((cnt2 - cnt1) / cnt1 * 100, 2) END,
       'relative_pct', '个/岗', cn1, cn2, 'skill_count_desc（仅描述文本挖掘）'
FROM m;
