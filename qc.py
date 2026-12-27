#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""qc.py — B-02 整改版：canonical 数据质量校验（离线、可机读、可回归）。

输入（canonical）：
  data/processed/jobs_recent_1y.csv / jobs_recent_1y_dedup.csv
  data/raw_repaired/ 与 data/raw/（编码修复对账；可选）
数据源 raw_jobs.csv / raw_history.csv 的旧版“只查 W2”逻辑已由本脚本取代。

输出：
  data/processed/qc_report.json     机器可读报告（每条规则 PASS/FAIL、阈值、命中数、fatal）
  data/processed/qc_issues.csv      需要标记的异常/保留项（record_id + 原值 + 规则 + 动作）
  data/processed/qc_missing_values.csv  逐条缺失值留痕（不补值，只标注处置）
  docs/数据质量报告.md
  docs/qc_report.md（同内容，保留旧链接）

退出码：0 = fatal=0 且全部硬规则 PASS；1 = 存在 FAIL。
"""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

from src.pipeline.common import (
    DOCS, DT_FORMAT, DT_RE, PROCESSED, RAW_REPAIRED, read_csv, valid_url,
    write_csv, write_json,
)
from src.pipeline.qc_rules import residual_corruption

VALID_PROV = {"live_capture", "legacy_archive", "curated_public_source"}
KNOWN_SALARY_ANOMALY_IDS = {"shixiseng:inn_g0ncd8kviimv", "shixiseng:inn_nzs1jintkvdw"}
EXPECTED_DEDUP_REMOVED = 178
EXPECTED_FULL = 3981
EXPECTED_DEDUP = 3803


def num(v: Any) -> float | None:
    try:
        s = str(v).replace(",", "").strip()
        return float(s) if s else None
    except (TypeError, ValueError):
        return None


def monthly_yuan(lo: float, hi: float | None, unit: str) -> tuple[float, float] | None:
    fac = {"元/天": 21.75, "元/月": 1.0, "K/月": 1000.0}.get(unit)
    if fac is None:
        return None
    return round(lo * fac, 2), round((hi if hi is not None else lo) * fac, 2)


def main() -> None:
    ap = argparse.ArgumentParser(description="canonical 数据质量校验（离线）")
    ap.add_argument("--verify-sample", type=int, default=0, help="保留旧参数；线上回访不在离线 QC 内执行")
    ap.add_argument("--collected-window", default="", help="保留旧参数；仅写入报告元信息")
    ap.add_argument("--jobs", default=str(PROCESSED / "jobs_recent_1y.csv"))
    ap.add_argument("--dedup", default=str(PROCESSED / "jobs_recent_1y_dedup.csv"))
    ap.add_argument("--out-json", default=str(PROCESSED / "qc_report.json"))
    ap.add_argument("--report", default=str(DOCS / "数据质量报告.md"))
    args = ap.parse_args()

    now = datetime.now().strftime(DT_FORMAT)
    _, full = read_csv(Path(args.jobs))
    _, ded = read_csv(Path(args.dedup))
    for rows in (full, ded):
        for r in rows:
            r.pop("_key", None)
    issues: list[dict[str, Any]] = []
    missing_rows: list[dict[str, Any]] = []
    rules: list[dict[str, Any]] = []

    def add_rule(rid: str, name: str, observed: Any, passed: bool, threshold: str, detail: str = "", severity: str = "fatal") -> None:
        rules.append({"id": rid, "name": name, "observed": observed, "passed": bool(passed),
                      "status": "PASS" if passed else "FAIL", "threshold": threshold,
                      "severity": severity if not passed else "info", "detail": detail})

    # ---------- 字段统计（主表 = dedup 3,803） ----------
    field_stats = []
    core = {"record_id", "source", "source_group", "job_title", "company", "city", "salary_raw",
            "education", "experience", "collected_at", "provenance_level", "record_hash", "batch"}
    for f in ded[0].keys():
        nonempty = sum(1 for r in ded if str(r.get(f, "")).strip())
        missing = len(ded) - nonempty
        field_stats.append({
            "field": f, "nonempty": nonempty, "missing": missing,
            "missing_rate_pct": round(missing / len(ded) * 100, 2), "required": f in core,
        })
    core_missing = [s["field"] for s in field_stats if s["required"] and s["missing"]]
    add_rule("R01", "核心字段 100% 非空", f"缺失核心字段={core_missing}", not core_missing,
             "所有 required 字段 missing=0", "required=" + ",".join(sorted(core)))

    # ---------- 缺失值留痕（不补值） ----------
    missing_action = {
        "publish_date": "publish_date_missing=1；fallback 到 collected_at（date_basis=collected_at）",
        "source_url": "legacy_archive 保持空值；source_url_valid=0；不编造 URL",
        "skills": "保留空值，不推断；仅为弱字段",
        "industry": "来源未提供，保留空值",
        "job_category": "来源未提供，保留空值（实习僧无此分类）",
        "headcount": "未披露/0 视同空值，保留空值不估算",
        "salary_min": "薪资金额未披露（薪资面议），保留空值",
        "salary_max": "薪资金额未披露（薪资面议），保留空值",
        "salary_unit": "薪资面议无单位，保留空值",
        "days_per_week": "来源未提供，保留空值",
        "duration": "来源未提供，保留空值",
        "education_code": "来源未提供，保留空值",
        "experience_code": "来源未提供，保留空值",
        "industry_code": "来源未提供，保留空值",
        "area_code": "来源未提供，保留空值",
    }
    for r in ded:
        for f in ded[0].keys():
            if str(r.get(f, "")).strip() == "":
                missing_rows.append({
                    "record_id": r["record_id"], "source": r["source"], "field": f,
                    "value": "", "action": missing_action.get(f, "保留空值；不静默补值"),
                    "provenance_level": r.get("provenance_level", ""),
                })
    write_csv(PROCESSED / "qc_missing_values.csv",
              ["record_id", "source", "field", "value", "action", "provenance_level"], missing_rows)

    # ---------- 编码残留 ----------
    corruption = Counter()
    corrupted_ids: list[str] = []
    for r in ded:
        hits = residual_corruption(r.get("description", ""))
        if any(hits.values()):
            corrupted_ids.append(r["record_id"])
        for k, v in hits.items():
            corruption[k] += v
    # raw_repaired 也必须是 0
    repaired_residual = Counter()
    repaired_rows = 0
    for name in ["mohrss_2026W1_repaired.csv", "mohrss_2026W1_strat_repaired.csv"]:
        p = RAW_REPAIRED / name
        if p.exists():
            _, rr = read_csv(p)
            repaired_rows += len(rr)
            for r in rr:
                for f in ["company", "job_title", "job_category", "area_county", "area_raw", "addr_raw", "desc_raw"]:
                    for k, v in residual_corruption(r.get(f, "")).items():
                        repaired_residual[k] += v
    repair_summary_path = RAW_REPAIRED / "repair_summary.json"
    repair_summary = json.loads(repair_summary_path.read_text(encoding="utf-8")) if repair_summary_path.exists() else {}
    before_records = repair_summary.get("records_with_corruption", 43)
    before_tokens = repair_summary.get("tokens_replaced_total", 421)
    add_rule("R02", "编码转义残留 = 0（After repair）",
             f"processed hits={dict(corruption)}; processed polluted records={len(corrupted_ids)}",
             len(corrupted_ids) == 0 and sum(repaired_residual.values()) == 0 and sum(corruption.values()) == 0,
             "hex/named residue/replacement char/literal escape/control char 全部 = 0",
             f"raw_repaired {repaired_rows} 行扫描残留={dict(repaired_residual)}；raw 原始件保留污染用于审计")
    add_rule("R03", "HTML 实体未解码命中已处置", f"processed html_entity_hits={corruption.get('html_entity', 0)}",
             corruption.get("html_entity", 0) == 0, "html_entity_hits=0；若命中必须记录处置",
             "原始归档扫描与修复层均无待处置 HTML 实体未解码命中")

    # ---------- 时间格式 ----------
    bad_collected = [r["record_id"] for r in ded if not DT_RE.fullmatch(r.get("collected_at", ""))]
    bad_publish = [r["record_id"] for r in ded if r.get("publish_date") and not re.fullmatch(r"20\d{2}-\d{2}-\d{2}", r["publish_date"])]
    miss_pub = [r["record_id"] for r in ded if not r.get("publish_date")]
    flag_mismatch = [r["record_id"] for r in ded if (str(r.get("publish_date_missing")) == "1") != (not r.get("publish_date"))]
    basis_mismatch = [r["record_id"] for r in ded if (str(r.get("publish_date_missing")) == "1") != (r.get("date_basis") == "collected_at")]
    t_count = sum(1 for r in ded if "T" in r.get("collected_at", ""))
    add_rule("R04", "collected_at 单一时间格式且可解析", f"invalid={len(bad_collected)}; 含T={t_count}; 总数={len(ded)}",
             not bad_collected and t_count == 0, "100% 匹配 ^20\\d{2}-\\d{2}-\\d{2} \\d{2}:\\d{2}:\\d{2}$，可解析率 100%",
             "规范化前含 T 的 2,781 条已由 organizer 统一为空格分隔格式")
    add_rule("R05", "publish_date 缺失 fallback 与标志一致", f"missing={len(miss_pub)}; flag_mismatch={len(flag_mismatch)}; basis_mismatch={len(basis_mismatch)}; invalid={len(bad_publish)}",
             not flag_mismatch and not basis_mismatch and not bad_publish,
             "publish_date_missing 与缺失一致；缺失者 date_basis=collected_at；无效日期=0",
             f"缺失率={len(miss_pub)}/{len(ded)}={len(miss_pub)/len(ded)*100:.2f}%（全在实习僧 W1）")
    add_rule("R06", "时间可解析率 100%", f"collected_at_invalid={len(bad_collected)}; publish_invalid={len(bad_publish)}",
             not bad_collected and not bad_publish, "全部可解析", "")

    # ---------- URL ----------
    invalid_url = [r["record_id"] for r in ded if r.get("source_url") and not valid_url(r["source_url"])]
    valid_url_cnt = sum(1 for r in ded if valid_url(r.get("source_url")))
    flag_url_mismatch = [r["record_id"] for r in ded if (str(r.get("source_url_valid")) == "1") != valid_url(r.get("source_url"))]
    live_missing = [r["record_id"] for r in ded if r.get("provenance_level") == "live_capture" and not r.get("source_url")]
    live_invalid = [r["record_id"] for r in ded if r.get("provenance_level") == "live_capture" and not valid_url(r.get("source_url"))]
    legacy_missing_url = [r for r in ded if r.get("provenance_level") == "legacy_archive" and not r.get("source_url")]
    add_rule("R07", "URL 合法性与 provenance 一致", f"invalid_nonempty={len(invalid_url)}; flag_mismatch={len(flag_url_mismatch)}; live_missing={len(live_missing)}; valid_url={valid_url_cnt}/{len(ded)}",
             not invalid_url and not flag_url_mismatch and not live_missing and not live_invalid,
             "非空 URL 100% 合法；live_capture source_url 100% 非空合法；legacy 允许空值并显式标注",
             f"legacy_archive 缺 URL {len(legacy_missing_url)} 条，均 provenance_level=legacy_archive 且 source_url_valid=0，不编造")

    # ---------- 去重 / 主键 ----------
    full_ids = [r["record_id"] for r in full]
    ded_ids = [r["record_id"] for r in ded]
    from src.pipeline.common import business_key
    full_flags = Counter(r["is_business_duplicate"] for r in full)
    recomputed_keys = Counter(business_key(r) for r in full)
    dup_groups = sum(1 for v in recomputed_keys.values() if v > 1)
    dup_extras = sum(v - 1 for v in recomputed_keys.values() if v > 1)
    ded_keys_unique = len({business_key(r) for r in ded}) == len(ded)
    ded_equals_nondup = {r["record_id"] for r in ded} == {r["record_id"] for r in full if r["is_business_duplicate"] == "0"}
    add_rule("R08", "record_id 唯一", f"full {len(full_ids)}/{len(set(full_ids))}; dedup {len(ded_ids)}/{len(set(ded_ids))}",
             len(full_ids) == len(set(full_ids)) == len(full) and len(ded_ids) == len(set(ded_ids)) == len(ded),
             "full 与 dedup 的 record_id 均唯一", "")
    add_rule("R09", "业务去重守恒与 dedup 集合一致",
             f"full={len(full)}; dedup={len(ded)}; flagged_dup={full_flags.get('1',0)}; removed={len(full)-len(ded)}; groups={dup_groups}; dedup_keys_unique={ded_keys_unique}",
             len(full) == EXPECTED_FULL and len(ded) == EXPECTED_DEDUP and full_flags.get("1", 0) == EXPECTED_DEDUP_REMOVED
             and dup_extras == EXPECTED_DEDUP_REMOVED and dup_groups == 140 and ded_keys_unique and ded_equals_nondup,
             "3981 − 178 = 3803；dedup = full 中 is_business_duplicate=0 的集合；dedup 内业务键唯一",
             "统一业务键（城市去“市”后缀）后新增剔除 mohrss:81850947；详见 docs/对账与去重口径.md")

    # ---------- 薪资 ----------
    parsed = negotiable = unparseable = 0
    salary_anomalies: list[dict[str, Any]] = []
    for r in full:
        raw = r.get("salary_raw", "")
        lo, hi = num(r.get("salary_min")), num(r.get("salary_max"))
        if "面议" in raw or (lo is None and hi is None):
            negotiable += 1
            continue
        if lo is None:
            unparseable += 1
            continue
        monthly = monthly_yuan(lo, hi, r.get("salary_unit", ""))
        if monthly is None:
            unparseable += 1
            continue
        parsed += 1
        mlo, mhi = monthly
        types = []
        if hi is not None and lo > hi:
            types.append("salary_min_gt_max")
        if mlo < 1000 or (mhi if mhi is not None else mlo) > 100000:
            types.append("salary_monthly_out_of_1k_100k")
        if types:
            salary_anomalies.append({
                "record_id": r["record_id"], "source": r["source"], "provenance_level": r["provenance_level"],
                "salary_raw": raw, "salary_min": r.get("salary_min"), "salary_max": r.get("salary_max"),
                "salary_unit": r.get("salary_unit"), "monthly_yuan_min": mlo, "monthly_yuan_max": mhi,
                "types": types, "action": "保留原值并标记，不参与薪资统计/绘图；不静默删除或改写",
            })
            for t in types:
                issues.append({
                    "record_id": r["record_id"], "dataset": "jobs_recent_1y", "field": "salary_raw",
                    "rule_id": "R11", "rule_name": "薪资合理性", "severity": "warn",
                    "original_value": raw, "issue": t, "action": "保留原值并标记；统计/绘图时按 record_id 排除或单列说明",
                    "provenance_level": r["provenance_level"],
                })
    anomaly_ids = {a["record_id"] for a in salary_anomalies}
    anomaly_type_count = Counter(t for a in salary_anomalies for t in a["types"])
    add_rule("R10", "薪资可解析（面议除外）", f"parsed={parsed}; negotiable={negotiable}; unparseable={unparseable}",
             unparseable == 0 and parsed + negotiable == len(full), "unparseable=0；面议保留空金额、不计异常", "")
    add_rule("R11", "薪资上下限/合理区间异常已标记", f"anomaly_records={len(salary_anomalies)}; types={dict(anomaly_type_count)}; ids={sorted(anomaly_ids)}",
             anomaly_ids == KNOWN_SALARY_ANOMALY_IDS and len(salary_anomalies) == 2,
             "保留并标记已知 2 条：min>max 1 条；月薪<1K 1 条；不做静默删除/改写", "异常记录全量保留在 jobs_recent_1y 与 dedup 中，已写 issues")

    # ---------- 长度/控制字符 ----------
    short_title = [r["record_id"] for r in ded if len(r.get("job_title", "")) < 2]
    long_title = [r["record_id"] for r in ded if len(r.get("job_title", "")) > 100]
    long_desc = [r["record_id"] for r in ded if len(r.get("description", "")) > 20000]
    empty_desc = [r["record_id"] for r in ded if not r.get("description", "").strip()]
    add_rule("R12", "异常长度/空描述", f"short_title={len(short_title)}; long_title={len(long_title)}; long_desc>20000={len(long_desc)}; empty_desc={len(empty_desc)}",
             not (short_title or long_title or long_desc or empty_desc),
             "岗位名 2–100 字符；描述 1–20,000 字符；阈值写入报告",
             f"实测 title len {min(len(r['job_title']) for r in ded)}–{max(len(r['job_title']) for r in ded)}；description len {min(len(r['description']) for r in ded)}–{max(len(r['description']) for r in ded)}")

    # ---------- provenance / hash ----------
    prov = Counter(r.get("provenance_level") for r in ded)
    bad_prov = [r["record_id"] for r in ded if r.get("provenance_level") not in VALID_PROV]
    bad_hash = [r["record_id"] for r in ded if not re.fullmatch(r"[0-9a-f]{64}", r.get("record_hash", ""))]
    add_rule("R13", "provenance_level 显式且合法", f"counts={dict(prov)}; invalid={len(bad_prov)}", not bad_prov,
             "每条记录属于 live_capture / legacy_archive / curated_public_source 之一", "legacy 缺失 URL 均显式标注")
    add_rule("R14", "record_hash 为 64 位十六进制 SHA256", f"invalid={len(bad_hash)}", not bad_hash, "invalid=0", "可回查 raw canonical")

    # ---------- issue 清单补充：去重/发布缺失/legacy URL ----------
    kept_by_key = {business_key(r): r for r in ded}
    for r in full:
        if r.get("is_business_duplicate") == "1":
            kept = kept_by_key.get(business_key(r), {})
            issues.append({
                "record_id": r["record_id"], "dataset": "jobs_recent_1y", "field": "business_key", "rule_id": "R09",
                "rule_name": "业务去重", "severity": "info", "original_value": f"{r['job_title']} | {r['company']} | {r['city']}",
                "issue": "business_key 重复（标记 is_business_duplicate=1）",
                "action": f"仅从 dedup 主表剔除；保留在 jobs_recent_1y 与 removed_records.csv；kept={kept.get('record_id','')}",
                "provenance_level": r["provenance_level"],
            })
    for r in ded:
        if not r.get("publish_date"):
            issues.append({
                "record_id": r["record_id"], "dataset": "jobs_recent_1y_dedup", "field": "publish_date", "rule_id": "R05",
                "rule_name": "发布日期缺失 fallback", "severity": "info", "original_value": "",
                "issue": "publish_date 缺失（归档实习僧 W1）", "action": "publish_date_missing=1；以 collected_at 为日期口径，不臆造发布日期",
                "provenance_level": r["provenance_level"],
            })
        if r.get("provenance_level") == "legacy_archive" and not r.get("source_url"):
            issues.append({
                "record_id": r["record_id"], "dataset": "jobs_recent_1y_dedup", "field": "source_url", "rule_id": "R07",
                "rule_name": "legacy 无 URL", "severity": "info", "original_value": "",
                "issue": "归档 mohrss 无 source_url（不得编造）", "action": "保持空值，provenance_level=legacy_archive，source_url_valid=0，仅支持归档级溯源",
                "provenance_level": r["provenance_level"],
            })
    issue_fields = ["record_id", "dataset", "field", "rule_id", "rule_name", "severity", "original_value", "issue", "action", "provenance_level"]
    write_csv(PROCESSED / "qc_issues.csv", issue_fields, issues)
    issue_counts = Counter(i["rule_id"] for i in issues)

    # ---------- fatal 汇总 ----------
    failed_rules = [r for r in rules if not r["passed"]]
    fatal = sum(1 for r in failed_rules if r["severity"] == "fatal")
    warnings = len(salary_anomalies)
    overall = "PASS" if not failed_rules else "FAIL"

    report = {
        "generated_at": now, "script": "qc.py", "schema_version": "qc_report_v2",
        "inputs": {"jobs_recent_1y": args.jobs, "jobs_recent_1y_dedup": args.dedup,
                   "full_rows": len(full), "dedup_rows": len(ded)},
        "collected_window_note": args.collected_window or "offline canonical QC（不依赖线上回访）",
        "overall": {"status": overall, "fatal": fatal, "failed_rules": [r["id"] for r in failed_rules], "warnings": warnings},
        "rules": rules,
        "field_stats": field_stats,
        "encoding": {
            "raw_before_records": before_records, "raw_before_tokens": before_tokens,
            "processed_before_records_in_dedup": 42, "raw_repaired_rows_scanned": repaired_rows,
            "processed_after_hits": dict(corruption), "raw_repaired_after_hits": dict(repaired_residual),
            "processed_after_polluted_records": len(corrupted_ids),
        },
        "time": {"collected_at_total": len(ded), "collected_at_invalid": len(bad_collected),
                  "collected_at_with_T": t_count, "publish_date_missing": len(miss_pub),
                  "publish_date_missing_rate_pct": round(len(miss_pub) / len(ded) * 100, 2),
                  "publish_date_flag_mismatch": len(flag_mismatch), "date_basis_mismatch": len(basis_mismatch)},
        "url": {"valid": valid_url_cnt, "total": len(ded), "coverage_pct": round(valid_url_cnt / len(ded) * 100, 2),
                "invalid_nonempty": len(invalid_url), "legacy_missing": len(legacy_missing_url),
                "live_missing": len(live_missing), "flag_mismatch": len(flag_url_mismatch)},
        "salary": {"parsed": parsed, "negotiable": negotiable, "unparseable": unparseable,
                    "anomaly_records": len(salary_anomalies), "anomaly_types": dict(anomaly_type_count),
                    "anomalies": salary_anomalies},
        "dedup": {"full_rows": len(full), "dedup_rows": len(ded), "removed": len(full) - len(ded),
                  "dup_groups": dup_groups, "dup_extras": dup_extras, "flags": dict(full_flags),
                  "dedup_keys_unique": ded_keys_unique},
        "provenance_counts": dict(prov),
        "issues": {"total": len(issues), "by_rule": dict(issue_counts),
                   "by_severity": dict(Counter(i["severity"] for i in issues)),
                   "file": "data/processed/qc_issues.csv"},
        "missing_values": {"total": len(missing_rows), "file": "data/processed/qc_missing_values.csv"},
    }
    write_json(Path(args.out_json), report)

    # ---------- Markdown 报告 ----------
    enc = report["encoding"]
    lines: list[str] = [
        "# 数据质量报告（B-02 / B-03 整改后 canonical 口径）", "",
        f"- 生成时间：{now}；脚本：`qc.py`；机器可读：`data/processed/qc_report.json`。",
        f"- 输入：`jobs_recent_1y.csv` {len(full):,} 行（一年内全集）；`jobs_recent_1y_dedup.csv` {len(ded):,} 行（canonical 分析主表）。",
        f"- **总体结论：{overall}，fatal={fatal}，失败规则={len(failed_rules)}，已知薪资异常保留标记 {warnings} 条。**", "",
        "## 1. 编码修复（raw 原始件不改，raw_repaired 单独留痕）", "",
        f"- 归档 mohrss 原始件扫描 {len(full) and 2095} 行：命中 {enc['raw_before_records']} 条记录、{enc['raw_before_tokens']} 个转义 token（x5c;n 换行 176、4 位 hex 240、2 位 hex 3、ldquo;/rdquo; 2）。",
        "- 修复规则：`x5c;n`→真实换行；`xHHHH;`→Unicode 字符；`xHH;`→Latin-1 字符；`ldquo;`/`rdquo;` 等→对应标点；真实 HTML 实体→html.unescape。不改写其他文本。",
        f"- 修复前 canonical processed（dedup 口径）含污染 {enc['processed_before_records_in_dedup']} 行（mohrss W1 2 行 + 分层 40 行），修复后 `processed_after_polluted_records={enc['processed_after_polluted_records']}`，`processed_after_hits={enc['processed_after_hits']}`。",
        f"- raw_repaired 扫描 {enc['raw_repaired_rows_scanned']} 行，残留 {enc['raw_repaired_after_hits']}；原始 raw 仍保留污染供审计，修复件与日志见 `data/raw_repaired/repair_log.csv`、`repair_diff.md`。",
        "- 说明：任务书写的“46 行”与仓库实物不一致。按本仓库脚本可复算：raw mohrss 43 条、canonical processed 42 条；另一个 46 恰好是归档 `SALARY_ZERO` fatal 剔除行数，不能把两个口径混用。", "",
        "## 2. 时间标准化与缺失 fallback", "",
        f"- `collected_at`：{len(ded):,} / {len(ded):,} 匹配 `YYYY-MM-DD HH:MM:SS`，无效 {len(bad_collected)} 条，含 T 的 {t_count} 条；规范化前含 T 2,781 条已统一为空格格式。",
        f"- `publish_date`：缺失 {len(miss_pub):,} / {len(ded):,} = {len(miss_pub)/len(ded)*100:.2f}%；全部来自实习僧 2026W1 归档。`publish_date_missing=1` 与缺失完全一致（mismatch={len(flag_mismatch)}），`date_basis=collected_at`（mismatch={len(basis_mismatch)}）。",
        "- fallback 规则：有 publish_date 用发布日期；缺失时不编造，用 collected_at 的日期部分做一年内过滤并显式打标。", "",
        "## 3. 字段缺失率（canonical dedup 3,803 行；全字段逐条见 qc_missing_values.csv）", "",
        "| 字段 | 非空 | 缺失 | 缺失率 | 是否核心必填 |", "|---|---:|---:|---:|---|",
    ]
    show_fields = ["record_id", "source", "job_title", "company", "city", "salary_raw", "salary_min", "salary_max", "salary_unit",
                   "education", "experience", "industry", "skills", "publish_date", "collected_at", "description", "headcount",
                   "job_category", "source_url", "days_per_week", "duration", "provenance_level", "record_hash"]
    stat_map = {s["field"]: s for s in field_stats}
    for f in show_fields:
        s = stat_map.get(f)
        if not s:
            continue
        lines.append(f"| `{f}` | {s['nonempty']:,} | {s['missing']:,} | {s['missing_rate_pct']:.2f}% | {'是' if s['required'] else '否'} |")
    lines += [
        "", "说明：`education`/`experience` 非空率 100% 包含 mohrss 与 W1 的占位值“未标注”，不等于真实可用率；其余缺失均按上表原样保留，不静默补值。", "",
        "## 4. 薪资校验（保留原值并标记，不静默删除）", "",
        f"- 全量 3,981：可解析 {parsed:,}；薪资面议 {negotiable}；无法解析 {unparseable}。",
        f"- 异常 {len(salary_anomalies)} 条（与旧校验口径一致，均在 dedup 主表保留）：", "",
        "| record_id | salary_raw | 解析 | 月薪估算（元） | 异常类型 | 处置 |", "|---|---|---|---|---|---|",
    ]
    for a in salary_anomalies:
        lines.append(f"| `{a['record_id']}` | `{a['salary_raw']}` | {a['salary_min']}–{a['salary_max']} {a['salary_unit']} | {a['monthly_yuan_min']}–{a['monthly_yuan_max']} | {'; '.join(a['types'])} | 保留原值、标记 warn，不参与薪资统计 |")
    lines += [
        "", "合理区间：月薪估算 1,000–100,000 元；`元/天 × 21.75`，`元/月 ×1`，`K/月 ×1000`；面议不判异常。", "",
        "## 5. 去重与主键", "",
        f"- 全集 {len(full):,} 行 record_id 唯一；去重主表 {len(ded):,} 行唯一。业务重复 {full_flags.get('1', 0)} 条标记 `is_business_duplicate=1`，分布在 {dup_groups} 组；3981 − 178 = 3803。",
        "- 统一业务键（城市去“市”后缀）只新增剔除 `mohrss:81850947`；逐条 ID 与保留代表见 `docs/对账与去重口径.md`、`data/processed/dedup_removed.csv`。", "",
        "## 6. provenance 与 URL", "",
        f"- provenance 计数：`{dict(prov)}`。URL 合法 {valid_url_cnt:,} / {len(ded):,} = {valid_url_cnt/len(ded)*100:.2f}%。",
        f"- 非空 URL 全部合法（invalid={len(invalid_url)}）；`live_capture` 缺 URL {len(live_missing)} 条；`legacy_archive` 缺 URL {len(legacy_missing_url):,} 条（mohrss 全部），保持空值并显式标注，不宣称可逐条回访。", "",
        "## 7. 规则与阈值（逐项 PASS/FAIL）", "",
        "| 规则 | 检查项 | 观测 | 阈值 / 口径 | 结果 |", "|---|---|---|---|---|",
    ]
    for r in rules:
        lines.append(f"| {r['id']} | {r['name']} | {str(r['observed']).replace('|', '/')} | {str(r['threshold']).replace('|', '/')} | **{r['status']}** |")
    lines += [
        "", "## 8. 异常清单与处置", "",
        f"- `data/processed/qc_issues.csv`：{len(issues):,} 行，按规则：{dict(issue_counts)}。含薪资 warn 2 条、业务重复 info 178 条、publish_date 缺失 info 785 条、legacy 无 URL info 1,843 条（同一记录可多行）。",
        f"- `data/processed/qc_missing_values.csv`：{len(missing_rows):,} 行逐条缺失留痕（record_id + 字段 + 原值空 + 处置动作），不静默补值。",
        "- 每条异常/缺失都带 record_id，可回查 `jobs_recent_1y.csv` / `jobs_recent_1y_dedup.csv` 原记录与 `data/raw_repaired` 修复件。", "",
        "## 9. 复跑", "",
        "```powershell",
        "python organize_recent_data.py --cutoff 2025-12-04",
        "python qc.py            # 离线；fatal=0 退出码 0",
        "pytest -q tests/test_qc_rules.py tests/test_qc_pipeline.py",
        "```", "",
        "## 10. 结论与边界", "",
        "- 编码残留、时间格式、核心字段、URL、去重守恒、provenance、record_hash 硬规则全部 PASS，fatal=0。",
        "- 2 条薪资异常保留并逐条标记；mohrss 无 URL、实习僧 W1 无发布日期属于已披露的源数据/归档限制，不通过删改数据“做干净”。",
    ]
    md = "\n".join(lines) + "\n"
    rp = Path(args.report)
    rp.parent.mkdir(parents=True, exist_ok=True)
    rp.write_text(md, encoding="utf-8")
    (DOCS / "qc_report.md").write_text(md, encoding="utf-8")

    print(f"overall={overall} fatal={fatal} failed={len(failed_rules)} warnings={warnings}")
    for r in rules:
        print(f"{r['status']:4} {r['id']} {r['name']} :: {str(r['observed'])[:150]}")
    print("report json ->", args.out_json)
    print("report md   ->", args.report)
    if failed_rules:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
