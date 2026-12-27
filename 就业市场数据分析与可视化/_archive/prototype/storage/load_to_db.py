# -*- coding: utf-8 -*-
"""
数据入库脚本：JSON → SQLite

设计要点：
  1. raw 层存 payload 原始 JSON 全量，任何字段都不丢，可随时重建
  2. 结构化字段单独抽列，方便 SQL 直接查询
  3. 幂等：同一 job_id/uuid 重复入库不会产生重复行
  4. 每批数据带 batch 标识，支持第 2 周 / 第 4 周双期对比

用法：
    python load_to_db.py                 # 全部导入
    python load_to_db.py --batch 2026W1  # 指定批次
"""
import argparse
import json
import os
import re
import sqlite3
import sys
from datetime import datetime

sys.stdout.reconfigure(encoding="utf-8")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(ROOT, "data", "employment.db")
SCHEMA = os.path.join(ROOT, "storage", "schema.sql")


def get_conn():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_schema(conn):
    with open(SCHEMA, encoding="utf-8") as f:
        conn.executescript(f.read())
    conn.commit()


def parse_day_salary(s):
    """'200/天' → (200,200)；'120-150/天' → (120,150)；'薪资面议' → (None,None)"""
    if not s:
        return None, None
    s = str(s).replace(" ", "")
    m = re.search(r"(\d+)\s*-\s*(\d+)", s)
    if m:
        return float(m.group(1)), float(m.group(2))
    m = re.search(r"(\d+)", s)
    if m:
        v = float(m.group(1))
        return v, v
    return None, None


