#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
organize_recent_data.py — 合并仓库归档数据 + 本次爬取数据，并按“一年内”口径整理。

数据源：
  1. `_archive/prototype/data/employment.db`
       - clean_mohrss     中国公共招聘网（2026W1 默认翻页 + 分层采样）
       - clean_shixiseng  实习僧（2026W1 归档）
  2. `data/raw_jobs.csv`   本次实习僧采集（2026-12-04）
  3. `data/raw_history.csv` 公考/考编/考研历史数据

输出：
  data/processed/jobs_recent_1y.csv        全部一年内岗位（按 job_id/uuid 去重）
  data/processed/jobs_recent_1y_dedup.csv  再按“岗位名+公司+城市”去重
  data/processed/history_recent_1y.csv     一年内历史数据（按 year>=2026 严格口径）
  data/processed/history_full.csv          完整历史数据（保留趋势参考）
  data/processed/excluded_older_than_1y.csv 被剔除的记录清单
  data/processed/recent_1y.db              SQLite 版本
  data/processed/README.md                 口径与字段说明

口径：
  * 截止日：2026-12-04；一年内 = 日期 >= 2025-12-04。
  * 岗位优先用 publish_date；归档实习僧没有发布时间，用 crawl_time/collected_at。
  * 历史数据按 year 粗粒度，严格保留 2026；2025 及以前进入“完整历史”参考文件。
  * 中国公共招聘网的学历/经验编码大面积失效，不猜测映射，统一记“未标注”，编码另列。
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sqlite3
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

from spider import clean_text, extract_skills

ROOT = Path(__file__).resolve().parent
ARCHIVE_DB = ROOT / "_archive" / "prototype" / "data" / "employment.db"
RAW_JOBS = ROOT / "data" / "raw_jobs.csv"
RAW_HISTORY = ROOT / "data" / "raw_history.csv"
OUT_DIR = ROOT / "data" / "processed"

CUTOFF = "2025-12-04"
HISTORY_CUTOFF_YEAR = 2026

JOB_FIELDS = [
    "record_id", "source", "source_name", "source_group",
    "job_title", "company", "city",
    "salary_raw", "salary_min", "salary_max", "salary_unit",
    "education", "experience", "industry", "skills",
    "publish_date", "collected_at", "date_basis", "description",
    "headcount", "job_category", "source_url", "days_per_week", "duration",
    "education_code", "experience_code", "industry_code", "area_code", "batch",
    "is_business_duplicate",
]

HISTORY_FIELDS = [
    "category", "job_or_school", "recruit_num", "apply_num",
    "competition_ratio", "score_line", "year", "region", "source",
    "source_url", "collected_at", "note",
]


def parse_dt(value: str | None) -> datetime | None:
    s = (value or "").strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(s[:len(fmt)], fmt)
        except ValueError:
            pass
    m = re.match(r"(20\d{2})[-/.](\d{1,2})[-/.](\d{1,2})", s)
    if m:
        try:
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    return None


def date_str(value: str | None) -> str:
    d = parse_dt(value)
    return d.strftime("%Y-%m-%d") if d else ""


def norm_key(value: str | None) -> str:
    s = (value or "").lower()
    s = re.sub(r"[\s\u3000]+", "", s)
    s = re.sub(r"[（）()【】\[\]·•,，.。:：;；!！?？/\\|_\-—–]+", "", s)
    return s


def sanitize(text: str | None) -> str:
    s = clean_text(text, keep_newlines=True)
    s = re.sub(r"1[3-9]\d{9}", "[手机号已脱敏]", s)
    s = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "[邮箱已脱敏]", s)
    return s


def pick_city(area_raw: str | None, area_county: str | None, query_city: str | None) -> str:
    a = clean_text(area_raw)
    c = clean_text(area_county)
    q = clean_text(query_city)
    if a.endswith("市"):
        return a
    if c.endswith("市"):
        return c
    if q:
        return q
    return a or c


def salary_text(lo: Any, hi: Any, unit: str) -> str:
    try:
        lo_f = float(lo) if lo not in (None, "") else None
        hi_f = float(hi) if hi not in (None, "") else None
    except (TypeError, ValueError):
        lo_f = hi_f = None
    if not lo_f and not hi_f:
        return "薪资面议"
    lo_f = lo_f or hi_f
    hi_f = hi_f or lo_f
    if lo_f == hi_f:
        return f"{int(lo_f)}{unit}"
    return f"{int(lo_f)}-{int(hi_f)}{unit}"


