#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""校验 data/raw 与 data/raw_repaired：manifest 哈希、行数、信封字段、record_hash、config 一致性。

输出 report/verification/raw_archive_check.json；退出码 0=全部 PASS，1=存在 FAIL。
"""
from __future__ import annotations

import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

from src.pipeline.common import (
    DATE_RE, DT_FORMAT, ENVELOPE_FIELDS, MANIFEST_SCHEMA_VERSION, RAW, RAW_FILES,
    RAW_REPAIRED, RAW_SCHEMA_VERSION, REPORTS, ROOT, VALID_PROVENANCE, load_config,
    read_csv, record_hash, sha256_file, valid_url,
)

CHECKS: list[dict[str, Any]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    CHECKS.append({"name": name, "ok": bool(ok), "detail": detail})


def main() -> None:
    cfg = load_config()
    raw_master = json.loads((RAW / "MANIFEST.json").read_text(encoding="utf-8"))
    check("manifest schema version", raw_master.get("manifest_schema_version") == MANIFEST_SCHEMA_VERSION, str(raw_master.get("manifest_schema_version")))
    check("config sha matches master", raw_master.get("config_sha256") == sha256_file(ROOT / "crawl_config.json"), raw_master.get("config_version", ""))

    # 1) 逐文件 manifest ↔ 实际文件
    all_source_pairs: Counter[tuple[str, str]] = Counter()
    job_source_pairs: Counter[tuple[str, str]] = Counter()
    for entry in raw_master["raw_files"]:
        mpath = ROOT / entry["manifest"]
        check(f"manifest exists: {entry['file']}", mpath.exists(), entry["manifest"])
        if not mpath.exists():
            continue
        m = json.loads(mpath.read_text(encoding="utf-8"))
        fpath = ROOT / m["path"]
        check(f"sha256 {entry['file']}", fpath.exists() and sha256_file(fpath) == m["sha256"], m["sha256"][:16])
        check(f"bytes {entry['file']}", fpath.exists() and fpath.stat().st_size == m["bytes"], str(m.get("bytes")))
        check(f"encoding utf-8-sig {entry['file']}", m.get("encoding") == "utf-8-sig", m.get("encoding", ""))
        check(f"config sha {entry['file']}", m.get("config_sha256") == sha256_file(ROOT / "crawl_config.json"), "")
        fields, rows = read_csv(fpath)
        check(f"record_count {entry['file']}", len(rows) == m["record_count"], f"{len(rows)} vs {m['record_count']}")
        check(f"manifest list sha {entry['file']}", m["sha256"] == entry["sha256"], "")
        if m["file"] == "raw_data.csv":
            continue
        # 必填信封
        env_ok = all(f in fields for f in ENVELOPE_FIELDS)
        check(f"envelope columns {entry['file']}", env_ok, ",".join(ENVELOPE_FIELDS))
        if not env_ok:
            continue
        bad_env = [r.get("record_id", "") for r in rows if not all(str(r.get(k, "")).strip() for k in
                   ("record_id", "source", "crawl_batch", "provenance_level", "crawled_at", "crawled_at_origin", "record_hash", "schema_version"))]
        check(f"envelope non-empty {entry['file']}", not bad_env, f"bad={len(bad_env)}")
        bad_time = [r.get("record_id", "") for r in rows if not __import__("re").fullmatch(r"20\d{2}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", r.get("crawled_at", ""))]
        check(f"crawled_at format {entry['file']}", not bad_time, f"bad={len(bad_time)}")
        check(f"provenance levels {entry['file']}", all(r.get("provenance_level") in VALID_PROVENANCE for r in rows), "")
        check(f"schema version {entry['file']}", all(r.get("schema_version") == RAW_SCHEMA_VERSION for r in rows), RAW_SCHEMA_VERSION)
        ids = [r["record_id"] for r in rows]
        check(f"record_id unique in source file {entry['file']}", len(ids) == len(set(ids)), f"{len(ids)} vs {len(set(ids))}")
        prov_counts = dict(Counter(r["provenance_level"] for r in rows))
        check(f"provenance counts {entry['file']}", prov_counts == m["provenance_counts"], str(prov_counts))
        # record_hash 独立复算
        spec = m["record_hash_spec"]
        hf = spec["fields"]
        bad_hash = [r["record_id"] for r in rows if record_hash(r, hf) != r["record_hash"]]
        check(f"record_hash recompute {entry['file']}", not bad_hash, f"bad={len(bad_hash)}")
        for r in rows:
            all_source_pairs[(r["record_id"], r["record_hash"])] += 1
            if m["source"] != "history":
                job_source_pairs[(r["record_id"], r["record_hash"])] += 1
        # URL
        nonempty = sum(1 for r in rows if r.get("source_url"))
        valid = sum(1 for r in rows if valid_url(r.get("source_url")))
        cov = m.get("source_url_coverage", {})
        check(f"source_url counts {entry['file']}", cov.get("nonempty") == nonempty and cov.get("valid") == valid, f"nonempty={nonempty} valid={valid}")
        missing = [r for r in rows if not r.get("source_url")]
        check(f"missing URL only legacy {entry['file']}", all(r["provenance_level"] == "legacy_archive" for r in missing), f"missing={len(missing)}")
        if m["provenance_primary"] == "live_capture":
            check(f"live_capture URL 100% valid {entry['file']}", nonempty == len(rows) and valid == len(rows), f"{valid}/{len(rows)}")

    # 2) merged raw_data
    _, merged = read_csv(RAW / "raw_data.csv")
    mm = json.loads((RAW / "raw_data.manifest.json").read_text(encoding="utf-8"))
    check("merged record_count", len(merged) == mm["record_count"] == sum(v for k, v in mm["source_counts"].items()), f"{len(merged)}")
    merged_pairs = Counter((r["record_id"], r["record_hash"]) for r in merged)
    check("merged hashes == union of job source canonical files", merged_pairs == job_source_pairs, f"merged={sum(merged_pairs.values())} source={sum(job_source_pairs.values())}")
    check("merged field record_hash nonempty", all(r.get("record_hash") for r in merged), "")
    check("merged crawl_batch nonempty", all(r.get("crawl_batch") for r in merged), "")
    check("merged record_id nonempty", all(r.get("record_id") for r in merged), "")
    check("merged provenance counts", dict(Counter(r["provenance_level"] for r in merged)) == mm["provenance_counts"], str(mm["provenance_counts"]))
    # 合并视图允许同 record_id 跨批重复，但每批必须能回溯；对账见 reconciliation
    check("merged record_type=job", all(r.get("record_type") == "job" for r in merged), "")

    # 3) repaired layer
    rm = json.loads((RAW_REPAIRED / "MANIFEST.json").read_text(encoding="utf-8"))
    raw_by_key: dict[tuple[str, str], dict[str, str]] = {}
    for k, meta in RAW_FILES.items():
        _, rr = read_csv(RAW / meta["file"])
        for r in rr:
            raw_by_key[(meta["file"], r["record_id"])] = r
    for fm in rm["files"]:
        fpath = ROOT / fm["path"]
        check(f"repaired sha {fm['file']}", fpath.exists() and sha256_file(fpath) == fm["sha256"], fm["sha256"][:16])
        _, rr = read_csv(fpath)
        check(f"repaired rows {fm['file']}", len(rr) == fm["record_count"], str(len(rr)))
        spec = fm["record_hash_spec"]
        check(f"repaired record_hash recompute {fm['file']}", all(record_hash(r, spec["fields"]) == r["record_hash"] for r in rr), "")
        src = raw_by_key
        bad_link = []
        changed = 0
        for r in rr:
            orig = src.get((fm["source_file"], r["record_id"]))
            if not orig or orig["record_hash"] != r["source_record_hash"]:
                bad_link.append(r["record_id"])
            if r["repair_status"] == "repaired":
                changed += 1
            if r["repair_status"] == "unchanged" and r["record_hash"] != r["source_record_hash"]:
                bad_link.append(r["record_id"])
        check(f"repaired links source raw {fm['file']}", not bad_link, f"bad={len(bad_link)}")
        check(f"repaired counts {fm['file']}", changed == fm["records_repaired"], f"{changed} vs {fm['records_repaired']}")
        # residual scan across every text field
        from src.pipeline.qc_rules import residual_corruption
        bad_res = []
        for r in rr:
            for f in ["company", "job_title", "job_category", "area_county", "area_raw", "addr_raw", "desc_raw"]:
                if any(residual_corruption(r.get(f, "")).values()):
                    bad_res.append(r["record_id"])
        check(f"repaired residual zero {fm['file']}", not bad_res, f"hits={len(bad_res)}")
    # 4) raw itself still polluted? yes expected, repairs separate (audit trail)
    from src.pipeline.qc_rules import residual_corruption
    raw_polluted = 0
    for k in ["mohrss_2026W1", "mohrss_2026W1_strat"]:
        _, rr = read_csv(RAW / RAW_FILES[k]["file"])
        raw_polluted += sum(1 for r in rr if any(v for kk, v in residual_corruption(r.get("desc_raw", "")).items() if kk in ("hex_escape", "named_entity_residue")))
    check("raw stays untouched (still contains original pollution)", raw_polluted == 43, f"raw polluted records={raw_polluted}")

    fatal = [c for c in CHECKS if not c["ok"]]
    out = {
        "generated_at": datetime.now().strftime(DT_FORMAT), "script": "verify_raw_archive.py",
        "status": "PASS" if not fatal else "FAIL", "checks_total": len(CHECKS), "fatal": len(fatal),
        "checks": CHECKS,
    }
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "raw_archive_check.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"status={out['status']} checks={len(CHECKS)} fatal={len(fatal)}")
    for c in CHECKS:
        if not c["ok"]:
            print("FAIL", c["name"], "::", c["detail"])
    print("report ->", REPORTS / "raw_archive_check.json")
    if fatal:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
