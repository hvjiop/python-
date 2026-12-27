#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""verify_data_integrity.py — 整改后 canonical 数据完整性/一致性校验 + MANIFEST。

检查 canonical processed / SQLite / Excel / formatted CSV / 对账 / QC 状态；输出：
  data/processed/MANIFEST.json
  docs/data_integrity_report.md
退出码：core fatal=0 -> 0，否则 1。
"""
from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from src.pipeline.common import PROCESSED, ROOT, read_csv, sha256_file

FMT = PROCESSED / "formatted"
DOCS = ROOT / "docs"
CUTOFF = "2025-12-04"
TODAY = date.today().isoformat()
CHECKS: list[dict[str, Any]] = []


def check(name: str, ok: bool, detail: str, severity: str = "fatal") -> None:
    CHECKS.append({"name": name, "ok": bool(ok), "detail": detail, "severity": severity})


def num(v: Any) -> float | None:
    try:
        s = str(v).replace(",", "").strip()
        return float(s) if s else None
    except ValueError:
        return None


def money_fields(rows: list[dict[str, str]]) -> tuple[list[str], list[str]]:
    order_bad, range_bad = [], []
    for r in rows:
        lo, hi = num(r.get("salary_min")), num(r.get("salary_max"))
        if lo is not None and hi is not None and lo > hi:
            order_bad.append(r["record_id"])
        if lo is None:
            continue
        fac = {"元/天": 21.75, "元/月": 1.0, "K/月": 1000.0}.get(r.get("salary_unit", ""))
        if fac is None:
            range_bad.append(r["record_id"])
            continue
        mlo, mhi = lo * fac, (hi if hi is not None else lo) * fac
        if mlo < 1000 or mhi > 100000:
            range_bad.append(r["record_id"])
    return order_bad, range_bad


def main() -> None:
    fields, jobs = read_csv(PROCESSED / "jobs_recent_1y.csv")
    _, jobs_dedup = read_csv(PROCESSED / "jobs_recent_1y_dedup.csv")
    _, hist_recent = read_csv(PROCESSED / "history_recent_1y.csv")
    _, hist_full = read_csv(PROCESSED / "history_full.csv")
    _, excluded = read_csv(PROCESSED / "excluded_older_than_1y.csv")
    _, removed = read_csv(PROCESSED / "removed_records.csv")
    _, fmt_jobs = read_csv(FMT / "jobs_recent_1y_formatted.csv")
    _, fmt_jobs_dedup = read_csv(FMT / "jobs_recent_1y_dedup_formatted.csv")
    _, fmt_hist = read_csv(FMT / "history_recent_1y_formatted.csv")
    qc_report = json.loads((PROCESSED / "qc_report.json").read_text(encoding="utf-8"))
    recon = json.loads((PROCESSED / "reconciliation.json").read_text(encoding="utf-8"))

    # 1) 行数对账
    check("jobs_recent rows = 3981", len(jobs) == 3981, f"actual={len(jobs)}")
    check("jobs_dedup rows = 3803", len(jobs_dedup) == 3803, f"actual={len(jobs_dedup)}")
    check("business duplicate diff = 178", len(jobs) - len(jobs_dedup) == 178, f"actual={len(jobs) - len(jobs_dedup)}")
    check("history_recent rows = 18", len(hist_recent) == 18, f"actual={len(hist_recent)}")
    check("history_full rows = 54", len(hist_full) == 54, f"actual={len(hist_full)}")
    check("history recent + excluded = full", len(hist_recent) + sum(1 for r in excluded if r["dataset"] == "history") == len(hist_full), f"{len(hist_recent)} + {sum(1 for r in excluded if r['dataset'] == 'history')} vs {len(hist_full)}")
    check("excluded total = 37", len(excluded) == 37, f"actual={len(excluded)}")
    check("excluded jobs = 1", sum(1 for r in excluded if r["dataset"] == "jobs") == 1, f"actual={sum(1 for r in excluded if r['dataset'] == 'jobs')}")
    check("removed_records = 324 (4127 - 3803)", len(removed) == 324, f"actual={len(removed)}")
    check("reconciliation assertions true", all(v is True for k, v in recon["assertions"].items() if isinstance(v, bool)), str({k: v for k, v in recon["assertions"].items() if isinstance(v, bool)}))

    # 2) 主键/去重
    ids = [r["record_id"] for r in jobs]
    ded_ids = [r["record_id"] for r in jobs_dedup]
    check("jobs record_id unique", len(ids) == len(set(ids)), f"rows={len(ids)} unique={len(set(ids))}")
    check("dedup record_id unique", len(ded_ids) == len(set(ded_ids)), f"rows={len(ded_ids)} unique={len(set(ded_ids))}")
    check("dedup == full non-duplicates", set(ded_ids) == {r["record_id"] for r in jobs if r["is_business_duplicate"] == "0"}, "set equal")
    check("dedup has no business duplicates", all(r.get("is_business_duplicate") == "0" for r in jobs_dedup), "")
    check("all duplicate flags in 0/1", {r.get("is_business_duplicate") for r in jobs} <= {"0", "1"}, "")
    check("duplicate flags count = 178", sum(1 for r in jobs if r["is_business_duplicate"] == "1") == 178, "")

    # 3) canonical 新字段
    fields_need = ["provenance_level", "source_url_valid", "publish_date_missing", "record_hash", "collected_at", "date_basis"]
    check("new canonical fields exist", all(f in fields for f in fields_need), ",".join(fields_need))
    check("record_hash 64-hex all", all(re.fullmatch(r"[0-9a-f]{64}", r["record_hash"]) for r in jobs), "")
    check("provenance_level known", all(r["provenance_level"] in {"live_capture", "legacy_archive", "curated_public_source"} for r in jobs), str(dict(Counter(r["provenance_level"] for r in jobs))))
    check("collected_at format unified no T", all(re.fullmatch(r"20\d{2}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", r["collected_at"]) for r in jobs), "")
    miss_pub = sum(1 for r in jobs if not r["publish_date"])
    miss_flag = sum(1 for r in jobs if r["publish_date_missing"] == "1")
    check("publish_date missing == flag1", miss_pub == miss_flag == 814, f"missing={miss_pub}, flag={miss_flag}")
    check("fallback date_basis consistent", all((r["publish_date_missing"] == "1") == (r["date_basis"] == "collected_at") for r in jobs), "")
    check("live_capture source_url 100% valid", all(r["source_url_valid"] == "1" for r in jobs if r["provenance_level"] == "live_capture"), "")
    check("legacy missing URL explicit", all(r["provenance_level"] == "legacy_archive" and r["source_url_valid"] == "0" for r in jobs if r["source_group"] == "mohrss"), "mohrss 1967 full")

    # 4) 字段完整性
    track = ["job_title", "company", "city", "salary_raw", "education", "experience", "collected_at", "publish_date", "industry", "skills", "record_hash"]
    field_rows = []
    for f in track:
        nonempty = sum(1 for r in jobs if str(r.get(f, "")).strip())
        field_rows.append((f, nonempty, len(jobs) - nonempty, round(nonempty / len(jobs) * 100, 2)))
    core = ["job_title", "company", "city", "salary_raw", "education", "experience", "collected_at", "record_id", "provenance_level", "record_hash"]
    check("core fields 100% non-empty", all(sum(1 for r in jobs if str(r.get(f, "")).strip()) == len(jobs) for f in core), ",".join(core))

    # 5) 日期
    eff = [(r.get("publish_date") or r.get("collected_at") or "")[:10] for r in jobs]
    bad_dates = [d for d in eff if not re.fullmatch(r"20\d{2}-\d{2}-\d{2}", d)]
    old_dates = [d for d in eff if d and d < CUTOFF]
    future = [d for d in eff if d and d > TODAY]
    check("all jobs have effective date", not bad_dates, f"bad={len(bad_dates)}")
    check("all jobs within one year cutoff", not old_dates, f"old={len(old_dates)}")
    check("no future jobs", not future, f"future={len(future)} today={TODAY}")

    # 6) 薪资异常（保留并标记）
    order_bad, range_bad = money_fields(jobs)
    check("salary anomalies documented (2 known)", len(order_bad) == 1 and len(range_bad) == 1, f"min>max={order_bad}; out_of_range={range_bad}", severity="warn")
    check("dedup retains 2 salary anomalies", len(money_fields(jobs_dedup)[0]) == 1 and len(money_fields(jobs_dedup)[1]) == 1, "")
    check("qc overall PASS fatal=0", qc_report["overall"]["status"] == "PASS" and qc_report["overall"]["fatal"] == 0, str(qc_report["overall"]))

    # 7) 历史竞争比
    ratio_bad = []
    for r in hist_full:
        rec, app, ratio = num(r.get("recruit_num")), num(r.get("apply_num")), num(r.get("competition_ratio"))
        if rec and app and ratio and abs(app / rec - ratio) > max(0.1, ratio * 0.02):
            ratio_bad.append(r.get("job_or_school", ""))
    check("history ratio consistent", not ratio_bad, f"mismatch={len(ratio_bad)}")

    # 8) PII
    pii = [r["record_id"] for r in jobs if re.search(r"1[3-9]\d{9}|[\w.+-]+@[\w.-]+\.\w+", r.get("description", ""))]
    check("no phone/email in processed descriptions", not pii, f"pii={len(pii)}")
    from src.pipeline.qc_rules import residual_corruption
    polluted = [r["record_id"] for r in jobs if any(v for v in residual_corruption(r.get("description", "")).values())]
    check("no encoding residue in processed descriptions", not polluted, f"polluted={len(polluted)}")

    # 9) 跨文件行数
    check("formatted jobs rows match", len(fmt_jobs) == len(jobs), f"{len(fmt_jobs)} vs {len(jobs)}")
    check("formatted dedup rows match", len(fmt_jobs_dedup) == len(jobs_dedup), f"{len(fmt_jobs_dedup)} vs {len(jobs_dedup)}")
    check("formatted history rows match", len(fmt_hist) == len(hist_recent), f"{len(fmt_hist)} vs {len(hist_recent)}")
    for dbpath in [PROCESSED / "recent_1y.db", ROOT / "data" / "jobs.db"]:
        con = sqlite3.connect(dbpath)
        cur = con.cursor()
        counts = {t: cur.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in ["jobs_recent_1y", "jobs_recent_1y_dedup", "history_recent_1y", "history_full"]}
        con.close()
        check(f"sqlite counts match {dbpath.name}", counts == {"jobs_recent_1y": len(jobs), "jobs_recent_1y_dedup": len(jobs_dedup), "history_recent_1y": len(hist_recent), "history_full": len(hist_full)}, json.dumps(counts))
    wb = load_workbook(FMT / "近一年就业数据整理表.xlsx", read_only=True)
    excel_counts = {"岗位明细": wb["岗位明细"].max_row - 1, "岗位去重": wb["岗位去重"].max_row - 1,
                    "历史近一年": wb["历史近一年"].max_row - 1, "历史完整": wb["历史完整"].max_row - 1,
                    "剔除记录": wb["剔除记录"].max_row - 1}
    wb.close()
    check("excel row counts match", excel_counts == {"岗位明细": len(jobs), "岗位去重": len(jobs_dedup), "历史近一年": len(hist_recent), "历史完整": len(hist_full), "剔除记录": len(excluded)}, json.dumps(excel_counts, ensure_ascii=False))

    # 10) SHA256 manifest
    tracked = [PROCESSED / x for x in ["jobs_recent_1y.csv", "jobs_recent_1y_dedup.csv", "history_recent_1y.csv", "history_full.csv",
                                        "excluded_older_than_1y.csv", "removed_records.csv", "dedup_removed.csv", "dedup_exceptions.csv",
                                        "city_total.csv", "reconciliation.json", "qc_report.json", "recent_1y.db"]] + [
        FMT / "jobs_recent_1y_formatted.csv", FMT / "jobs_recent_1y_dedup_formatted.csv", FMT / "history_recent_1y_formatted.csv",
        FMT / "近一年就业数据整理表.xlsx"]
    manifest_files = {}
    for p in tracked:
        manifest_files[str(p.relative_to(ROOT)).replace("\\", "/")] = {"bytes": p.stat().st_size, "sha256": sha256_file(p)}
    manifest = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "script": "verify_data_integrity.py",
        "cutoff": CUTOFF, "jobs_recent_1y": len(jobs), "jobs_recent_1y_dedup": len(jobs_dedup),
        "history_recent_1y": len(hist_recent), "history_full": len(hist_full), "excluded": len(excluded),
        "removed_records": len(removed), "source_counts": dict(Counter(r.get("source", "") for r in jobs)),
        "source_counts_dedup": dict(Counter(r.get("source", "") for r in jobs_dedup)),
        "field_completeness": {f: {"nonempty": n, "missing": m, "rate": rate} for f, n, m, rate in field_rows},
        "excel_counts": excel_counts, "files": manifest_files,
    }
    (PROCESSED / "MANIFEST.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 11) 报告
    fatal = [c for c in CHECKS if not c["ok"] and c["severity"] == "fatal"]
    status = "通过" if not fatal else "失败"
    lines = [
        "# 数据完整性校验报告（整改后）", "",
        f"- 校验时间：{manifest['generated_at']}；脚本：`verify_data_integrity.py`。",
        f"- 结论：**{status}**（fatal={len(fatal)}，检查 {len(CHECKS)} 项）。",
        f"- 截止日：{CUTOFF}；canonical 主表：`jobs_recent_1y_dedup.csv` 3,803 行；全量：`jobs_recent_1y.csv` 3,981 行。", "",
        "## 1. 总量对账", "",
        "| 环节 | 行数 | 说明 |", "|---|---:|---|",
        "| canonical raw 岗位 | 4,127 | W1 实习僧 832 + W2 1,200 + mohrss W1 1,200 + 分层 895 |",
        "| raw 归档 fatal（salary_hi=0） | −46 | 保留 raw，不进 processed |",
        "| mohrss 跨批同 job_id | −81 | 保留 crawled_at 较新的 strat 版 |",
        "| 早于截止日 | −1 | mohrss:73445070 |",
        "| 实习僧 W1/W2 record_id 重叠 | −18 | 保留 W2 本次 |",
        "| 一年内全集 jobs_recent_1y | 3,981 | 3981=4127−46−81−1−18 |",
        "| 业务键去重 | −178 | 140 组；唯一新剔除 mohrss:81850947 |",
        "| canonical 分析主表 jobs_recent_1y_dedup | 3,803 | 3,803 + 324 = 4,127；3,981 − 178 = 3,803 |",
        "| 历史 raw | 54 | history_recent_1y 18 + excluded history 36 |", "",
        "## 2. 字段完整性（jobs_recent_1y 3,981 行）", "",
        "| 字段 | 非空 | 缺失 | 完整率 |", "|---|---:|---:|---:|",
    ]
    for f, n, m, rate in field_rows:
        lines.append(f"| `{f}` | {n} | {m} | {rate}% |")
    lines += [
        "", "说明：publish_date 缺失 814 条为实习僧 2026W1 归档，processed 已用 collected_at 作为 date_basis 并标 publish_date_missing=1；industry/skills 等空值表示源未提供/未命中，不猜填。",
        "collected_at 全量统一 `YYYY-MM-DD HH:MM:SS`；业务去重去重后 publish_date 缺失 785（20.64%）。", "",
        "## 3. 逐项检查", "", "| 检查项 | 结果 | 详情 |", "|---|---|---|",
    ]
    for c in CHECKS:
        mark = "✅ PASS" if c["ok"] else ("⚠️ WARN" if c["severity"] == "warn" else "❌ FAIL")
        lines.append(f"| {c['name']} | {mark} | {str(c['detail']).replace('|', '/')} |")
    lines += [
        "", "## 4. 已知异常", "",
        f"- 薪资下限 > 上限：1 条，`{order_bad[0] if order_bad else ''}`（salary_raw `100-0/天`，月薪估算下限 2,175 元、上限 0 元）。",
        f"- 月薪估算超出 1K–100K：1 条，`{range_bad[0] if range_bad else ''}`（salary_raw `5-10/天`，月薪估算 108.75–217.5 元）。",
        "- 两条均保留在全集与去重主表，`is_business_duplicate` 不受影响；不静默删除/改写，统计与绘图时按 record_id 单独排除或说明。",
        "- mohrss 1,843 条缺 source_url 属 legacy_archive 显式限制；实习僧 W1 785 条缺 publish_date 已 fallback 并标记；均不伪造。", "",
        "## 5. 文件清单（SHA256）", "", "| 文件 | 字节 | SHA256 |", "|---|---:|---|",
    ]
    for path, meta in manifest_files.items():
        lines.append(f"| `{path}` | {meta['bytes']:,} | `{meta['sha256'][:16]}…` |")
    lines += ["", "完整 SHA256 见 `data/processed/MANIFEST.json`。", "", "## 6. 更多证据", "",
              "- raw → processed 守恒：`data/processed/reconciliation.json`、`removed_records.csv`、`dedup_removed.csv`、`dedup_exceptions.csv`",
              "- 质量规则：`data/processed/qc_report.json`、`docs/数据质量报告.md`；raw 校验：`report/verification/raw_archive_check.json`；证据链：`report/verification/evidence_check.json`。", ""]
    (DOCS / "data_integrity_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"status={status} fatal={len(fatal)} checks={len(CHECKS)}")
    for c in CHECKS:
        print(("PASS " if c["ok"] else ("WARN " if c["severity"] == "warn" else "FAIL ")) + c["name"] + " :: " + str(c["detail"])[:200])
    print("manifest ->", PROCESSED / "MANIFEST.json")
    print("report   ->", DOCS / "data_integrity_report.md")
    if fatal:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