def nonempty_count(row: dict[str, Any]) -> int:
    return sum(1 for v in row.values() if str(v or "").strip())


def is_ours(row: dict[str, Any]) -> int:
    return 1 if row.get("source") == "shixiseng_2026-12" else 0


def load_mohrss(conn: sqlite3.Connection) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    conn.row_factory = sqlite3.Row
    rows = [dict(r) for r in conn.execute("SELECT * FROM clean_mohrss")]
    # 同一 job_id 只留 loaded_at 最新的一条
    by_id: dict[str, dict[str, Any]] = {}
    for r in rows:
        k = str(r.get("job_id") or "")
        if not k:
            continue
        if k not in by_id or (r.get("loaded_at") or "") > (by_id[k].get("loaded_at") or ""):
            by_id[k] = r

    out, excluded = [], []
    for r in by_id.values():
        d = date_str(r.get("publish_date"))
        record = {
            "record_id": f"mohrss:{r['job_id']}",
            "source": "mohrss_2026W1_strat" if "strat" in (r.get("batch") or "") else "mohrss_2026W1",
            "source_name": "中国公共招聘网（仓库归档）",
            "source_group": "mohrss",
            "job_title": clean_text(r.get("job_title")),
            "company": clean_text(r.get("company")),
            "city": pick_city(r.get("area_raw"), r.get("area_county"), r.get("query_city")),
            "salary_raw": salary_text(r.get("salary_lo"), r.get("salary_hi"), "元/月"),
            "salary_min": r.get("salary_lo") or "",
            "salary_max": r.get("salary_hi") or "",
            "salary_unit": "元/月",
            "education": "未标注",
            "experience": "未标注",
            "industry": "",
            "skills": extract_skills(clean_text(r.get("desc_raw"))),
            "publish_date": d,
            "collected_at": clean_text(r.get("loaded_at")),
            "date_basis": "publish_date",
            "description": sanitize(r.get("desc_raw")),
            "headcount": r.get("headcount") or "",
            "job_category": clean_text(r.get("job_category")),
            "source_url": "",
            "days_per_week": "",
            "duration": "",
            "education_code": clean_text(r.get("edu_code")),
            "experience_code": clean_text(r.get("exp_code")),
            "industry_code": clean_text(r.get("industry_code")),
            "area_code": clean_text(r.get("area_code")),
            "batch": clean_text(r.get("batch")),
        }
        if d and d >= CUTOFF:
            out.append(record)
        else:
            excluded.append({
                "dataset": "jobs", "record_id": record["record_id"],
                "title_or_school": record["job_title"], "date": d or record["collected_at"],
                "reason": f"日期 {d or '缺失'} 早于截止日 {CUTOFF}",
            })
    return out, excluded


def load_archived_shixiseng(conn: sqlite3.Connection) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    conn.row_factory = sqlite3.Row
    rows = [dict(r) for r in conn.execute("SELECT * FROM clean_shixiseng")]
    out, excluded = [], []
    for r in rows:
        payload = {}
        try:
            payload = json.loads(r.get("payload") or "{}")
        except Exception:
            pass
        collected = clean_text(payload.get("crawl_time") or r.get("loaded_at"))
        d = date_str(collected)
        rec = {
            "record_id": f"shixiseng:{r['uuid']}",
            "source": "shixiseng_2026W1",
            "source_name": "实习僧（仓库归档 2026W1）",
            "source_group": "shixiseng",
            "job_title": clean_text(r.get("job_name")),
            "company": clean_text(r.get("company")),
            "city": clean_text(r.get("city")),
            "salary_raw": clean_text(r.get("salary_raw")),
            "salary_min": r.get("salary_lo") or "",
            "salary_max": r.get("salary_hi") or "",
            "salary_unit": "元/天" if ("/天" in (r.get("salary_raw") or "") or "元/天" in (r.get("salary_raw") or "")) else "",
            "education": clean_text(r.get("education")),
            "experience": "未标注",
            "industry": "",
            "skills": extract_skills(clean_text(r.get("description"))),
            "publish_date": "",
            "collected_at": collected,
            "date_basis": "collected_at",
            "description": sanitize(r.get("description")),
            "headcount": "",
            "job_category": "",
            "source_url": f"https://www.shixiseng.com/intern/{r['uuid']}",
            "days_per_week": clean_text(r.get("week_days")),
            "duration": clean_text(r.get("intern_period")),
            "education_code": "",
            "experience_code": "",
            "industry_code": "",
            "area_code": "",
            "batch": clean_text(r.get("batch")),
        }
        if d and d >= CUTOFF:
            out.append(rec)
        else:
            excluded.append({
                "dataset": "jobs", "record_id": rec["record_id"],
                "title_or_school": rec["job_title"], "date": d or collected,
                "reason": f"日期 {d or '缺失'} 早于截止日 {CUTOFF}",
            })
    return out, excluded


