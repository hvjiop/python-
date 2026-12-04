#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 CSV 落盘为 SQLite（任务 4 进阶方案）。"""
from __future__ import annotations

import csv
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
DB = DATA / "jobs.db"

TABLES = {
    "jobs": ("raw_jobs.csv", "job_id"),
    "history": ("raw_history.csv", None),
    "clean_jobs": ("clean_jobs.csv", "job_id"),
    "clean_history": ("clean_history.csv", None),
}


def load_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        rows = [{k: (v or "") for k, v in row.items() if k} for row in reader]
        return list(reader.fieldnames or []), rows


def main() -> None:
    con = sqlite3.connect(DB)
    cur = con.cursor()
    for table, (filename, pk) in TABLES.items():
        path = DATA / filename
        if not path.exists():
            print(f"skip {table}: {filename} not found")
            continue
        fields, rows = load_csv(path)
        if not fields:
            print(f"skip {table}: empty header")
            continue
        cur.execute(f'DROP TABLE IF EXISTS "{table}"')
        cols = []
        for f in fields:
            if f == pk:
                cols.append(f'"{f}" TEXT PRIMARY KEY')
            elif f in {"salary_min", "salary_max", "recruit_num", "apply_num", "competition_ratio", "year"}:
                cols.append(f'"{f}" REAL')
            else:
                cols.append(f'"{f}" TEXT')
        cur.execute(f'CREATE TABLE "{table}" ({", ".join(cols)})')
        placeholders = ",".join(["?"] * len(fields))
        cur.executemany(
            f'INSERT OR REPLACE INTO "{table}" ({",".join(chr(34)+f+chr(34) for f in fields)}) VALUES ({placeholders})',
            [[row.get(f, "") for f in fields] for row in rows],
        )
        cur.execute(f'CREATE INDEX IF NOT EXISTS "idx_{table}_year" ON "{table}" (year)'
                    if "year" in fields else f'SELECT 1')
        con.commit()
        print(f"{table}: {len(rows)} rows -> {DB}")
    con.close()


if __name__ == "__main__":
    main()
