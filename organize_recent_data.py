#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""organize_recent_data.py — B-02/B-03 修订版：从 canonical raw/raw_repaired 生成分析视图。

输入（均为 canonical，不再读取 _archive sqlite 或 data/raw_jobs.csv 等 legacy 输入）：
  data/raw_repaired/mohrss_2026W1_repaired.csv         修复后的 mohrss W1
  data/raw_repaired/mohrss_2026W1_strat_repaired.csv   修复后的 mohrss 分层
  data/raw/shixiseng_2026W1_raw.csv                     实习僧归档（legacy）
  data/raw/shixiseng_2026-12_raw.csv                    实习僧本次（live capture）
  data/raw/history_2026-12_raw.csv                      公考/考研历史（curated public source）

输出：
  data/processed/jobs_recent_1y.csv          3,981（一年内、record_id 去重后的全集）
  data/processed/jobs_recent_1y_dedup.csv    3,803（统一业务键去重后的分析主表）
  data/processed/history_recent_1y.csv / history_full.csv
  data/processed/excluded_older_than_1y.csv
  data/processed/recent_1y.db
  data/processed/README.md

B-02：所有时间统一为 `YYYY-MM-DD HH:MM:SS`（collected_at）与 `YYYY-MM-DD`（publish_date）；
      publish_date 缺失时以 collected_at 为日期口径，并写 publish_date_missing=1。
B-03：业务去重键 = source_group + 归一化岗位名 + 公司 + 城市（NFKC/casefold/去标点，城市去“市”后缀）。
      保留优先级沿用旧实现排序（日期新、本次采集优先、字段更全优先），仅修复城市归一化，
      因此 dedup 从 3,804 → 3,803，唯一新剔除 mohrss:81850947（与 mohrss:81850945 同键）。