def load_our_jobs() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    out, excluded = [], []
    with RAW_JOBS.open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            d = date_str(r.get("publish_date"))
            rec = {
                "record_id": f"shixiseng:{r.get('job_id')}",
                "source": "shixiseng_2026-12",
                "source_name": "实习僧（本次采集 2026-12）",
                "source_group": "shixiseng",
                "job_title": clean_text(r.get("job_title")),
                "company": clean_text(r.get("company")),
                "city": clean_text(r.get("city")),
                "salary_raw": clean_text(r.get("salary_raw")),
                "salary_min": r.get("salary_min") or "",
                "salary_max": r.get("salary_max") or "",
                "salary_unit": clean_text(r.get("salary_unit")),
                "education": clean_text(r.get("education")),
                "experience": clean_text(r.get("experience")) or "未标注",
                "industry": clean_text(r.get("industry")),
                "skills": clean_text(r.get("skills")),
                "publish_date": d,
                "collected_at": clean_text(r.get("collected_at")),
                "date_basis": "publish_date",
                "description": sanitize(r.get("description")),
                "headcount": "",
                "job_category": "",
                "source_url": clean_text(r.get("source_url")),
                "days_per_week": clean_text(r.get("days_per_week")),
                "duration": clean_text(r.get("duration")),
                "education_code": "",
                "experience_code": "",
                "industry_code": "",
                "area_code": "",
                "batch": "2026-12",
            }
            if d and d >= CUTOFF:
                out.append(rec)
            else:
                excluded.append({
                    "dataset": "jobs", "record_id": rec["record_id"],
                    "title_or_school": rec["job_title"], "date": d or rec["collected_at"],
                    "reason": f"日期 {d or '缺失'} 早于截止日 {CUTOFF}",
                })
    return out, excluded


def dedup_jobs(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    # 1) record_id 去重：优先本次采集、字段更全、采集时间更新
    by_id: dict[str, dict[str, Any]] = {}
    for r in records:
        rid = r["record_id"]
        old = by_id.get(rid)
        if old is None:
            by_id[rid] = r
            continue
        new_score = (is_ours(r), nonempty_count(r), r.get("collected_at") or "")
        old_score = (is_ours(old), nonempty_count(old), old.get("collected_at") or "")
        if new_score > old_score:
            by_id[rid] = r

    rows = list(by_id.values())
    rows.sort(key=lambda r: (
        r.get("publish_date") or r.get("collected_at") or "",
        is_ours(r),
        nonempty_count(r),
    ), reverse=True)

    # 2) 业务键去重标记：同一 source_group 内，岗位名+公司+城市 相同视为重复
    seen: set[str] = set()
    for r in rows:
        key = r["source_group"] + "|" + norm_key(r.get("job_title")) + "|" + norm_key(r.get("company")) + "|" + norm_key(r.get("city"))
        if key in seen:
            r["is_business_duplicate"] = 1
        else:
            seen.add(key)
            r["is_business_duplicate"] = 0
    return rows


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fields})