def load_mohrss(conn, path, batch):
    """导入公共招聘网数据。"""
    rows = json.load(open(path, encoding="utf-8"))
    now = datetime.now().isoformat(timespec="seconds")

    payload = []
    for r in rows:
        try:
            headcount = int(r.get("acb222") or 0)
        except (TypeError, ValueError):
            headcount = 0
        payload.append((
            r.get("acb200"),
            r.get("aab004"),
            r.get("aca112"),
            r.get("aca111_"),
            r.get("acb241"),
            r.get("acb242"),
            str(r.get("acb228")) if r.get("acb228") is not None else None,
            str(r.get("acb239")) if r.get("acb239") is not None else None,
            r.get("aac014"),
            str(r.get("aac011")) if r.get("aac011") is not None else None,
            str(r.get("aab301")) if r.get("aab301") is not None else None,
            r.get("aab302"),
            r.get("area_"),
            r.get("acb202"),
            r.get("acb22a"),
            headcount,
            r.get("s_aae395"),
            r.get("_query_city"),
            r.get("_query_code"),
            batch,
            json.dumps(r, ensure_ascii=False),
            now,
        ))

    before = conn.total_changes
    conn.executemany("""
        INSERT OR REPLACE INTO raw_mohrss (
            job_id, company, job_title, job_category, salary_lo, salary_hi,
            edu_code, exp_code, emp_type, industry_code, area_code, area_county,
            area_raw, addr_raw, desc_raw, headcount, publish_date,
            query_city, query_code, batch, payload, loaded_at
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, payload)
    conn.commit()
    return len(payload)


def load_shixiseng(conn, path, batch):
    """导入实习僧数据。"""
    rows = json.load(open(path, encoding="utf-8"))
    now = datetime.now().isoformat(timespec="seconds")

    payload = []
    for r in rows:
        lo, hi = parse_day_salary(r.get("salary_raw"))
        payload.append((
            r.get("uuid"),
            r.get("job_name"),
            r.get("salary_raw"),
            lo, hi,
            r.get("city"),
            r.get("education"),
            r.get("week_days"),
            r.get("intern_period"),
            r.get("company"),
            r.get("description"),
            batch,
            json.dumps(r, ensure_ascii=False),
            now,
        ))

    conn.executemany("""
        INSERT OR REPLACE INTO raw_shixiseng (
            uuid, job_name, salary_raw, salary_lo, salary_hi, city, education,
            week_days, intern_period, company, description, batch, payload, loaded_at
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, payload)
    conn.commit()
    return len(payload)


def load_city_total(conn, path, batch):
    """导入城市真实在册岗位数。"""
    import pandas as pd  # 仅用于读取 json，保持依赖一致
    data = json.load(open(path, encoding="utf-8"))
    now = datetime.now().isoformat(timespec="seconds")
    payload = [(k, None, int(v or 0), batch, now) for k, v in data.items()]
    conn.executemany("""
        INSERT OR REPLACE INTO city_total (city_name, area_code, total_jobs, batch, captured_at)
        VALUES (?,?,?,?,?)
    """, payload)
    conn.commit()
    return len(payload)


def report(conn):
    print("\n" + "=" * 64)
    print("数据库落盘结果")
    print("=" * 64)
    print(f"数据库文件: {DB_PATH}")
    print(f"大小: {os.path.getsize(DB_PATH) / 1024 / 1024:.2f} MB\n")

    for tbl, key in [("raw_mohrss", "job_id"), ("raw_shixiseng", "uuid"),
                     ("city_total", "city_name")]:
        n = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
        nb = conn.execute(f"SELECT COUNT(DISTINCT batch) FROM {tbl}").fetchone()[0]
        print(f"  {tbl:22s} {n:6d} 行   批次 {nb}")

    print("\n  批次明细:")
    for tbl, key in [("raw_mohrss", "job_id"), ("raw_shixiseng", "uuid")]:
        for b, n in conn.execute(f"SELECT batch, COUNT(*) FROM {tbl} GROUP BY batch"):
            print(f"    {tbl:18s} {b:10s} {n:5d} 行")

    print("\n  数据完整性抽查（主源）:")
    q = """SELECT
             COUNT(*) AS total,
             SUM(salary_lo > 0 AND salary_hi >= salary_lo) AS salary_ok,
             SUM(area_code IS NOT NULL AND LENGTH(area_code) = 6) AS area_ok,
             SUM(payload IS NOT NULL) AS payload_ok
           FROM raw_mohrss"""
    t, s, a, p = conn.execute(q).fetchone()
    print(f"    总行数 {t}  |  薪资有效 {s} ({100*s/t:.1f}%)  |  "
          f"地区编码合规 {a} ({100*a/t:.1f}%)  |  原始留档 {p} ({100*p/t:.1f}%)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", default=None, help="批次标识，默认用时间")
    ap.add_argument("--reinit", action="store_true", help="重建表结构（会清空）")
    args = ap.parse_args()

    batch = args.batch or datetime.now().strftime("%Y%m%d_%H%M%S")
    conn = get_conn()

    # 自动建表：表不存在时无条件初始化，避免依赖 --reinit 忘记传
    exists = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='raw_mohrss'"
    ).fetchone()
    if args.reinit or not exists:
        init_schema(conn)
        print(f"[init] 表结构已{'重建' if args.reinit else '初始化'}")

    raw = os.path.join(ROOT, "data", "raw")
    n1 = n2 = n3 = 0

    p = os.path.join(raw, "mohrss_2026W1.json")
    if os.path.exists(p):
        n1 = load_mohrss(conn, p, "2026W1")
        print(f"[mohrss 默认翻页] 导入 {n1} 行")

    p = os.path.join(raw, "mohrss_stratified.json")
    if os.path.exists(p):
        n1b = load_mohrss(conn, p, "2026W1_strat")
        print(f"[mohrss 分层采样] 导入 {n1b} 行")

    p = os.path.join(raw, "shixiseng_2026W1.json")
    if os.path.exists(p):
        n2 = load_shixiseng(conn, p, "2026W1")
        print(f"[shixiseng] 导入 {n2} 行")

    p = os.path.join(raw, "mohrss_stratified.json.city_total.json")
    if os.path.exists(p):
        n3 = load_city_total(conn, p, "2026W1")
        print(f"[city_total] 导入 {n3} 行")

    report(conn)
    conn.close()


if __name__ == "__main__":
    main()