"""
from __future__ import annotations

import argparse
import csv
import sqlite3
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

from spider import clean_text, extract_skills
from src.pipeline.common import (
    DT_FORMAT, PROCESSED, RAW, RAW_REPAIRED, business_key, normalize_date,
)

ROOT = Path(__file__).resolve().parent
OUT_DIR = PROCESSED
CUTOFF = "2025-12-04"
HISTORY_CUTOFF_YEAR = 2026

OLD_JOB_FIELDS = [
    "record_id", "source", "source_name", "source_group",
    "job_title", "company", "city",
    "salary_raw", "salary_min", "salary_max", "salary_unit",
    "education", "experience", "industry", "skills",
    "publish_date", "collected_at", "date_basis", "description",
    "headcount", "job_category", "source_url", "days_per_week", "duration",
    "education_code", "experience_code", "industry_code", "area_code", "batch",
    "is_business_duplicate",
]
NEW_JOB_FIELDS = ["provenance_level", "source_url_valid", "publish_date_missing", "record_hash"]
JOB_FIELDS = OLD_JOB_FIELDS + NEW_JOB_FIELDS

HISTORY_FIELDS = [
    "category", "job_or_school", "recruit_num", "apply_num",
    "competition_ratio", "score_line", "year", "region", "source",
    "source_url", "collected_at", "note",
]


def read_csv_any(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        return list(reader.fieldnames or []), [{(k or ""): (v or "") for k, v in r.items() if k is not None} for r in reader]


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fields})


def sanitize(text: str | None) -> str:
    s = clean_text(text, keep_newlines=True)
    import re
    s = re.sub(r"1[3-9]\d{9}", "[手机号已脱敏]", s)
    s = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "[邮箱已脱敏]", s)
    return s


def pick_city(area_raw: str | None, area_county: str | None, query_city: str | None) -> str:
    a, c, q = clean_text(area_raw), clean_text(area_county), clean_text(query_city)
    if a.endswith("市"):
        return a
    if c.endswith("市"):
        return c
    if q:
        return q
    return a or c


def salary_text(lo: Any, hi: Any, unit: str) -> str:
    try:
        lo_f = float(lo) if str(lo or "").strip() not in ("", "None") else None
        hi_f = float(hi) if str(hi or "").strip() not in ("", "None") else None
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


def _is_valid_url(url: str) -> bool:
    from src.pipeline.common import valid_url
    return valid_url(url)


def load_mohrss() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """读 raw_repaired 的两个 mohrss 文件，复现归档清洗口径。"""
    rows: list[dict[str, str]] = []
    for name in ["mohrss_2026W1_repaired.csv", "mohrss_2026W1_strat_repaired.csv"]:
        _, rr = read_csv_any(RAW_REPAIRED / name)
        rows.extend(rr)

    # 归档 pipeline 的 fatal 规则：salary_hi 为空/0 且 salary_lo>0 的 46 行未进入 clean_mohrss；
    # 它们保留在 raw（可对账），不参与 processed。
    valid: list[dict[str, str]] = []
    for r in rows:
        try:
            hi_zero = str(r.get("salary_hi", "")).strip() in ("", "0", "0.0")
            lo_pos = float(r.get("salary_lo") or 0) > 0
        except ValueError:
            hi_zero, lo_pos = False, False
        if hi_zero and lo_pos:
            continue
        valid.append(r)

    # 同 job_id 取 crawled_at（archive loaded_at）最新；并列时保留先出现者（W1）。
    by_id: dict[str, dict[str, str]] = {}
    for r in valid:
        k = str(r.get("job_id") or "")
        if not k:
            continue
        if k not in by_id or (r.get("crawled_at") or "") > (by_id[k].get("crawled_at") or ""):
            by_id[k] = r

    out, excluded = [], []
    for r in by_id.values():
        d = normalize_date(r.get("publish_date"))[0]
        is_strat = r.get("crawl_batch") == "2026W1_strat"
        rec: dict[str, Any] = {
            "record_id": f"mohrss:{r['job_id']}",
            "source": "mohrss_2026W1_strat" if is_strat else "mohrss_2026W1",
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
            "collected_at": r.get("crawled_at", ""),
            "date_basis": "publish_date",
            "description": sanitize(r.get("desc_raw")),
            # 归档原始 int 0 在旧 clean 口径中表示“未披露”，保持空值而非伪造为 0 人
            "headcount": "" if str(r.get("headcount", "")).strip() in ("", "0", "0.0") else r.get("headcount"),
            "job_category": clean_text(r.get("job_category")),
            "source_url": "",
            "days_per_week": "",
            "duration": "",
            "education_code": clean_text(r.get("edu_code")),
            "experience_code": clean_text(r.get("exp_code")),
            "industry_code": clean_text(r.get("industry_code")),
            "area_code": clean_text(r.get("area_code")),
            "batch": clean_text(r.get("batch")),
            "provenance_level": r.get("provenance_level", "legacy_archive"),
            "source_url_valid": 0,
            "publish_date_missing": 0 if d else 1,
            "record_hash": r.get("record_hash", ""),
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


def load_shixiseng_w1() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    _, rows = read_csv_any(RAW / "shixiseng_2026W1_raw.csv")
    out, excluded = [], []
    for r in rows:
        crawled = r.get("crawled_at", "")
        d = crawled[:10]
        rec: dict[str, Any] = {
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
            "collected_at": crawled,
            "date_basis": "collected_at",
            "description": sanitize(r.get("description")),
            "headcount": "",
            "job_category": "",
            "source_url": r.get("source_url", ""),
            "days_per_week": clean_text(r.get("week_days")),
            "duration": clean_text(r.get("intern_period")),
            "education_code": "",
            "experience_code": "",
            "industry_code": "",
            "area_code": "",
            "batch": clean_text(r.get("batch")),
            "provenance_level": r.get("provenance_level", "legacy_archive"),
            "source_url_valid": 1 if _is_valid_url(r.get("source_url", "")) else 0,
            "publish_date_missing": 1,
            "record_hash": r.get("record_hash", ""),
        }
        if d and d >= CUTOFF:
            out.append(rec)
        else:
            excluded.append({
                "dataset": "jobs", "record_id": rec["record_id"],
                "title_or_school": rec["job_title"], "date": d or crawled,
                "reason": f"日期 {d or '缺失'} 早于截止日 {CUTOFF}",
            })
    return out, excluded


def load_our_jobs() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    _, rows = read_csv_any(RAW / "shixiseng_2026-12_raw.csv")
    out, excluded = [], []
    for r in rows:
        d = normalize_date(r.get("publish_date"))[0]
        crawled = r.get("crawled_at", "")
        rec: dict[str, Any] = {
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
            "collected_at": crawled,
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
            "provenance_level": r.get("provenance_level", "live_capture"),
            "source_url_valid": 1 if _is_valid_url(r.get("source_url", "")) else 0,
            "publish_date_missing": 0 if d else 1,
            "record_hash": r.get("record_hash", ""),
        }
        if d and d >= CUTOFF:
            out.append(rec)
        else:
            excluded.append({
                "dataset": "jobs", "record_id": rec["record_id"],
                "title_or_school": rec["job_title"], "date": d or crawled,
                "reason": f"日期 {d or '缺失'} 早于截止日 {CUTOFF}",
            })
    return out, excluded


def dedup_jobs(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    # 1) record_id 去重：优先本次采集、字段更全、采集时间更新（保持不变）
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

    # 2) 业务键去重标记：统一 business_key（B-03 裁决：城市归一化去“市”后缀）
    seen: set[str] = set()
    for r in rows:
        key = business_key(r)
        if key in seen:
            r["is_business_duplicate"] = 1
        else:
            seen.add(key)
            r["is_business_duplicate"] = 0
    return rows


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
            elif f in {"source_url_valid", "publish_date_missing", "is_business_duplicate"}:
                cols.append(f'"{f}" INTEGER')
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
    prov_counts = Counter(r["provenance_level"] for r in jobs)
    missing_pub = sum(1 for r in jobs if r["publish_date_missing"] == 1)
    lines = [
        "# 近一年数据整理说明（整改后 canonical 分析视图）",
        "",
        f"- 生成时间：{datetime.now().strftime(DT_FORMAT)}",
        f"- 截止日：{CUTOFF}；一年内 = 岗位日期 >= {CUTOFF}",
        "- 输入：`data/raw_repaired/`（mohrss 修复件）与 `data/raw/`（其余 canonical raw）；不再读取 `_archive` sqlite、`data/raw_jobs.csv`、`data/clean_jobs*.csv`。",
        "- 版本标识：`jobs_recent_1y_dedup.csv` 为唯一分析主表（3,803 行）；`jobs_recent_1y.csv` 是去重前全集，仅供对账。",
        "",
        "## 输出文件",
        "",
        "| 文件 | 行数 | 说明 |",
        "|---|---:|---|",
        f"| `jobs_recent_1y.csv` | {len(jobs)} | 一年内岗位全集，按 record_id 去重 |",
        f"| `jobs_recent_1y_dedup.csv` | {len(jobs_dedup)} | canonical 分析主表，business_key 去重（剔除 {len(jobs) - len(jobs_dedup)} 条疑似重复） |",
        f"| `history_recent_1y.csv` | {len(hist_recent)} | 历史数据严格保留 year>={HISTORY_CUTOFF_YEAR} |",
        f"| `history_full.csv` | {len(hist_full)} | 完整历史数据，供多年趋势参考 |",
        f"| `excluded_older_than_1y.csv` | {len(excluded)} | 因日期早于截止日剔除的记录清单 |",
        "| `recent_1y.db` | — | 上述 4 张表的 SQLite 版本 |",
        "",
        "## 岗位来源",
        "",
        "| source | 行数 |",
        "|---|---:|",
    ]
    for k, v in source_counts.most_common():
        lines.append(f"| `{k}` | {v} |")
    lines += ["", "| source_group | 行数 |", "|---|---:|"]
    for k, v in group_counts.most_common():
        lines.append(f"| `{k}` | {v} |")
    lines += ["", "## provenance 分级", "", "| provenance_level | 行数 | 含义 |", "|---|---:|---|"]
    meaning = {
        "live_capture": "本次爬虫实际采集，有请求日志佐证",
        "legacy_archive": "历史归档，原始请求证据缺失，不宣称可逐条回访",
        "curated_public_source": "带公开 URL 的历史数据转录",
    }
    for k, v in prov_counts.most_common():
        lines.append(f"| `{k}` | {v} | {meaning.get(k, '')} |")
    lines += [
        "",
        "## 新增/统一字段",
        "",
        "| 字段 | 说明 |",
        "|---|---|",
        "| `record_id` | 统一主键：`mohrss:<job_id>` / `shixiseng:<uuid>` |",
        "| `source` / `source_group` | 具体批次 / 数据源大类；分析时按 source_group 聚合 |",
        "| `salary_raw` / `salary_min` / `salary_max` / `salary_unit` | 原始薪资与解析值；单位可能是元/月或元/天 |",
        "| `education` / `experience` | 学历/经验；归档数据编码失效时统一“未标注” |",
        "| `skills` | 从描述抽取的技能标签（`|` 分隔），mohrss 修复后会抽取更完整 |",
        "| `publish_date` | 发布日期 `YYYY-MM-DD`；归档实习僧缺失，保持空字符串 |",
        "| `collected_at` | 采集时间，统一 `YYYY-MM-DD HH:MM:SS`（无 T/空格混用） |",
        "| `date_basis` | 一年内过滤采用哪个日期：publish_date 或 collected_at |",
        "| `publish_date_missing` | 1 = publish_date 缺失，按 fallback 规则以 collected_at 作为日期依据；0 = 有发布日期 |",
        "| `provenance_level` | live_capture / legacy_archive / curated_public_source |",
        "| `source_url_valid` | source_url 通过 http(s) 合法性检查为 1；legacy mohrss 为 0 |",
        "| `record_hash` | canonical raw 行 SHA256，可回查 raw 归档 |",
        "| `is_business_duplicate` | 统一 business_key 下是否重复；1 为被剔除的疑似重复 |",
        "",
        "## 口径（B-02/B-03 裁决，详见 docs/口径对齐与裁决记录.md）",
        "",
        "1. 时间：`collected_at` 全量统一为 `YYYY-MM-DD HH:MM:SS`，`publish_date` 为 `YYYY-MM-DD`；任何解析失败都会在 QC 报出。",
        f"2. publish_date 缺失 {missing_pub} 条（均为实习僧 2026W1 归档），不臆造发布日期；`publish_date_missing=1`，日期依据为 `collected_at`，`date_basis=collected_at`。",
        "3. 中国公共招聘网学历/经验编码大面积失效，不猜测映射；`education`/`experience` 统一“未标注”，原始编码保留。",
        "4. record_id 去重：同一 record_id 优先本次 2026-12 采集、其次字段更全、采集时间更新。",
        "5. business_key = source_group + NFKC/casefold 后去空白标点的岗位名 + 公司 + 去“市”后缀的城市；同一键保留日期更新、本次采集优先、字段更全的记录。旧口径 3,804 → 3,803，唯一新增剔除 `mohrss:81850947`。",
        "6. 历史数据 `history_recent_1y.csv` 按年份严格保留 2026；2025 及更早保留在 `history_full.csv`。",
        "7. 描述中的手机号、邮箱已脱敏；mohrss 归档文本污染已在 `raw_repaired` 层修复，processed 不再二次解码。",
        "8. 公共招聘网 `area_raw`/`area_county` 存在省级/区县混用，`city` 可能落到省级；`area_code` 已保留，城市总量加权见 `data/processed/city_total.csv` 与交接卡。",
        "",
        "## 剔除统计",
        "",
        f"- 超过一年或日期缺失剔除：{sum(1 for x in excluded if x['dataset']=='jobs')} 条（1 条 mohrss）。",
        f"- 历史数据剔除：{sum(1 for x in excluded if x['dataset']=='history')} 条（year < {HISTORY_CUTOFF_YEAR}，完整数据另存 `history_full.csv`）。",
        "- 从 raw 行数到 3,981 / 3,803 的完整守恒对账见 `docs/对账与去重口径.md` 与 `data/processed/reconciliation.json`。",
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

    moh, ex1 = load_mohrss()
    shx, ex2 = load_shixiseng_w1()
    ours, ex3 = load_our_jobs()
    excluded = ex1 + ex2 + ex3

    jobs = dedup_jobs(moh + shx + ours)
    jobs_dedup = [r for r in jobs if r["is_business_duplicate"] == 0]

    hist_full: list[dict[str, Any]] = []
    _, hrows = read_csv_any(RAW / "history_2026-12_raw.csv")
    for r in hrows:
        row = {k: (r.get(k, "") or "").strip() for k in HISTORY_FIELDS}
        row["source"] = r.get("source_label", r.get("source", ""))
        row["collected_at"] = r.get("crawled_at", row.get("collected_at", ""))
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