def write_sqlite(path: Path, jobs: list[dict[str, Any]], jobs_dedup: list[dict[str, Any]],
                 hist_recent: list[dict[str, Any]], hist_full: list[dict[str, Any]]) -> None:
    con = sqlite3.connect(path)
    cur = con.cursor()
    for table, rows, fields in [
        ("jobs_recent_1y", jobs, JOB_FIELDS),
        ("jobs_recent_1y_dedup", jobs_dedup, JOB_FIELDS),
        ("history_recent_1y", hist_recent, HISTORY_FIELDS),
        ("history_full", hist_full, HISTORY_FIELDS),
    ]:
        cur.execute(f'DROP TABLE IF EXISTS "{table}"')
        cols = []
        for f in fields:
            if f in {"salary_min", "salary_max", "headcount", "recruit_num", "apply_num", "competition_ratio", "year"}:
                cols.append(f'"{f}" REAL')
            else:
                cols.append(f'"{f}" TEXT')
        cur.execute(f'CREATE TABLE "{table}" ({", ".join(cols)})')
        cur.executemany(
            f'INSERT INTO "{table}" ({",".join(chr(34)+f+chr(34) for f in fields)}) VALUES ({",".join(["?"]*len(fields))})',
            [[r.get(f, "") for f in fields] for r in rows],
        )
        cur.execute(f'CREATE INDEX IF NOT EXISTS "idx_{table}_source" ON "{table}" (source)')
    con.commit()
    con.close()


