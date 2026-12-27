#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 canonical processed CSV 落盘为 data/jobs.db（整改后只读 canonical 分析主表）。

旧版读取 data/clean_jobs*.csv 的 legacy 逻辑已废弃；本脚本等价于给
data/processed/recent_1y.db 再落一份根 data/jobs.db（工作副本，不进 Git）。
"""
from __future__ import annotations

from pathlib import Path

from organize_recent_data import HISTORY_FIELDS, JOB_FIELDS, write_sqlite
from src.pipeline.common import PROCESSED, read_csv

ROOT = Path(__file__).resolve().parent
DB = ROOT / "data" / "jobs.db"


def main() -> None:
    _, jobs = read_csv(PROCESSED / "jobs_recent_1y.csv")
    _, jobs_dedup = read_csv(PROCESSED / "jobs_recent_1y_dedup.csv")
    _, hist_recent = read_csv(PROCESSED / "history_recent_1y.csv")
    _, hist_full = read_csv(PROCESSED / "history_full.csv")
    write_sqlite(DB, jobs, jobs_dedup, hist_recent, hist_full)
    print(f"data/jobs.db <- jobs_recent_1y {len(jobs)}, jobs_recent_1y_dedup {len(jobs_dedup)}, "
          f"history_recent_1y {len(hist_recent)}, history_full {len(hist_full)}")


if __name__ == "__main__":
    main()
