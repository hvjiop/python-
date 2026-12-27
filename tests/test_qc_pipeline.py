"""B-01/B-02/B-03 产物级回归：跑离线 QC 与 raw manifest 校验并核对硬断言。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_qc_rules_all_pass_fatal_zero(monkeypatch):
    import qc
    monkeypatch.setattr(sys, "argv", ["qc.py"])
    qc.main()
    report = json.loads((ROOT / "data" / "processed" / "qc_report.json").read_text(encoding="utf-8"))
    assert report["overall"]["status"] == "PASS"
    assert report["overall"]["fatal"] == 0
    assert report["overall"]["failed_rules"] == []
    assert len(report["rules"]) >= 14
    assert all(r["status"] == "PASS" for r in report["rules"])


def test_qc_report_quantifies_encoding_time_salary_dedup():
    report = json.loads((ROOT / "data" / "processed" / "qc_report.json").read_text(encoding="utf-8"))
    assert report["inputs"]["full_rows"] == 3981
    assert report["inputs"]["dedup_rows"] == 3803
    assert report["encoding"]["raw_before_records"] == 43
    assert report["encoding"]["raw_before_tokens"] == 421
    assert report["encoding"]["processed_after_polluted_records"] == 0
    assert all(v == 0 for v in report["encoding"]["processed_after_hits"].values())
    assert all(v == 0 for v in report["encoding"]["raw_repaired_after_hits"].values())
    assert report["time"]["collected_at_total"] == 3803
    assert report["time"]["collected_at_invalid"] == 0
    assert report["time"]["collected_at_with_T"] == 0
    assert report["time"]["publish_date_missing"] == 785
    assert report["time"]["publish_date_missing_rate_pct"] == 20.64
    assert report["time"]["publish_date_flag_mismatch"] == 0
    assert report["time"]["date_basis_mismatch"] == 0
    assert report["salary"]["anomaly_records"] == 2
    assert report["salary"]["unparseable"] == 0
    assert {a["record_id"] for a in report["salary"]["anomalies"]} == {"shixiseng:inn_g0ncd8kviimv", "shixiseng:inn_nzs1jintkvdw"}
    assert report["dedup"]["removed"] == 178
    assert report["dedup"]["dedup_rows"] == 3803
    assert report["dedup"]["flags"] == {"0": 3803, "1": 178}
    assert report["url"]["legacy_missing"] == 1843
    assert report["url"]["live_missing"] == 0


def test_qc_issue_and_missing_files_traceable():
    import csv
    with (ROOT / "data" / "processed" / "qc_issues.csv").open(encoding="utf-8-sig", newline="") as f:
        issues = list(csv.DictReader(f))
    assert len({i["record_id"] for i in issues if i["severity"] == "warn"}) == 2
    assert all(i["record_id"] and i["action"] for i in issues)
    with (ROOT / "data" / "processed" / "qc_missing_values.csv").open(encoding="utf-8-sig", newline="") as f:
        missing = list(csv.DictReader(f))
    assert len(missing) > 0
    assert all(m["record_id"] and m["action"] for m in missing)


def test_raw_archive_verification_all_pass(monkeypatch):
    import verify_raw_archive
    monkeypatch.setattr(sys, "argv", ["verify_raw_archive.py"])
    verify_raw_archive.main()
    report = json.loads((ROOT / "report" / "verification" / "raw_archive_check.json").read_text(encoding="utf-8"))
    assert report["status"] == "PASS"
    assert report["fatal"] == 0
    assert report["checks_total"] >= 100


def test_reconciliation_conservation_and_city_total():
    import csv
    recon = json.loads((ROOT / "data" / "processed" / "reconciliation.json").read_text(encoding="utf-8"))
    assert recon["assertions"]["conservation_3803+324=4127"] is True
    funnel = {x["stage"]: x for x in recon["jobs_funnel"]}
    assert funnel["raw_archive_jobs"]["remaining"] == 4127
    assert funnel["business_key_duplicate"]["remaining"] == 3803
    assert funnel["business_key_duplicate"]["removed"] == 178
    with (ROOT / "data" / "processed" / "removed_records.csv").open(encoding="utf-8-sig", newline="") as f:
        removed = list(csv.DictReader(f))
    assert len(removed) == 324
    with (ROOT / "data" / "processed" / "city_total.csv").open(encoding="utf-8-sig", newline="") as f:
        cities = list(csv.DictReader(f))
    assert len(cities) == 36
    assert sum(1 for c in cities if c["availability"] == "available") == 33
    assert {c["city"] for c in cities if c["availability"] == "unavailable"} == {"济南", "贵阳", "西宁"}
    assert sum(int(c["total_jobs"]) for c in cities if c["total_jobs"]) == 22318
    assert sum(int(c["sampled_count"]) for c in cities) == 895