def write_readme(jobs: list[dict[str, Any]], jobs_dedup: list[dict[str, Any]],
                 hist_recent: list[dict[str, Any]], hist_full: list[dict[str, Any]],
                 excluded: list[dict[str, Any]]) -> None:
    source_counts = Counter(r["source"] for r in jobs)
    group_counts = Counter(r["source_group"] for r in jobs)
    lines = [
        "# 一年内数据整理说明",
        "",
        f"- 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"- 截止日：{CUTOFF}；一年内 = 日期 >= {CUTOFF}",
        "- 原始归档保留在 `_archive/prototype/data/` 与 `data/raw_*.csv`，本目录是分析用近期视图。",
        "",
        "## 输出文件",
        "",
        "| 文件 | 行数 | 说明 |",
        "|---|---:|---|",
        f"| `jobs_recent_1y.csv` | {len(jobs)} | 全部一年内岗位，按 record_id 去重 |",
        f"| `jobs_recent_1y_dedup.csv` | {len(jobs_dedup)} | 再按“岗位名+公司+城市”去重 |",
        f"| `history_recent_1y.csv` | {len(hist_recent)} | 历史数据严格保留 year>={HISTORY_CUTOFF_YEAR} |",
        f"| `history_full.csv` | {len(hist_full)} | 完整历史数据，供多年趋势参考 |",
        f"| `excluded_older_than_1y.csv` | {len(excluded)} | 被剔除的记录清单 |",
        "| `recent_1y.db` | — | 上述 4 张表的 SQLite 版本 |",
        "",
        "## 岗位来源",
        "",
        "| source | 行数 |",
        "|---|---:|",
    ]
    for k, v in source_counts.most_common():
        lines.append(f"| `{k}` | {v} |")
    lines += [
        "",
        "| source_group | 行数 |",
        "|---|---:|",
    ]
    for k, v in group_counts.most_common():
        lines.append(f"| `{k}` | {v} |")
    lines += [
        "",
        "## 主要字段",
        "",
        "| 字段 | 说明 |",
        "|---|---|",
        "| `record_id` | 统一主键：`mohrss:<job_id>` 或 `shixiseng:<uuid>` |",
        "| `source` / `source_group` | 具体批次 / 数据源大类（mohrss、shixiseng） |",
        "| `job_title` / `company` / `city` | 岗位、公司、城市 |",
        "| `salary_raw` / `salary_min` / `salary_max` / `salary_unit` | 原始薪资与解析值；单位可能是元/月或元/天 |",
        "| `education` / `experience` | 学历/经验；归档数据编码失效时统一“未标注” |",
        "| `skills` | 从描述抽取的技能标签（`|` 分隔） |",
        "| `publish_date` / `collected_at` / `date_basis` | 发布时间、采集时间、采用哪个日期做一年内判断 |",
        "| `description` | 已脱敏的职位描述 |",
        "| `headcount` / `job_category` | 招聘人数 / 岗位类别（公共招聘网） |",
        "| `is_business_duplicate` | 同一 source_group 内“岗位名+公司+城市”是否重复 |",
        "",
        "## 口径",
        "",
        "1. 岗位优先使用 `publish_date`；实习僧 2026W1 归档没有发布时间，使用 `crawl_time` 并记入 `collected_at`，`date_basis=collected_at`。",
        "2. 中国公共招聘网的学历/经验编码大面积失效，不猜测映射；`education`/`experience` 统一为“未标注”，原始编码保留在 `education_code`/`experience_code`。",
        "3. 同一 `record_id` 只保留一条：优先本次 2026-12 采集，其次字段更全、采集时间更新。",
        "4. `is_business_duplicate=1` 表示同一 source_group 内“岗位名+公司+城市”重复；`jobs_recent_1y_dedup.csv` 已剔除这些行，但保留多岗位/多招聘人数的可能性请谨慎使用。",
        "5. 历史数据 `history_recent_1y.csv` 按年份严格保留 2026；2025 年及更早的记录在 `history_full.csv` 中保留，避免丢失趋势数据。",
        "6. 描述中的手机号、邮箱已脱敏。",
        "7. 公共招聘网 `area_raw`/`area_county` 存在“省级/区县”混用，`city` 可能落到省级；`area_code` 已保留，便于后续按 GB/T 2260 映射到地市。",
        "",
        "## 剔除统计",
        "",
        f"- 岗位剔除：{sum(1 for x in excluded if x['dataset']=='jobs')} 条（超过一年或日期缺失）。",
        f"- 历史数据剔除：{sum(1 for x in excluded if x['dataset']=='history')} 条（year < {HISTORY_CUTOFF_YEAR}，完整数据另存 `history_full.csv`）。",
    ]
    (OUT_DIR / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    global CUTOFF, OUT_DIR
    ap = argparse.ArgumentParser()
    ap.add_argument("--cutoff", default=CUTOFF)
    ap.add_argument("--out-dir", default=str(OUT_DIR))
    args = ap.parse_args()

    CUTOFF = args.cutoff
    OUT_DIR = Path(args.out_dir)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    con = sqlite3.connect(ARCHIVE_DB)
    moh, ex1 = load_mohrss(con)
    shx, ex2 = load_archived_shixiseng(con)
    con.close()
    ours, ex3 = load_our_jobs()
    excluded = ex1 + ex2 + ex3

    jobs = dedup_jobs(moh + shx + ours)
    jobs_dedup = [r for r in jobs if r["is_business_duplicate"] == 0]

    hist_full: list[dict[str, Any]] = []
    with RAW_HISTORY.open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            row = {k: (v or "").strip() for k, v in r.items() if k}
            hist_full.append(row)
    hist_recent = []
    for r in hist_full:
        try:
            y = int(r.get("year") or 0)
        except ValueError:
            y = 0
        if y >= HISTORY_CUTOFF_YEAR:
            hist_recent.append(r)
        else:
            excluded.append({
                "dataset": "history", "record_id": f"history:{r.get('category')}:{r.get('job_or_school')}:{y}",
                "title_or_school": r.get("job_or_school"), "date": str(y),
                "reason": f"year {y} < {HISTORY_CUTOFF_YEAR}",
            })

    write_csv(OUT_DIR / "jobs_recent_1y.csv", jobs, JOB_FIELDS)
    write_csv(OUT_DIR / "jobs_recent_1y_dedup.csv", jobs_dedup, JOB_FIELDS)
    write_csv(OUT_DIR / "history_recent_1y.csv", hist_recent, HISTORY_FIELDS)
    write_csv(OUT_DIR / "history_full.csv", hist_full, HISTORY_FIELDS)
    write_csv(OUT_DIR / "excluded_older_than_1y.csv", excluded,
              ["dataset", "record_id", "title_or_school", "date", "reason"])
    write_sqlite(OUT_DIR / "recent_1y.db", jobs, jobs_dedup, hist_recent, hist_full)
    write_readme(jobs, jobs_dedup, hist_recent, hist_full, excluded)

    print(f"jobs_recent_1y        {len(jobs)}")
    print(f"jobs_recent_1y_dedup  {len(jobs_dedup)}")
    print(f"history_recent_1y     {len(hist_recent)}")
    print(f"history_full          {len(hist_full)}")
    print(f"excluded              {len(excluded)}")
    print(f"output                {OUT_DIR}")


if __name__ == "__main__":
    main()
