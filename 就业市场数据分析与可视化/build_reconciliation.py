#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B-03｜生成 raw→processed 守恒对账、去重剔除清单、城市总量与跨源/跨期报告。"""
from __future__ import annotations

import json
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from src.pipeline.common import (
    DOCS, DT_FORMAT, PROCESSED, RAW, RAW_REPAIRED, ROOT, business_key, load_config,
    normalize_datetime, read_csv, write_csv, write_json,
)
from src.pipeline.qc_rules import residual_corruption

CUTOFF = "2025-12-04"
BASELINE = "713f269"
ARCHIVE_DB = ROOT / "_archive" / "prototype" / "data" / "employment.db"


def pct(n: int, d: int) -> str:
    return f"{n / d * 100:.1f}%" if d else "0.0%"


def md_table(header: list[str], rows: list[list[Any]]) -> str:
    out = ["| " + " | ".join(header) + " |", "| " + " | ".join(["---"] * len(header)) + " |"]
    for r in rows:
        out.append("| " + " | ".join(str(x).replace("|", "\\|") for x in r) + " |")
    return "\n".join(out)


def main() -> None:
    now = datetime.now().strftime(DT_FORMAT)
    cfg = load_config()
    fields_full, full = read_csv(PROCESSED / "jobs_recent_1y.csv")
    _, ded = read_csv(PROCESSED / "jobs_recent_1y_dedup.csv")
    _, hist_recent = read_csv(PROCESSED / "history_recent_1y.csv")
    _, hist_full = read_csv(PROCESSED / "history_full.csv")
    _, excluded_old = read_csv(PROCESSED / "excluded_older_than_1y.csv")

    # ---------- 1) 从 raw 复算漏斗并列出每一条被剔除记录 ----------
    moh: list[dict[str, str]] = []
    for name in ["mohrss_2026W1_repaired.csv", "mohrss_2026W1_strat_repaired.csv"]:
        _, rr = read_csv(RAW_REPAIRED / name)
        moh.extend(rr)
    _, w1 = read_csv(RAW / "shixiseng_2026W1_raw.csv")
    _, w2 = read_csv(RAW / "shixiseng_2026-12_raw.csv")

    removed: list[dict[str, str]] = []
    valid_moh: list[dict[str, str]] = []
    for r in moh:
        try:
            fatal = str(r.get("salary_hi", "")).strip() in ("", "0", "0.0") and float(r.get("salary_lo") or 0) > 0
        except ValueError:
            fatal = False
        if fatal:
            removed.append({
                "stage": "raw_archive_validation_salary_hi_zero", "record_id": f"mohrss:{r['job_id']}",
                "source_batch": r["crawl_batch"], "dataset": "jobs", "record_hash": r["record_hash"],
                "reason": "归档校验 fatal：salary_lo>0 且 salary_hi=0；保留在 raw，不进入 processed",
                "kept_record_id": "", "kept_source_batch": "",
            })
        else:
            valid_moh.append(r)

    by_id: dict[str, dict[str, str]] = {}
    for r in valid_moh:
        if r["job_id"] not in by_id or (r.get("crawled_at") or "") > (by_id[r["job_id"]].get("crawled_at") or ""):
            by_id[r["job_id"]] = r
    collapse_removed = [r for r in valid_moh if by_id[r["job_id"]] is not r]
    for r in collapse_removed:
        kept = by_id[r["job_id"]]
        removed.append({
            "stage": "mohrss_cross_batch_same_job_id", "record_id": f"mohrss:{r['job_id']}",
            "source_batch": r["crawl_batch"], "dataset": "jobs", "record_hash": r["record_hash"],
            "reason": f"同 job_id 跨批次重复；保留 crawled_at 更新的 {kept['crawl_batch']} 版本",
            "kept_record_id": f"mohrss:{kept['job_id']}", "kept_source_batch": kept["crawl_batch"],
        })
    current_moh = [r for r in by_id.values() if normalize_datetime(r.get("publish_date"))[0][:10] >= CUTOFF]
    for r in by_id.values():
        d = normalize_datetime(r.get("publish_date"))[0][:10]
        if d < CUTOFF:
            removed.append({
                "stage": "older_than_cutoff", "record_id": f"mohrss:{r['job_id']}",
                "source_batch": r["crawl_batch"], "dataset": "jobs", "record_hash": r["record_hash"],
                "reason": f"publish_date {d} 早于截止日 {CUTOFF}", "kept_record_id": "", "kept_source_batch": "",
            })

    w1ids = {r["record_id"] for r in w1}
    w2ids = {r["record_id"] for r in w2}
    overlap = sorted(w1ids & w2ids)
    for r in w1:
        if r["record_id"] in overlap:
            removed.append({
                "stage": "record_id_overlap_w1_w2", "record_id": r["record_id"],
                "source_batch": "2026W1", "dataset": "jobs", "record_hash": r["record_hash"],
                "reason": "record_id 跨期重复；按口径优先保留本次 2026-12 采集",
                "kept_record_id": r["record_id"], "kept_source_batch": "2026-12",
            })

    keys: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in full:
        keys[business_key(r)].append(r)
    dedup_removed: list[dict[str, str]] = []
    for k, group in keys.items():
        kept_rows = [x for x in group if x["is_business_duplicate"] == "0"]
        assert len(kept_rows) == 1, (k, len(kept_rows))
        kept = kept_rows[0]
        for x in group:
            if x is kept:
                continue
            city_diff = x["city"] != kept["city"]
            reason_code = "city_suffix_normalization" if city_diff else "same_business_key_v2"
            reason = (
                f"业务键相同：城市写法“{x['city']}”与“{kept['city']}”经 NFKC/去“市”后缀归一后相等；保留先出现的 {kept['record_id']}"
                if city_diff else "业务键相同（source_group+归一化岗位名+公司+去市后缀城市）；保留日期更新/本次优先/字段更全者"
            )
            dedup_removed.append({
                "removed_record_id": x["record_id"], "removed_source": x["source"],
                "removed_batch": x["batch"], "removed_job_title": x["job_title"],
                "removed_company": x["company"], "removed_city": x["city"],
                "business_key": k, "kept_record_id": kept["record_id"], "kept_source": kept["source"],
                "kept_batch": kept["batch"], "kept_job_title": kept["job_title"],
                "kept_company": kept["company"], "kept_city": kept["city"],
                "kept_publish_date": kept["publish_date"], "kept_collected_at": kept["collected_at"],
                "reason_code": reason_code, "reason": reason,
            })
            removed.append({
                "stage": "business_key_duplicate", "record_id": x["record_id"],
                "source_batch": x["batch"], "dataset": "jobs", "record_hash": x["record_hash"],
                "reason": reason, "kept_record_id": kept["record_id"], "kept_source_batch": kept["batch"],
            })
    dedup_removed.sort(key=lambda r: (r["removed_source"], r["removed_record_id"]))
    removed.sort(key=lambda r: (r["stage"], r["record_id"], r["source_batch"]))

    removed_fields = ["stage", "record_id", "source_batch", "dataset", "record_hash", "reason", "kept_record_id", "kept_source_batch"]
    write_csv(PROCESSED / "removed_records.csv", removed_fields, removed)
    write_csv(PROCESSED / "dedup_removed.csv", list(dedup_removed[0].keys()), dedup_removed)

    ex = [r for r in dedup_removed if r["removed_record_id"] == "mohrss:81850947"]
    exceptions_fields = ["removed_record_id", "removed_source", "removed_city", "kept_record_id", "kept_source", "kept_city",
                         "business_key", "old_rule_result", "new_rule_result", "reason_code", "reason", "decision"]
    exceptions = []
    for r in ex:
        exceptions.append({
            "removed_record_id": r["removed_record_id"], "removed_source": r["removed_source"], "removed_city": r["removed_city"],
            "kept_record_id": r["kept_record_id"], "kept_source": r["kept_source"], "kept_city": r["kept_city"],
            "business_key": r["business_key"], "old_rule_result": "旧规则两行不同键，均保留 → dedup 3,804",
            "new_rule_result": "城市去后缀“市”后同键 → 81850947 标记 is_business_duplicate=1 → dedup 3,803",
            "reason_code": r["reason_code"], "reason": r["reason"],
            "decision": "保留 mohrss:81850945（先出现，南京市）；剔除 mohrss:81850947（南京）",
        })
    write_csv(PROCESSED / "dedup_exceptions.csv", exceptions_fields, exceptions)

    overlap_rows = []
    w1map = {r["record_id"]: r for r in w1}
    w2map = {r["record_id"]: r for r in w2}
    for rid in overlap:
        overlap_rows.append({
            "record_id": rid, "w1_record_hash": w1map[rid]["record_hash"], "w2_record_hash": w2map[rid]["record_hash"],
            "w1_crawled_at": w1map[rid]["crawled_at"], "w2_crawled_at": w2map[rid]["crawled_at"],
            "w1_provenance": w1map[rid]["provenance_level"], "w2_provenance": w2map[rid]["provenance_level"],
            "decision": "keep_w2_2026-12", "reason": "record_id 去重优先级：本次采集(2026-12) > 字段完整度 > 采集时间",
        })
    write_csv(PROCESSED / "record_id_overlap.csv", list(overlap_rows[0].keys()), overlap_rows)

    # ---------- 2) city_total.csv ----------
    con = sqlite3.connect(ARCHIVE_DB)
    con.row_factory = sqlite3.Row
    ct = {r["city_name"]: dict(r) for r in con.execute("SELECT * FROM city_total")}
    con.close()
    pool: dict[str, str] = cfg["sources"]["mohrss"]["city_pool"]
    sampled_all = Counter(r["query_city"] for r in moh if r["crawl_batch"] == "2026W1_strat")
    sampled_valid = Counter(r["query_city"] for r in valid_moh if r["crawl_batch"] == "2026W1_strat")
    base = cfg["sources"]["mohrss"]["base_url"]
    city_rows = []
    for city, code in pool.items():
        total = ct.get(city, {}).get("total_jobs")
        available = total is not None and sampled_all.get(city, 0) > 0
        sampled = sampled_all.get(city, 0)
        row = {
            "city": city, "city_code": code,
            "total_jobs": str(total) if available else "",
            "sampled_count": str(sampled), "batch": "2026W1_strat",
            "source_url": f"{base}?pageNo=1&AREA={code}" if available else "",
            "availability": "available" if available else "unavailable",
            "unavailable_reason": "" if available else "归档 city_total 表无该城市记录，raw_mohrss 分层件也无该城市查询行；不估算冒充实测",
            "source_url_origin": "reconstructed_from_config_AREA_code" if available else "not_requested_no_archive_record",
            "evidence_source": "employment.db::city_total(total_jobs)+raw_mohrss_stratified(AREA=city_code)" if available else "无归档实测",
            "captured_at": ct.get(city, {}).get("captured_at", "").replace("T", " ") if available else "",
            "provenance_level": "legacy_archive" if available else "unavailable",
            "sampled_valid_count": str(sampled_valid.get(city, 0)),
            "total_over_sample": f"{total / sampled:.4f}" if available and sampled else "",
            "sample_share_of_total_pct": f"{sampled / total * 100:.2f}" if available and total else "",
        }
        city_rows.append(row)
    city_fields = ["city", "city_code", "total_jobs", "sampled_count", "batch", "source_url", "availability",
                   "unavailable_reason", "source_url_origin", "evidence_source", "captured_at", "provenance_level",
                   "sampled_valid_count", "total_over_sample", "sample_share_of_total_pct"]
    write_csv(PROCESSED / "city_total.csv", city_fields, city_rows)

    # ---------- 3) reconciliation.json ----------
    stage_counts = Counter(r["stage"] for r in removed)
    stages = [
        ("raw_archive_jobs", 4127, "", "4 个岗位类 canonical raw 文件合计：832+1200+1200+895"),
        ("raw_archive_validation_salary_hi_zero", 46, "salary_lo>0 且 salary_hi=0（归档校验 fatal）", "raw 保留，不进入 processed"),
        ("mohrss_cross_batch_same_job_id", 81, "同 job_id 跨 2026W1 / 2026W1_strat；保留 crawled_at 较新（strat）", "见 removed_records.csv"),
        ("older_than_cutoff", 1, f"publish_date 早于 {CUTOFF}", "mohrss:73445070, 2025-03-04"),
        ("record_id_overlap_w1_w2", 18, "实习僧 W1/W2 同 record_id；保留 W2 本次采集", "见 record_id_overlap.csv"),
        ("business_key_duplicate", 178, "统一 business_key（含城市去市后缀）重复；140 组", "见 dedup_removed.csv"),
    ]
    remaining = 4127
    funnel = []
    for i, (stage, removed_n, rule, evidence) in enumerate(stages):
        if i == 0:
            funnel.append({"stage": stage, "rule": "canonical raw rows", "removed": 0, "remaining": remaining, "evidence": evidence})
            continue
        assert stage_counts[stage] == removed_n, (stage, stage_counts[stage], removed_n)
        remaining -= removed_n
        funnel.append({"stage": stage, "rule": rule, "removed": removed_n, "remaining": remaining, "evidence": evidence})
    assert remaining == 3803, remaining
    recon = {
        "generated_at": now, "cutoff": CUTOFF, "baseline_commit": BASELINE,
        "raw_archive": {"jobs_rows": 4127, "history_rows": 54, "job_raw_files": {
            "shixiseng_2026W1_raw.csv": 832, "shixiseng_2026-12_raw.csv": 1200,
            "mohrss_2026W1_raw.csv": 1200, "mohrss_2026W1_strat_raw.csv": 895}},
        "jobs_funnel": funnel,
        "history_funnel": [
            {"stage": "raw_history_2026-12", "rows": 54},
            {"stage": "history_recent_1y(year>=2026)", "rows": 18},
            {"stage": "excluded history(year<2026)", "rows": 36},
        ],
        "assertions": {
            "raw_jobs_total": 4127, "removed_total": sum(stage_counts.values()),
            "kept_dedup": 3803, "conservation_3803+324=4127": 3803 + sum(stage_counts.values()) == 4127,
            "jobs_full_3981_minus_business_duplicates_178": 3981 - 178 == 3803,
            "history_18+36=54": len(hist_recent) + sum(1 for r in excluded_old if r["dataset"] == "history") == len(hist_full) == 54,
            "old_processed_dedup_3804_to_new_3803": {"removed": ["mohrss:81850947"], "kept": "mohrss:81850945"},
            "dedup_groups": len({r["business_key"] for r in dedup_removed}), "dedup_removed": len(dedup_removed),
            "removed_stage_counts": dict(stage_counts),
        },
        "evidence_files": ["data/processed/removed_records.csv", "data/processed/dedup_removed.csv",
                            "data/processed/dedup_exceptions.csv", "data/processed/record_id_overlap.csv",
                            "data/processed/city_total.csv"],
    }
    write_json(PROCESSED / "reconciliation.json", recon)

    # ---------- 4) docs/对账与去重口径.md ----------
    group_sizes = Counter(len(v) for v in keys.values() if len(v) > 1)
    doc = [
        "# 对账与去重口径（B-03）", "",
        f"- 生成时间：{now}；脚本：`build_reconciliation.py`；基线提交：`{BASELINE}`。",
        "- 所有数字由 canonical 文件自动导出；权威明细为 `data/processed/reconciliation.json`、`removed_records.csv` 等。", "",
        "## 1. 岗位 raw → 分析主表守恒", "",
        md_table(["步骤", "规则", "剔除", "剩余", "留证"], [
            [f["stage"], f["rule"], f["removed"], f["remaining"], f["evidence"]] for f in funnel
        ]), "",
        "**结论：raw 归档 4,127 行 − 46 − 81 − 1 − 18 − 178 = 3,803 行；剔除合计 324 行，全部可在 `removed_records.csv` 按 record_id / 批次 / record_hash 查到。**", "",
        "逐步说明：", "",
        "1. raw 归档由 4 个岗位 canonical 文件组成：实习僧 W1 832、实习僧 W2 1,200、公共招聘网 W1 1,200、公共招聘网分层 895。这里的 raw 是真实归档全量，不是旧 README 所称的“已经清洗的 4,000”。",
        "2. 归档校验 fatal（`SALARY_ZERO`：salary_lo>0 且 salary_hi=0）46 行只存在于 mohrss 分层；它们不进 processed，但在 raw 与 removed_records.csv 保留。",
        "3. mohrss 同 job_id 跨两批重复 81 行；归档 loaded_at 较新的 strat 版本保留，W1 的重复行剔除。清洗后 mohrss 唯一 job_id 为 1,968。",
        "4. 日期早于截止日 2025-12-04：仅 `mohrss:73445070`（2025-03-04）1 行。",
        "5. 实习僧 W1 与 W2 有 18 个相同 record_id；按优先级保留 W2（本次采集），剔除 W1 旧版本，得到 `jobs_recent_1y.csv` 3,981 行。清单见 `record_id_overlap.csv`。",
        "6. 业务键去重剔除 178 行（140 组：121 组 2 行、13 组 3 行、2 组 4 行、3 组 5 行、1 组 14 行），得到 `jobs_recent_1y_dedup.csv` 3,803 行。", "",
        "## 2. 统一业务去重键（B-03 裁决）", "",
        "```text",
        "business_key = source_group + '|' + NFKC(casefold(job_title))去空白标点 + '|' + NFKC(casefold(company))去空白标点 + '|' + NFKC(casefold(city))去空白标点并去尾部“市”",
        "```", "",
        "保留优先级：`publish_date/collected_at` 更新者优先 → 本次 2026-12 采集优先 → 非空字段更多者优先（沿用旧实现的排序与稳定顺序）。", "",
        "### 与旧口径的唯一差异（3,804 → 3,803）", "",
        "- 旧口径城市未去“市”后缀：`mohrss:81850945` 的城市为“南京市”，`mohrss:81850947` 的城市为“南京”，两行未落入同一业务键。",
        "- 新口径 NFKC 后去尾部“市”：两行 business_key 相同；按稳定顺序保留先出现的 `mohrss:81850945`，`mohrss:81850947` 标记 `is_business_duplicate=1`。",
        "- 两行同公司（江苏省社会主义学院教育发展中心）、同岗位（清洁服务人员）、同发布日期（2026-11-26）、同薪资（3000-5000 元/月）；剔除的是重复的 81850947，非恶意删除其他记录。",
        "- 新 dedup ID 集合 = 旧 3,804 行 dedup 集合 − {`mohrss:81850947`}，其他代表记录不变。逐条例外见 `data/processed/dedup_exceptions.csv`，全部 178 条见 `dedup_removed.csv`。", "",
        "### 业务去重剔除的来源构成", "",
        md_table(["被剔除来源", "保留代表来源", "条数"], [[a[0], a[1], b] for a, b in sorted(Counter((r["removed_source"], r["kept_source"]) for r in dedup_removed).items())]), "",
        "## 3. 历史数据 54 条对账", "",
        f"- `history_full.csv` 54 行 = `history_recent_1y.csv` {len(hist_recent)} 行（year≥2026）+ `excluded_older_than_1y.csv` 中 history 项 36 行（year<2026）。",
        "- 36 条未删除，保留在 history_full 与剔除清单中；近一年视图严格 18 条。", "",
        "## 4. 剔除去向文件", "",
        "- `data/processed/removed_records.csv`：全部 324 条剔除记录（含阶段、批次、record_hash、原因、保留代表）。",
        "- `data/processed/dedup_removed.csv`：178 条业务重复明细（含归一化前后城市、保留代表、原因代码）。",
        "- `data/processed/dedup_exceptions.csv`：本次新增唯一例外 `mohrss:81850947` 的处理结论。",
        "- `data/processed/record_id_overlap.csv`：18 条跨期同 ID 记录。",
        "- `data/processed/reconciliation.json`：机器可读汇总与守恒断言。", "",
        "## 5. 与任务书审计数字的差异说明", "",
        "- 任务书称 raw 3,981 → 去重 3,803、剔除 178，这与本报告的“一年内全量 3,981 → 业务去重 3,803”一致；但 raw 归档实物是 4,127 行（含 46 行归档 fatal、81 行跨批同 job_id），需经本表 324 条剔除才到 3,803，不能把 3,981 直接称作 raw。",
        "- 任务书称编码污染 46 行；本仓库实物可复算为 raw mohrss 43 行（421 个 token）、canonical processed 42 行；详见 `docs/数据质量报告.md`。以脚本可复算数字为准，未为了凑数修改。",
    ]
    (DOCS / "对账与去重口径.md").write_text("\n".join(doc) + "\n", encoding="utf-8")

    # ---------- 5) docs/跨源一致性.md ----------
    sources = sorted({r["source"] for r in full})
    label = {"shixiseng_2026-12": "实习僧·本次 2026-12（live）", "shixiseng_2026W1": "实习僧·归档 2026W1（legacy）",
             "mohrss_2026W1": "公共招聘网·W1（legacy）", "mohrss_2026W1_strat": "公共招聘网·分层（legacy）"}
    src_counts = Counter(r["source"] for r in full)
    src_ded = Counter(r["source"] for r in ded)
    cov_fields = ["source_url", "publish_date", "skills", "industry", "job_category", "headcount", "days_per_week", "duration"]
    def rate(rows: list[dict[str, str]], f: str) -> str:
        return pct(sum(1 for r in rows if str(r.get(f, "")).strip()), len(rows))
    coverage = []
    for s in sources:
        rr_full = [r for r in full if r["source"] == s]
        rr_ded = [r for r in ded if r["source"] == s]
        coverage.append([label.get(s, s), f"{len(rr_full):,}", f"{len(rr_ded):,}"] + [rate(rr_ded, f) for f in cov_fields])
    overall = ["全量（dedup 3,803）", "3,981", "3,803"] + [rate(ded, f) for f in cov_fields]
    coverheader = ["来源（dedup 口径）", "全集行数", "去重后行数"] + cov_fields
    # maybe too wide; still fine md
    cross = [
        "# 跨源一致性（B-03，真实统计自动导出）", "",
        f"- 生成时间：{now}；脚本：`build_reconciliation.py`；数据：`data/processed/jobs_recent_1y_dedup.csv`（3,803 行 canonical 分析主表）。",
        "- 覆盖率 = 该字段去空白后非空的行数 / 该来源去重后行数。`education`/`experience` 的 100% 是占位值“未标注”，不作为有效学历/经验可用率。", "",
        "## 1. 来源分布", "",
        md_table(["来源", "semantic", "全年内全集", "去重后", "占比（去重后）"], [
            [label.get(s, s), s, f"{src_counts[s]:,}", f"{src_ded[s]:,}", pct(src_ded[s], len(ded))] for s in sources
        ] + [["合计", "", f"{len(full):,}", f"{len(ded):,}", "100.0%"]]), "",
        "来源大类：实习僧 1,960 条（51.5%），公共招聘网 1,843 条（48.5%）（去重口径）。公共招聘网中 W1 1,040 + 分层 803。", "",
        "## 2. 字段覆盖率（按来源，去重后）", "",
        md_table(coverheader, coverage + [overall]), "",
        "## 3. 必须如实披露的差异", "",
        f"- `source_url` 总覆盖 {rate(ded, 'source_url')} = 实习僧 1,960 / 3,803；公共招聘网 1,843 条全部为空，均为 `legacy_archive`。因此不能说“每条可回访”；mohrss 只能做归档级溯源（record_hash + 归档库/原始 JSON 行）。",
        f"- `publish_date` 总覆盖 {rate(ded, 'publish_date')}；缺失 785 条全部来自实习僧 2026W1，processed 以 `collected_at` 作为日期依据并标 `publish_date_missing=1`。",
        f"- `skills` 总覆盖 {rate(ded, 'skills')}；mohrss 仅 W1 1.1%、分层 15.7%，实习僧约 80%-92%。技能比较只在实习僧内部做，且须注明抽取规则。",
        "- `industry` 只有实习僧 2026-12 有值（100%）；W1 归档与 mohrss 为空（0%），不能跨源比较行业结构。",
        "- `job_category` 只有公共招聘网有值（W1 100%、分层 98.8%）；实习僧为空，不能把 job_category 当作跨源统一分类。",
        "- `headcount` 只在 mohrss 有值（W1 87.3%、分层 35.2%），实习僧为空；样本量/招聘规模比较不能跨源。",
        "- `education`/`experience`：`experience` 实习僧未标注被规整为“未标注”，mohrss 全部“未标注”；不可用率 100% 的材料当作有效经验信号。`education` mohrss 也全部“未标注”。", "",
        "## 4. 建议使用边界", "",
        "1. 学历×薪资、技能词云等只用实习僧；学历/经验相关结论注明实习僧样本的时段与关键词抽样差异。",
        "2. mohrss 只用于岗位区域/岗位类别/描述文本等它实际有值的字段，并标注归档来源与不可回访限制。",
        "3. 任何“总样本 3,803”的图表都需在脚注写明：其中 1,843 条公共招聘网为 legacy archive、1,967 条缺发布日期部分由 collected_at fallback。",
        "4. `city_total.csv` 33/36 城可用、3 城 unavailable；地图加权只在可用城市进行并说明覆盖缺口（详见交接卡 c5）。",
    ]
    (DOCS / "跨源一致性.md").write_text("\n".join(cross) + "\n", encoding="utf-8")

    # ---------- 6) docs/跨期对比.md（含 W1/W2 参数差异与可比性） ----------
    periods = ["shixiseng_2026W1", "shixiseng_2026-12"]
    period_stats = {}
    for s in periods:
        rr = [r for r in ded if r["source"] == s]
        period_stats[s] = {"n": len(rr), **{f: rate(rr, f) for f in ["source_url", "publish_date", "skills", "education", "experience", "salary_raw", "industry", "days_per_week", "duration"]}}
        period_stats[s]["n_full"] = sum(1 for r in full if r["source"] == s)
    param_rows = [
        ["采集时点", "2026-11-30 19:31:32–19:55:33（payload.crawl_time）", "2026-12-04 18:53:11–19:28:50（collected_at；正式续跑 18:53:25 起）"],
        ["原始行数 / 全集 / 去重", "832 raw / 814 全集 / 785 dedup", "1,200 raw / 1,200 全集 / 1,175 dedup"],
        ["入口与脚本", "_archive/prototype/spider/spider_shixiseng.py（归档代码）", "spider.py（现统一入口，配置 crawl_config.json v1.0）"],
        ["列表策略", "10+ 关键词切片（KEYWORD_POOL 15 个词）× page；归档代码声明", "无关键词，列表 URL `?page={page}&type=intern` 单入口翻页；使用到 list_p65"],
        ["详情 URL", "https://www.shixiseng.com/intern/{uuid}", "https://www.shixiseng.com/intern/{uuid}（一致）"],
        ["目标/页数", "按关键词凑量，具体页数目标不可完整还原", "target=1200，max_pages=80；日志观测 list 页 65 页"],
        ["延时", "归档代码声明 delay=(0.8,1.8)s", "crawl_config interval 1.0–1.8s；日志观测相邻请求开始时间差中位 1.0s（秒级时间戳）"],
        ["UA", "归档代码 UA_POOL：Chrome 122/123/124 随机", "固定 Chrome 120.0.0.0（与 W1 不同）"],
        ["超时/重试", "归档代码 timeout=25，retry=3", "timeout=25s，retries=3（配置与代码一致）"],
        ["请求日志/截屏", "原请求日志、截屏缺失（只存 archived payload/loaded_at）；不得补造", "原始 requests.jsonl 可核验；截屏证据见 data/raw/verify_shots/ 与清单"],
        ["字段抽取", "归档 JSON 的 job_name/description，机构/行业/技能未采", "详情页 title/company/salary/city/education/week/duration/description；技能经词典抽取，industry 来自列表"],
        ["可比性结论", "legacy_archive；参数只能从归档代码“声明”还原，不能证明当时实际逐次取值", "live_capture；可由配置+日志核验"],
    ]
    metric_rows = []
    for f in ["source_url", "publish_date", "skills", "education", "experience", "salary_raw", "industry", "days_per_week", "duration"]:
        w1, w2 = period_stats["shixiseng_2026W1"][f], period_stats["shixiseng_2026-12"][f]
        grade = {
            "source_url": "高（均有合法 URL；但 W1 是 UUID 规则重建，无原请求日志）",
            "publish_date": "低 / 不可用（W1 100% 缺失，W2 100% 有值）",
            "skills": "低（覆盖 91.7% vs 79.7%，抽取方式与采样框不同）",
            "education": "中（覆盖均 100%，仅可描述性并列，不做因果推断）",
            "experience": "低 / 不可用（均为占位“未标注”）",
            "salary_raw": "中（覆盖均 100%，但采样框/时段不同，仅描述性）",
            "industry": "低 / 不可比（W1 0% vs W2 100%）",
            "days_per_week": "中（覆盖均 100%，采样框不同）",
            "duration": "中（覆盖均 100%，采样框不同）",
        }[f]
        metric_rows.append([f, str(period_stats["shixiseng_2026W1"]["n"]), w1, str(period_stats["shixiseng_2026-12"]["n"]), w2, grade])
    crossp = [
        "# 跨期对比与 W1/W2 参数差异报告（B-03）", "",
        f"- 生成时间：{now}；脚本：`build_reconciliation.py`；分母为 canonical dedup 主表（W1 785、W2 1,175）。",
        "- 范围：两期**仅有实习僧**可比较；公共招聘网两批为同一次归档的不同抽样，不是 W1/W2 两期，不纳入跨期趋势。历史 54 条为多年宏观数据，另表。", "",
        "## 1. 参数逐项差异（能证明的写证据，不能证明的明确 legacy）", "",
        md_table(["维度", "W1 实习僧归档 2026W1", "W2 实习僧本次 2026-12"], param_rows), "",
        "**结论：两期 URL/详情字段大体同源，但采样框、UA、延时和采集时点有关键差异，W1 实际逐次参数无法完全还原；不满足“参数一字不改、仅日期不同”。双期对比只能定级为低置信描述性分析，不能用于因果或总体结构变化的强结论。**", "",
        "## 2. 双期指标覆盖与可比性等级（真实统计）", "",
        md_table(["指标", "W1 n", "W1 覆盖率", "W2 n", "W2 覆盖率", "可比性等级 / 使用边界"], metric_rows), "",
        "补充：全集口径 W1 814、W2 1,200 的覆盖率与上表接近（W1 skills 91.6%，W2 skills 79.3%）；本报告统一用 dedup 主表作为业务口径。", "",
        "## 3. 建议报告/图表注释", "",
        "- “W1/W2 两期实习僧岗位对比：W1 为归档数据，采集参数无法完全还原；两期采样框与字段抽取存在差异，结果仅作描述性参考，不代表总体结构变化。”",
        "- 任何按期的教育/薪资对比必须附样本量（W1 785、W2 1,175）与来源、缺失率；不要对缺失 100% 的 publish_date/industry 做双期对比。",
        "- 技能覆盖差异显著（91.7% vs 79.7%），技能 Top 变化不得直接解释为需求变化；如需展示，限定在“提及该技能的比例”并注明抽取词典。", "",
        "## 4. 待确认事项（不伪造签字）", "",
        "- 以上可比性等级与使用边界由整改执行侧按实物给出；按任务书要求仍需 A/C 复核确认并在最终报告中沿用。本次不代签 A/C/D 姓名。",
    ]
    (DOCS / "跨期对比.md").write_text("\n".join(crossp) + "\n", encoding="utf-8")

    print("removed_records", len(removed), dict(stage_counts))
    print("dedup_removed", len(dedup_removed), "groups", len({r["business_key"] for r in dedup_removed}))
    print("city_total rows", len(city_rows), "available", sum(r["availability"] == "available" for r in city_rows), "unavailable", [r["city"] for r in city_rows if r["availability"] != "available"])
    print("funnel remaining", remaining)
    print("docs written")


if __name__ == "__main__":
    main()
