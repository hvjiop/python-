#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B-02｜raw 修复层：仅针对归档 mohrss 的转义污染，生成独立修复件与 diff。

原则：
  * 不覆盖 data/raw/ 的原始 canonical 件；修复件写 data/raw_repaired/。
  * 逐字段 transform，保留原值、修复值、token 统计；未命中记录逐字节不变。
  * 下游 organizer 读取 raw_repaired 的 mohrss 文件，C 层不再二次解码，避免双重处理。
"""
from __future__ import annotations

import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

from src.pipeline.common import (
    DT_FORMAT, ENVELOPE_FIELDS, MANIFEST_SCHEMA_VERSION, NATIVE_FIELDS, RAW,
    RAW_REPAIRED, RAW_SCHEMA_VERSION, record_hash, sha256_file, write_csv, write_json,
)
from src.pipeline.qc_rules import repair_text, residual_corruption

REPAIRED_SCHEMA = "raw_repaired_v2"
TEXT_FIELDS = ["company", "job_title", "job_category", "area_county", "area_raw", "addr_raw", "desc_raw"]
FILES = [
    ("mohrss_2026W1", "mohrss_2026W1_raw.csv", "mohrss_2026W1_repaired.csv"),
    ("mohrss_2026W1_strat", "mohrss_2026W1_strat_raw.csv", "mohrss_2026W1_strat_repaired.csv"),
]
EXTRA = ["source_record_hash", "repair_status", "repair_fields", "repaired_at"]


def main() -> None:
    RAW_REPAIRED.mkdir(parents=True, exist_ok=True)
    repaired_at = datetime.now().strftime(DT_FORMAT)
    log_rows: list[dict[str, Any]] = []
    manifest_files: list[dict[str, Any]] = []
    token_counts = Counter()
    records_with_hits = 0
    records_repaired = 0
    total_rows = 0
    by_file: list[dict[str, Any]] = []

    from src.pipeline.common import read_csv
    for key, src_name, dst_name in FILES:
        native = NATIVE_FIELDS[key]
        fields = ENVELOPE_FIELDS + EXTRA + native
        _, rows = read_csv(RAW / src_name)
        out: list[dict[str, str]] = []
        file_hits = 0
        file_changed_fields = 0
        for r in rows:
            total_rows += 1
            original = {k: r.get(k, "") for k in native}
            fixed = dict(original)
            changed_fields: list[str] = []
            rec_tokens: Counter[str] = Counter()
            row_log_start = len(log_rows)
            for f in TEXT_FIELDS:
                before = original.get(f, "")
                after, stats = repair_text(before)
                if after != before:
                    changed_fields.append(f)
                    rec_tokens.update(stats["by_type"])
                    token_counts.update(stats["by_type"])
                    log_rows.append({
                        "record_id": r["record_id"], "source_file": src_name, "field": f,
                        "original_value": before, "repaired_value": after,
                        "tokens_replaced": stats["total_tokens"],
                        "tokens_by_type": json.dumps(stats["by_type"], ensure_ascii=False, sort_keys=True),
                        "rule": "x5c;n→换行；xHHHH;/xHH;→对应 Unicode/Latin-1 字符；ldquo;/rdquo; 等→对应标点",
                        "repaired_at": repaired_at,
                        "source_record_hash": r["record_hash"],
                    })
                    fixed[f] = after
            hit = bool(changed_fields)
            if hit:
                records_repaired += 1
                file_hits += 1
                file_changed_fields += len(changed_fields)
            # 修复后残留（应为 0；若有则保留并让 QC fatal）
            residual = {f: residual_corruption(fixed[f]) for f in TEXT_FIELDS}
            if any(any(v.values()) for v in residual.values()):
                raise SystemExit(f"修复后仍检测到残留: {r['record_id']} {residual}")
            nr = dict(r)
            nr.update(fixed)
            nr["source_record_hash"] = r["record_hash"]
            nr["record_hash"] = record_hash(nr, native)
            nr["schema_version"] = REPAIRED_SCHEMA
            nr["repair_status"] = "repaired" if hit else "unchanged"
            nr["repair_fields"] = ",".join(changed_fields)
            nr["repaired_at"] = repaired_at if hit else ""
            out.append(nr)
            # 把同一个 repaired_record_hash 回填到本行新增的全部日志
            for lr in log_rows[row_log_start:]:
                lr["repaired_record_hash"] = nr["record_hash"]
        dst = RAW_REPAIRED / dst_name
        write_csv(dst, fields, out)
        manifest_files.append({
            "file": dst_name, "path": f"data/raw_repaired/{dst_name}", "sha256": sha256_file(dst),
            "bytes": dst.stat().st_size, "record_count": len(out),
            "source_file": src_name, "source_sha256": sha256_file(RAW / src_name),
            "records_repaired": file_hits, "fields_repaired": file_changed_fields,
            "provenance_counts": dict(Counter(r["provenance_level"] for r in out)),
            "record_hash_spec": {"algorithm": "sha256", "fields": native},
        })
        by_file.append({"file": dst_name, "rows": len(out), "repaired_records": file_hits, "repaired_fields": file_changed_fields})
        print(f"{dst_name}: rows={len(out)} repaired_records={file_hits}")

    # 回填 repaired_record_hash 给日志（每个记录一个最终 hash）
    hash_by_id = {}
    for x in manifest_files:
        _, rr = read_csv(RAW_REPAIRED / x["file"])
        for r in rr:
            if r["repair_status"] == "repaired":
                hash_by_id[r["record_id"]] = r["record_hash"]
    for lr in log_rows:
        lr["repaired_record_hash"] = hash_by_id.get(lr["record_id"], "")

    log_fields = ["record_id", "source_file", "field", "original_value", "repaired_value",
                  "tokens_replaced", "tokens_by_type", "rule", "repaired_at",
                  "source_record_hash", "repaired_record_hash"]
    write_csv(RAW_REPAIRED / "repair_log.csv", log_fields, log_rows)

    # 修复后残留全量扫描（只有修复件的两个 mohrss 文件；其他源本来就没有该污染）
    residual_after = Counter()
    for x in manifest_files:
        _, rr = read_csv(RAW_REPAIRED / x["file"])
        for r in rr:
            for f in TEXT_FIELDS:
                for k, v in residual_corruption(r.get(f, "")).items():
                    residual_after[k] += v

    summary = {
        "generated_at": repaired_at,
        "repair_schema": REPAIRED_SCHEMA,
        "scope": "仅 data/raw/mohrss_*.csv 的文本字段；不覆盖 raw 原始件；下游只读 raw_repaired，避免双重修复",
        "raw_mohrss_rows_scanned": total_rows,
        "records_with_corruption": records_repaired,
        "fields_repaired": len(log_rows),
        "tokens_replaced_total": int(sum(token_counts.values())),
        "tokens_replaced_by_type": dict(token_counts),
        "residual_after_repair": dict(residual_after),
        "files": by_file,
        "repair_log": "data/raw_repaired/repair_log.csv",
        "note": "审计任务书写的 46 行为近似值；按本仓库实物可复算为 raw 43 行、canonical processed 42 行（40 strat + 2 W1）。以脚本输出为准。",
    }
    write_json(RAW_REPAIRED / "repair_summary.json", summary)
    write_json(RAW_REPAIRED / "MANIFEST.json", {
        "manifest_schema_version": MANIFEST_SCHEMA_VERSION, "schema_version": REPAIRED_SCHEMA,
        "generated_at": repaired_at, "generated_by": "repair_raw.py",
        "files": manifest_files, "repair_log": {"file": "repair_log.csv", "sha256": sha256_file(RAW_REPAIRED / "repair_log.csv"), "rows": len(log_rows)},
        "summary": summary,
    })

    # 可读 diff 摘要（样例）
    lines = ["# raw 编码修复前后对照", "", f"- 生成时间：{repaired_at}",
             f"- 修复规则：x5c;n→换行；xHHHH;/xHH;→对应字符；ldquo;/rdquo; 等→对应标点；真实 HTML 实体→html.unescape",
             f"- 扫描 raw mohrss {total_rows} 行，命中 {records_repaired} 行 / {len(log_rows)} 个字段，共替换 {sum(token_counts.values())} 个 token",
             f"- token 构成：{dict(token_counts)}",
             f"- 修复后残留：{dict(residual_after)}", "",
             "## 样例（最多 8 条）", ""]
    seen = set()
    for lr in log_rows:
        if lr["record_id"] in seen:
            continue
        seen.add(lr["record_id"])
        if len(seen) > 8:
            break
        lines += [f"### {lr['record_id']} · {lr['field']} · {lr['tokens_replaced']} tokens",
                  "修复前：", "", "```text", lr["original_value"][:600], "```", "",
                  "修复后：", "", "```text", lr["repaired_value"][:600], "```", ""]
    (RAW_REPAIRED / "repair_diff.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("summary", {k: summary[k] for k in ["raw_mohrss_rows_scanned", "records_with_corruption", "tokens_replaced_total", "tokens_replaced_by_type", "residual_after_repair"]})


if __name__ == "__main__":
    main()
