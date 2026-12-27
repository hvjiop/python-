-- ============================================================
-- 就业数据分析 — SQLite 存储结构
-- 设计原则：
--   1. raw 层保留原始 JSON 全量（审计追溯，绝不修改）
--   2. 结构化层只抽分析要用的字段
--   3. 校验问题单独成表，不污染主表
--   4. clean 层由校验通过的数据生成，可重建
-- ============================================================

-- ---------- 原始层：主源岗位（公共招聘网） ----------
-- 主键设计说明（实测修正）：
--   最初用 job_id 单列主键，导入后 1200+895=2095 行只剩 2014 行 —— 说明两次采集
--   有 81 个 job_id 重叠，后者覆盖了前者，批次痕迹被抹掉，无法做双期对比。
--   改为 (job_id, batch) 复合主键：同一岗位在不同批次各存一行，
--   既能保留全部原始记录，又能用重叠岗位做「同一岗位跨批次一致性校验」。
DROP TABLE IF EXISTS raw_mohrss;
CREATE TABLE raw_mohrss (
    job_id          INTEGER NOT NULL,      -- acb200 岗位主键（源站唯一）
    company         TEXT,                  -- aab004 单位名称
    job_title       TEXT,                  -- aca112 职位名称
    job_category    TEXT,                  -- aca111_ 岗位类别
    salary_lo       INTEGER,               -- acb241 月薪下限
    salary_hi       INTEGER,               -- acb242 月薪上限
    edu_code        TEXT,                  -- acb228 学历编码（实测 99% 失效）
    exp_code        TEXT,                  -- acb239 经验编码（实测 86% 失效）
    emp_type        TEXT,                  -- aac014 单位类型
    industry_code   TEXT,                  -- aac011 行业编码
    area_code       TEXT,                  -- aab301 行政区划编码（可靠，GB/T 2260）
    area_county     TEXT,                  -- aab302 区县名
    area_raw        TEXT,                  -- area_ 源站字段（实测有 bug，仅留存不用于分析）
    addr_raw        TEXT,                  -- acb202 单位地址（不用于地区分析）
    desc_raw        TEXT,                  -- acb22a 职位描述（实测中位仅 6 字符）
    headcount       INTEGER,               -- acb222 招聘人数
    publish_date    TEXT,                  -- s_aae395 发布日期
    query_city      TEXT,                  -- 采集时 AREA 参数对应的城市（分层采样标记）
    query_code      TEXT,                  -- 采集时 AREA 参数编码
    batch           TEXT NOT NULL,         -- 采集批次标识（用于双期对比）
    payload         TEXT NOT NULL,         -- 原始 JSON 全量（审计用，不可丢）
    loaded_at       TEXT NOT NULL,
    PRIMARY KEY (job_id, batch)
);

CREATE INDEX idx_mohrss_area   ON raw_mohrss(area_code);
CREATE INDEX idx_mohrss_batch  ON raw_mohrss(batch);
CREATE INDEX idx_mohrss_salary ON raw_mohrss(salary_lo, salary_hi);

-- ---------- 原始层：补位源实习岗（实习僧） ----------
DROP TABLE IF EXISTS raw_shixiseng;
CREATE TABLE raw_shixiseng (
    uuid            TEXT PRIMARY KEY,      -- inn_xxxxx
    job_name        TEXT,
    salary_raw      TEXT,                  -- 原始 "200/天" / "120-150/天" / "薪资面议"
    salary_lo       REAL,                  -- 解析后日薪下限
    salary_hi       REAL,                  -- 解析后日薪上限
    city            TEXT,
    education       TEXT,                  -- 本科/硕士/大专/不限/博士
    week_days       TEXT,                  -- "5天／周"
    intern_period   TEXT,                  -- "实习3个月"
    company         TEXT,
    description     TEXT,                  -- 正文（中位 350 字符，技能词来源）
    batch           TEXT NOT NULL,
    payload         TEXT NOT NULL,
    loaded_at       TEXT NOT NULL
);

CREATE INDEX idx_sxs_city ON raw_shixiseng(city);
CREATE INDEX idx_sxs_edu  ON raw_shixiseng(education);

-- ---------- 城市真实在册岗位数（热力图专用，非样本量） ----------
DROP TABLE IF EXISTS city_total;
CREATE TABLE city_total (
    city_name       TEXT PRIMARY KEY,
    area_code       TEXT,
    total_jobs      INTEGER NOT NULL,      -- site 返回的 totalcount
    batch           TEXT NOT NULL,
    captured_at     TEXT NOT NULL
);

-- ---------- 校验问题台账（所有不合格记录都进这里） ----------
DROP TABLE IF EXISTS validation_issues;
CREATE TABLE validation_issues (
    issue_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    batch           TEXT NOT NULL,
    source          TEXT NOT NULL,         -- mohrss / shixiseng / city_total
    record_key      TEXT,                  -- 主键值
    layer           TEXT NOT NULL,         -- L1结构 / L2业务 / L3交叉 / L4统计
    rule            TEXT NOT NULL,         -- 规则 ID
    severity        TEXT NOT NULL,         -- fatal / warn / info
    detail          TEXT,
    detected_at     TEXT NOT NULL
);

CREATE INDEX idx_issue_batch ON validation_issues(batch, severity);

-- ---------- 校验汇总（每次跑批写一条） ----------
DROP TABLE IF EXISTS validation_summary;
CREATE TABLE validation_summary (
    run_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    batch           TEXT NOT NULL,
    source          TEXT NOT NULL,
    total_records   INTEGER,
    passed          INTEGER,
    failed_fatal    INTEGER,
    warned          INTEGER,
    pass_rate       REAL,
    rules_applied   INTEGER,
    run_at          TEXT NOT NULL
);

-- ---------- 清洗后的分析表（由校验通过的数据生成） ----------
DROP TABLE IF EXISTS clean_mohrss;
CREATE TABLE clean_mohrss AS SELECT * FROM raw_mohrss WHERE 0;

DROP TABLE IF EXISTS clean_shixiseng;
CREATE TABLE clean_shixiseng AS SELECT * FROM raw_shixiseng WHERE 0;
