#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B-01｜从只读归档构建 canonical raw 层与逐文件 manifest。

输入（只读，不修改）：
  _archive/prototype/data/employment.db 的 raw_shixiseng / raw_mohrss
  data/raw_jobs.csv（本次 W2 实习僧原始采集件）
  data/raw_history.csv（历史原始件）

输出：
  data/raw/<source>_<batch>_raw.csv    canonical raw：原生字段原样保留 + 统一信封
  data/raw/raw_data.csv                岗位类 canonical raw 的合并视图
  data/raw/<stem>.manifest.json        每个数据文件一份 manifest（sha256/行数/时间/provenance）
  data/raw/MANIFEST.json               总清单 + 原归档只读件哈希 + 对账摘要

口径：
  * 只新增信封列，不改写原生字段的取值；编码修复在 data/raw_repaired/ 单独留痕。
  * record_hash = SHA256(原生字段排序后的 UTF-8 JSON 数组)，见 src/pipeline/common.py。
  * W1/mohrss 归档 provenance_level=legacy_archive；无可核验来源 URL 的保持空值。
  * W2 实习僧 provenance_level=live_capture，有 2026-12-04 的原始请求日志。
"""
from __future__ import annotations

import json
import sqlite3
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

from src.pipeline.common import (
    CONFIG_FILE, DT_FORMAT, ENVELOPE_FIELDS, EVIDENCE, LOGS, MANIFEST_SCHEMA_VERSION,
    MASTER_MANIFEST, MERGED_FILE, NATIVE_FIELDS, RAW, RAW_FILES, RAW_SCHEMA_VERSION,
    ROOT, normalize_datetime, record_hash, sha256_file, valid_url, write_csv, write_json,
)

NOW = datetime.now().strftime(DT_FORMAT)
ARCHIVE_DB = ROOT / "_archive" / "prototype" / "data" / "employment.db"

# 合并视图的规范业务列（只做字段名统一与单位拼装，不含分析派生指标）
MERGED_FIELDS = ["record_type"] + ENVELOPE_FIELDS + [
    "job_id", "job_title", "company", "city", "salary_raw", "salary_min", "salary_max",
    "salary_unit", "education", "experience", "skills", "industry", "publish_date",
    "description", "days_per_week", "duration", "job_category", "headcount",
    "area_code", "industry_code", "education_code", "experience_code",
    "source_batch", "source_native_file",
]


def _s(v: Any) -> str:
    return "" if v is None else str(v)


def _pick_city(area_raw: Any, area_county: Any, query_city: Any) -> str:
    a, c, q = _s(area_raw).strip(), _s(area_county).strip(), _s(query_city).strip()
    if a.endswith("市"):
        return a
    if c.endswith("市"):
        return c
    if q:
        return q
    return a or c


def _salary_text(lo: Any, hi: Any, unit: str = "元/月") -> str:
    try:
        lo_i = int(float(lo)) if _s(lo) not in ("", "None") else None
        hi_i = int(float(hi)) if _s(hi) not in ("", "None") else None
    except (TypeError, ValueError):
        lo_i = hi_i = None
    if not lo_i and not hi_i:
        return "薪资面议"
    lo_i = lo_i or hi_i
    hi_i = hi_i or lo_i
    if lo_i == hi_i:
        return f"{lo_i}{unit}"
    return f"{lo_i}-{hi_i}{unit}"


def _envelope_from_crawl(raw: dict[str, Any], native: list[str], record_id: str, source: str,
                         crawl_batch: str, provenance: str, source_url: str, url_origin: str,
                         crawled_at: str, crawled_origin: str) -> dict[str, str]:
    row = {k: _s(raw.get(k)) for k in native}
    row["record_hash"] = record_hash(row, native)
    row.update({
        "record_id": record_id, "source": source, "crawl_batch": crawl_batch,
        "provenance_level": provenance, "source_url": source_url,
        "source_url_origin": url_origin, "crawled_at": crawled_at,
        "crawled_at_origin": crawled_origin, "schema_version": RAW_SCHEMA_VERSION,
    })
    return row


def _request_stats(start: str, end: str, purposes: set[str] | None = None) -> dict[str, Any]:
    """从原始 requests.jsonl 的 [start,end] 闭区间统计成功/失败请求与观测间隔。"""
    path = LOGS / "requests.jsonl"
    if not path.exists():
        return {"available": False}
    logs = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            ts = rec.get("ts", "")
            if start <= ts <= end and (purposes is None or rec.get("purpose") in purposes):
                logs.append(rec)
    gaps: list[float] = []
    prev: datetime | None = None
    for r in logs:
        try:
            cur = datetime.strptime(r["ts"], DT_FORMAT)
        except (KeyError, ValueError):
            continue
        if prev is not None:
            gaps.append(round((cur - prev).total_seconds(), 3))
        prev = cur
    gaps_sorted = sorted(gaps)
    stats: dict[str, Any] = {
        "available": True,
        "requests_total": len(logs),
        "requests_ok": sum(1 for r in logs if r.get("ok")),
        "requests_failed": sum(1 for r in logs if not r.get("ok")),
        "attempts_with_retry": sum(1 for r in logs if int(r.get("attempt") or 1) > 1),
        "blocked_count": sum(1 for r in logs if r.get("blocked")),
        "log_path": "logs/requests.jsonl",
        "time_basis": "原始请求日志 ts（秒级精度）；interval=相邻请求开始时间差",
    }
    if gaps_sorted:
        stats["observed_interval_sec"] = {
            "min": gaps_sorted[0],
            "median": gaps_sorted[len(gaps_sorted) // 2],
            "max": gaps_sorted[-1],
            "n": len(gaps_sorted),
        }
    return stats


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    cfg = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    con = sqlite3.connect(ARCHIVE_DB)
    con.row_factory = sqlite3.Row

    canonical: dict[str, list[dict[str, str]]] = {}
    manifests: dict[str, dict[str, Any]] = {}
    origins: list[dict[str, Any]] = []

    def add_origin(label: str, rel: str) -> None:
        p = ROOT / rel
        if p.exists():
            origins.append({"label": label, "path": rel, "bytes": p.stat().st_size, "sha256": sha256_file(p)})

    for label, rel in [
        ("archive_db", "_archive/prototype/data/employment.db"),
        ("mohrss_2026W1.json", "_archive/prototype/data/mohrss_2026W1.json"),
        ("mohrss_stratified.json", "_archive/prototype/data/mohrss_stratified.json"),
        ("shixiseng_2026W1.json", "_archive/prototype/data/shixiseng_2026W1.json"),
        ("city_total.json", "_archive/prototype/data/mohrss_stratified.json.city_total.json"),
        ("raw_jobs_w2_legacy_input", "data/raw_jobs.csv"),
        ("raw_history_legacy_input", "data/raw_history.csv"),
    ]:
        add_origin(label, rel)

    # ---- 1) 实习僧 W1（legacy archive） -----------------------------------
    native = NATIVE_FIELDS["shixiseng_2026W1"]
    rows: list[dict[str, str]] = []
    for r in con.execute("SELECT * FROM raw_shixiseng WHERE batch='2026W1' ORDER BY rowid"):
        d = dict(r)
        try:
            payload = json.loads(d.get("payload") or "{}")
        except json.JSONDecodeError:
            payload = {}
        # 归档 payload 里有真实 crawl_time；loaded_at 是后处理入库时间，不能冒充采集时间
        crawled, ok = normalize_datetime(payload.get("crawl_time") or d.get("loaded_at"))
        if not ok:
            raise ValueError(f"W1 crawled_at 不可解析: {d.get('uuid')} {d.get('loaded_at')}")
        uuid = _s(d.get("uuid"))
        rows.append(_envelope_from_crawl(
            d, native, f"shixiseng:{uuid}", "shixiseng", "2026W1", "legacy_archive",
            f"https://www.shixiseng.com/intern/{uuid}", "reconstructed_from_uuid",
            crawled, "payload.crawl_time" if payload.get("crawl_time") else "archive_loaded_at",
        ))
    canonical["shixiseng_2026W1"] = rows
    times = [r["crawled_at"] for r in rows]
    manifests["shixiseng_2026W1"] = {
        "sha256": None, "record_count": len(rows), "crawl_start": min(times), "crawl_end": max(times),
        "pages_fetched": None, "pages_failed": None, "request_interval_sec": None,
        "time_basis": "归档 payload.crawl_time（真实抓取时间；无逐请求日志/间隔）",
        "provenance": {"legacy_archive": len(rows)}, "warnings": [
            "历史归档：原请求日志、截屏、逐次间隔缺失，不补造；",
            "source_url 由 uuid 按站点详情 URL 规则重建，不等同于原始抓取留痕。",
        ],
    }

    # ---- 2) 实习僧 W2（2026-12 live capture） ----------------------------
    native = NATIVE_FIELDS["shixiseng_2026-12"]
    w2_raw = ROOT / "data" / "raw_jobs.csv"
    import csv as _csv
    with w2_raw.open(encoding="utf-8-sig", newline="") as f:
        w2 = list(_csv.DictReader(f))
    rows = []
    for d in w2:
        crawled, ok = normalize_datetime(d.get("collected_at"))
        if not ok:
            raise ValueError(f"W2 crawled_at 不可解析: {d.get('job_id')}")
        rows.append(_envelope_from_crawl(
            d, native, f"shixiseng:{d.get('job_id')}", "shixiseng", "2026-12", "live_capture",
            _s(d.get("source_url")), "captured", crawled, "collected_at",
        ))
    canonical["shixiseng_2026-12"] = rows
    times = [r["crawled_at"] for r in rows]
    w_start, w_end = min(times), max(times)
    shix_purposes = {"detail", "demo_detail", "demo_list"} | {f"list_p{i}" for i in range(1, 201)}
    stats = _request_stats(w_start, w_end, shix_purposes)
    manifests["shixiseng_2026-12"] = {
        "sha256": None, "record_count": len(rows), "crawl_start": w_start, "crawl_end": w_end,
        "pages_fetched": stats.get("requests_ok"), "pages_failed": stats.get("requests_failed"),
        "request_interval_sec": stats.get("observed_interval_sec"),
        "design_interval_sec": cfg["request"]["interval_sec"],
        "request_stats": stats,
        "time_basis": "raw collected_at 与 logs/requests.jsonl ts",
        "provenance": {"live_capture": len(rows)}, "warnings": [
            "W2 含 18:53:11–18:53:16 的 8 条最小 Demo 记录，正式批次续跑补齐其余 1192 条；均为同一个 spider.py 管线产出。",
        ],
    }

    # ---- 3) mohrss W1 与分层（legacy archive） ---------------------------
    for key, batch in [("mohrss_2026W1", "2026W1"), ("mohrss_2026W1_strat", "2026W1_strat")]:
        native = NATIVE_FIELDS[key]
        rows = []
        for r in con.execute("SELECT * FROM raw_mohrss WHERE batch=? ORDER BY rowid", (batch,)):
            d = dict(r)
            crawled, ok = normalize_datetime(d.get("loaded_at"))
            if not ok:
                raise ValueError(f"mohrss crawled_at 不可解析: {d.get('job_id')}")
            rows.append(_envelope_from_crawl(
                d, native, f"mohrss:{d.get('job_id')}", "mohrss", batch, "legacy_archive",
                "", "missing_in_archive", crawled, "archive_loaded_at",
            ))
        canonical[key] = rows
        times = [r["crawled_at"] for r in rows]
        manifests[key] = {
            "sha256": None, "record_count": len(rows), "crawl_start": min(times), "crawl_end": max(times),
            "pages_fetched": None, "pages_failed": None, "request_interval_sec": None,
            "time_basis": "archive loaded_at（非原始请求时间）",
            "provenance": {"legacy_archive": len(rows)},
            "source_url_coverage": {"nonempty": 0, "valid": 0, "rate": 0.0},
            "warnings": [
                "历史归档：原请求日志、截屏、逐次间隔缺失，不补造；",
                "归档无 source_url，保持空值并显式 provenance_level=legacy_archive，不得据此声称可逐条回访。",
            ],
        }
    con.close()

    # ---- 4) 历史数据（公开来源转录） -------------------------------------
    native = NATIVE_FIELDS["history_2026-12"]
    with (ROOT / "data" / "raw_history.csv").open(encoding="utf-8-sig", newline="") as f:
        hist = list(_csv.DictReader(f))
    rows = []
    for d in hist:
        crawled, ok = normalize_datetime(d.get("collected_at"))
        if not ok:
            raise ValueError(f"history crawled_at 不可解析: {d.get('job_or_school')}")
        rid = f"history:{d.get('category')}:{d.get('job_or_school')}:{d.get('year')}"
        # 信封列 source 表“采集来源大类=history”；原表的人工来源标签改名 source_label 防冲突
        native_d = {k: _s(d.get(k)) for k in native if k != "source_label"}
        native_d["source_label"] = _s(d.get("source"))
        rows.append(_envelope_from_crawl(
            native_d, native, rid, "history", "2026-12", "curated_public_source",
            _s(d.get("source_url")), "provided_in_source_record", crawled, "collected_at",
        ))
    canonical["history_2026-12"] = rows
    times = [r["crawled_at"] for r in rows]
    h_start, h_end = min(times), max(times)
    hstats = _request_stats(h_start, h_end, {"huatu_national", "github_csv", "github_tree", "github_blob"})
    manifests["history_2026-12"] = {
        "sha256": None, "record_count": len(rows), "crawl_start": h_start, "crawl_end": h_end,
        "pages_fetched": hstats.get("requests_ok"), "pages_failed": hstats.get("requests_failed"),
        "request_interval_sec": hstats.get("observed_interval_sec"),
        "request_stats": hstats,
        "time_basis": "raw collected_at 与 logs/requests.jsonl ts",
        "provenance": {"curated_public_source": len(rows)},
        "warnings": ["54 条为公开来源转录/人工带 URL 种子合并，其中并非每条由本次网络请求直接产生；pages_fetched 仅指网络页面请求数，与记录数无一一对应关系。"],
    }

    # ---- 5) 写 canonical 源文件 + 逐文件 manifest -----------------------
    for key, meta in RAW_FILES.items():
        native = NATIVE_FIELDS[key]
        fields = ENVELOPE_FIELDS + native
        path = RAW / meta["file"]
        rows = canonical[key]
        write_csv(path, fields, rows)
        m = dict(manifests[key])
        m.update({
            "manifest_schema_version": MANIFEST_SCHEMA_VERSION,
            "schema_version": RAW_SCHEMA_VERSION,
            "file": meta["file"], "path": f"data/raw/{meta['file']}",
            "sha256": sha256_file(path), "bytes": path.stat().st_size, "encoding": "utf-8-sig",
            "source": meta["source"], "crawl_batch": meta["crawl_batch"],
            "provenance_primary": meta["provenance"],
            "script": "build_raw_archive.py (source: " + (
                "_archive/prototype/spider/spider_shixiseng.py" if key == "shixiseng_2026W1" else
                "spider.py" if key == "shixiseng_2026-12" else
                "_archive/prototype/spider/spider_mohrss.py" if key == "mohrss_2026W1" else
                "_archive/prototype/spider/spider_mohrss_stratified.py" if key == "mohrss_2026W1_strat" else
                "_archive/prototype/spider + spider.py history"
            ) + ")",
            "record_hash_spec": {
                "algorithm": "sha256", "encoding": "utf-8",
                "payload": "json([[field,value],...]) sorted by field, ensure_ascii=False, separators=(',',':')",
                "fields": native,
            },
            "source_url_coverage": {
                "nonempty": sum(1 for r in rows if r["source_url"]),
                "valid": sum(1 for r in rows if valid_url(r["source_url"])),
                "missing": sum(1 for r in rows if not r["source_url"]),
                "declared_missing_is_expected": meta["provenance"] == "legacy_archive",
            },
            "config_version": cfg["config_version"],
            "config_sha256": sha256_file(CONFIG_FILE),
            "generated_at": NOW,
            "generated_by": "build_raw_archive.py",
        })
        m["provenance_counts"] = dict(Counter(r["provenance_level"] for r in rows))
        manifests[key] = m
        write_json(RAW / f"{path.stem}.manifest.json", m)

    # ---- 6) 合并视图 raw_data.csv（岗位类 4,127 行） ---------------------
    merged: list[dict[str, str]] = []
    for key in ["shixiseng_2026W1", "shixiseng_2026-12", "mohrss_2026W1", "mohrss_2026W1_strat"]:
        for r in canonical[key]:
            base = {k: r.get(k, "") for k in ENVELOPE_FIELDS}
            base["record_type"] = "job"
            if key == "shixiseng_2026W1":
                base.update({
                    "job_id": r["uuid"], "job_title": r["job_name"], "company": r["company"],
                    "city": r["city"], "salary_raw": r["salary_raw"], "salary_min": r["salary_lo"],
                    "salary_max": r["salary_hi"], "salary_unit": (
                        "元/天" if ("/天" in r["salary_raw"] or "元/天" in r["salary_raw"]) else ""),
                    "education": r["education"], "experience": "", "skills": "", "industry": "",
                    "publish_date": "", "description": r["description"], "days_per_week": r["week_days"],
                    "duration": r["intern_period"], "job_category": "", "headcount": "",
                    "area_code": "", "industry_code": "", "education_code": "", "experience_code": "",
                    "source_batch": r["batch"], "source_native_file": RAW_FILES[key]["file"],
                })
            elif key == "shixiseng_2026-12":
                base.update({
                    "job_id": r["job_id"], "job_title": r["job_title"], "company": r["company"],
                    "city": r["city"], "salary_raw": r["salary_raw"], "salary_min": r["salary_min"],
                    "salary_max": r["salary_max"], "salary_unit": r["salary_unit"],
                    "education": r["education"], "experience": r["experience"], "skills": r["skills"],
                    "industry": r["industry"], "publish_date": r["publish_date"],
                    "description": r["description"], "days_per_week": r["days_per_week"],
                    "duration": r["duration"], "job_category": "", "headcount": "",
                    "area_code": "", "industry_code": "", "education_code": "", "experience_code": "",
                    "source_batch": r["crawl_batch"], "source_native_file": RAW_FILES[key]["file"],
                })
            else:
                base.update({
                    "job_id": r["job_id"], "job_title": r["job_title"], "company": r["company"],
                    "city": _pick_city(r["area_raw"], r["area_county"], r["query_city"]),
                    "salary_raw": _salary_text(r["salary_lo"], r["salary_hi"]),
                    "salary_min": r["salary_lo"], "salary_max": r["salary_hi"], "salary_unit": "元/月",
                    "education": "", "experience": "", "skills": "", "industry": "",
                    "publish_date": r["publish_date"], "description": r["desc_raw"],
                    "days_per_week": "", "duration": "", "job_category": r["job_category"],
                    "headcount": r["headcount"], "area_code": r["area_code"],
                    "industry_code": r["industry_code"], "education_code": r["edu_code"],
                    "experience_code": r["exp_code"], "source_batch": r["batch"],
                    "source_native_file": RAW_FILES[key]["file"],
                })
            merged.append({k: base.get(k, "") for k in MERGED_FIELDS})
    merged_path = RAW / MERGED_FILE
    write_csv(merged_path, MERGED_FIELDS, merged)
    source_counts = Counter(r["source"] for r in merged)
    prov_counts = Counter(r["provenance_level"] for r in merged)
    merged_manifest = {
        "manifest_schema_version": MANIFEST_SCHEMA_VERSION, "schema_version": RAW_SCHEMA_VERSION,
        "file": MERGED_FILE, "path": f"data/raw/{MERGED_FILE}",
        "sha256": sha256_file(merged_path), "bytes": merged_path.stat().st_size, "encoding": "utf-8-sig",
        "record_count": len(merged), "source": "mixed", "provenance_primary": "mixed",
        "provenance_counts": dict(prov_counts), "source_counts": dict(source_counts),
        "crawl_start": min(r["crawled_at"] for r in merged), "crawl_end": max(r["crawled_at"] for r in merged),
        "crawl_start_time_basis": "min crawled_at（含 legacy loaded_at）", "pages_fetched": None,
        "pages_failed": None, "request_interval_sec": None,
        "pages_note": "混合视图；可核验的请求只存在于 shixiseng_2026-12 的 request_stats，legacy 批次页数未知，不汇总为伪精确值。",
        "source_files": [RAW_FILES[k]["file"] for k in ["shixiseng_2026W1", "shixiseng_2026-12", "mohrss_2026W1", "mohrss_2026W1_strat"]],
        "record_hash_spec": {"mode": "carried_from_source_file", "note": "合并视图不重算 record_hash；按 record_id 可回溯到源 canonical 文件并复算。"},
        "script": "build_raw_archive.py", "generated_at": NOW, "generated_by": "build_raw_archive.py",
        "config_version": cfg["config_version"], "config_sha256": sha256_file(CONFIG_FILE),
        "warnings": ["合并视图统一了列名与单位，权威原生内容以 source_files 为准；不得用合并视图覆盖源文件。"],
    }
    write_json(RAW / f"{merged_path.stem}.manifest.json", merged_manifest)

    # ---- 7) 总清单 --------------------------------------------------------
    master = {
        "manifest_schema_version": MANIFEST_SCHEMA_VERSION,
        "schema_version": RAW_SCHEMA_VERSION,
        "generated_at": NOW, "generated_by": "build_raw_archive.py",
        "config_version": cfg["config_version"], "config_sha256": sha256_file(CONFIG_FILE),
        "raw_files": [
            {"file": RAW_FILES[k]["file"], "record_count": manifests[k]["record_count"],
             "sha256": manifests[k]["sha256"], "manifest": f"data/raw/{Path(RAW_FILES[k]['file']).stem}.manifest.json"}
            for k in RAW_FILES
        ] + [{"file": MERGED_FILE, "record_count": len(merged), "sha256": merged_manifest["sha256"],
              "manifest": f"data/raw/{merged_path.stem}.manifest.json"}],
        "totals": {
            "job_raw_rows": len(merged),
            "history_raw_rows": len(canonical["history_2026-12"]),
            "all_raw_rows": len(merged) + len(canonical["history_2026-12"]),
            "by_source": dict(source_counts),
        },
        "provenance_counts": dict(prov_counts),
        "originals_readonly": origins,
        "encoding_repair": {"layer": "data/raw_repaired", "state_at_archive_build": "未修改 raw；修复件另存，见 raw_repaired/repair_log.csv"},
    }
    write_json(RAW / MASTER_MANIFEST, master)

    for k, m in manifests.items():
        print(f"{RAW_FILES[k]['file']:<36} rows={m['record_count']:>5} sha={m['sha256'][:12]} prov={m['provenance_counts']}")
    print(f"{MERGED_FILE:<36} rows={len(merged):>5} sha={merged_manifest['sha256'][:12]} sources={dict(source_counts)}")
    print("history raw rows", len(canonical["history_2026-12"]))
    print("master ->", RAW / MASTER_MANIFEST)


if __name__ == "__main__":
    main()
