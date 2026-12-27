#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B-01｜校验日志/截屏证据链：真实日志字段、哈希、≥10 张可打开 PNG、文件名↔record_id 匹配。"""
from __future__ import annotations

import json
from collections import Counter
from datetime import datetime
from pathlib import Path

from PIL import Image

from src.pipeline.common import (
    DT_FORMAT, EVIDENCE, RAW, REPORTS, ROOT, SHOTS, read_csv, sha256_file,
)

CHECKS: list[dict] = []


def ck(name: str, ok: bool, detail: str = "") -> None:
    CHECKS.append({"name": name, "ok": bool(ok), "detail": detail})


def main() -> None:
    em = json.loads((EVIDENCE / "MANIFEST.json").read_text(encoding="utf-8"))
    raw_copy = ROOT / em["raw_copy"]["file"]
    norm = ROOT / em["normalized"]["file"]
    ck("raw request log copy sha", sha256_file(raw_copy) == em["raw_copy"]["sha256"], em["raw_copy"]["sha256"][:16])
    ck("raw request log copy bytes", raw_copy.stat().st_size == em["raw_copy"]["bytes"], str(raw_copy.stat().st_size))
    ck("normalized log sha", sha256_file(norm) == em["normalized"]["sha256"], em["normalized"]["sha256"][:16])
    rows = [json.loads(l) for l in norm.read_text(encoding="utf-8").splitlines() if l.strip()]
    ck("normalized rows count", len(rows) == em["normalized"]["rows"] == 1851, str(len(rows)))
    required = set(em["normalized"]["required_fields"])
    bad = [i for i, r in enumerate(rows) if not required.issubset(r.keys())]
    ck("required fields present all rows", not bad, f"bad={len(bad)}")
    ck("timestamp/url/status present", all(r.get("timestamp") and r.get("url") and "status" in r and r.get("elapsed") is not None and r.get("interval_s") is not None for r in rows), "")
    ck("interval numeric nonnegative", all(isinstance(r.get("interval_s"), (int, float)) and r["interval_s"] >= 0 for r in rows), "")
    ck("first interval=0 with basis", rows[0]["interval_s"] == 0.0 and "first" in rows[0]["interval_basis"], rows[0]["interval_basis"])
    ck("no sensitive fields", not any(any(x in k.lower() for x in ("cookie", "token", "authorization", "password", "secret")) for r in rows for k in r), "")
    inc = [r for r in rows if r.get("included_in_canonical_raw")]
    summary = em["included_summary"]
    ck("included counts match manifest", len(inc) == summary["included_in_canonical_raw"] == 1278, f"{len(inc)}")
    ck("included ok=failed sum", summary["included_ok"] + summary["included_failed"] == summary["included_in_canonical_raw"], str(summary))
    ck("included failures 7", summary["included_failed"] == 7 and summary["included_blocked"] == 0, str(summary))
    ck("included status has non-null", all("status" in r for r in inc), "")
    ck("spider.log archive sha", sha256_file(ROOT / em["spider_log"]["file"]) == em["spider_log"]["sha256"], em["spider_log"]["sha256"][:16])
    # manifests W2 stats vs normalized included summary
    w2m = json.loads((RAW / "shixiseng_2026-12_raw.manifest.json").read_text(encoding="utf-8"))
    hm = json.loads((RAW / "history_2026-12_raw.manifest.json").read_text(encoding="utf-8"))
    ck("included_ok == W2 ok + history ok", summary["included_ok"] == w2m["request_stats"]["requests_ok"] + hm["request_stats"]["requests_ok"], f"{summary['included_ok']} vs {w2m['request_stats']['requests_ok']}+{hm['request_stats']['requests_ok']}")
    # expected: included 1278 = W2 1276 + history 2; ok included = W2 1269 + history 2 = 1271; W2 ok=1269
    ck("W2 request_stats.requests_ok == 1269", w2m["request_stats"]["requests_ok"] == 1269, str(w2m["request_stats"]["requests_ok"]))
    ck("history request_stats.requests_ok == 2", hm["request_stats"]["requests_ok"] == 2, str(hm["request_stats"]["requests_ok"]))

    # screenshots
    im = json.loads((SHOTS / "MANIFEST.json").read_text(encoding="utf-8"))
    _, index = read_csv(SHOTS / "screenshot_index.csv")
    pngs = sorted(SHOTS.glob("*.png"))
    ck("screenshots >= 10", len(pngs) >= 10, f"png={len(pngs)}")
    ck("manifest count == index == png count", im["count"] == len(index) == len(pngs), f"{im['count']}/{len(index)}/{len(pngs)}")
    _, raw_rows = read_csv(RAW / "shixiseng_2026-12_raw.csv")
    by_id = {r["record_id"]: r for r in raw_rows}
    bad_link = []
    for r in index:
        rid = r["record_id"]
        png = ROOT / r["screenshot_file"]
        if not png.exists():
            bad_link.append(rid + ":missing")
            continue
        if sha256_file(png) != r["screenshot_sha256"]:
            bad_link.append(rid + ":sha")
        try:
            with Image.open(png) as img:
                img.verify()
            with Image.open(png) as img:
                if img.size != (int(r["image_width"]), int(r["image_height"])) or img.size[0] < 800:
                    bad_link.append(rid + ":size")
                if img.format != "PNG":
                    bad_link.append(rid + ":format")
        except Exception as exc:  # noqa: BLE001
            bad_link.append(rid + ":open:" + str(exc))
        if rid not in by_id:
            bad_link.append(rid + ":not_in_raw")
        else:
            if by_id[rid]["source_url"] != r["source_url"]:
                bad_link.append(rid + ":url")
        safe = r["safe_record_id"]
        if safe != rid.replace(":", "__"):
            bad_link.append(rid + ":safe_name")
        if png.stem != safe:
            bad_link.append(rid + ":filename")
        if r["title_match"] != "True" or r["company_match"] != "True":
            bad_link.append(rid + ":match")
        snap = ROOT / r["snapshot_file"]
        if not snap.exists() or sha256_file(snap) != r["snapshot_sha256"]:
            bad_link.append(rid + ":snapshot")
        ck(f"screenshot record {rid}", not any(x.startswith(rid) for x in bad_link), f"{r['live_title'][:20]} {r['screenshot_bytes']} bytes")
    ck("screenshot all links valid", not bad_link, ";".join(bad_link[:5]))
    ck("all title/company match raw", im["all_title_match"] and im["all_company_match"], "")
    ck("closed marker disclosed", im.get("closed_marker_present_count", -1) == sum(1 for r in index if r["listing_status_snapshot"] == "closed_marker_present"), str(im.get("closed_marker_present_count")))

    fatal = [c for c in CHECKS if not c["ok"]]
    out = {"generated_at": datetime.now().strftime(DT_FORMAT), "script": "verify_evidence.py",
           "status": "PASS" if not fatal else "FAIL", "checks": CHECKS, "fatal": len(fatal),
           "screenshot_count": len(pngs), "screenshot_records": [r["record_id"] for r in index],
           "closed_marker_present_count": im.get("closed_marker_present_count")}
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "evidence_check.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"status={out['status']} checks={len(CHECKS)} fatal={len(fatal)} screenshots={len(pngs)}")
    for c in fatal:
        print("FAIL", c["name"], c["detail"])
    if fatal:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
