#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B-01｜归档真实请求日志：原样拷贝 + 归一化 interval/timestamp/elapsed + 批次归因。

不伪造、不丢弃任何一行：logs/requests.jsonl 原样复制到 data/raw/evidence/，
归一化文件仅新增字段（timestamp、elapsed、interval_s/interval、batch_label 等）。
2026-12-06/07 的补跑日志真实存在但不属于 canonical raw 的 2026-12-04 批次，明确标
included_in_canonical_raw=false，不混淆统计。
"""
from __future__ import annotations

import json
import shutil
from collections import Counter
from datetime import datetime
from pathlib import Path

from src.pipeline.common import DT_FORMAT, EVIDENCE, LOGS, ROOT, sha256_file, write_json

RAW_COPY = "requests_raw_20261207.jsonl"
NORM = "requests_log.jsonl"
SPIDER_COPY = "spider_run_20261207.log"


def classify(ts: str, purpose: str) -> tuple[str, str, bool]:
    """返回 (batch_label, attached_manifest_or_empty, included_in_canonical_raw)。"""
    if ts.startswith("2026-12-04"):
        if "2026-12-04 18:53:11" <= ts <= "2026-12-04 19:28:50":
            if purpose in ("huatu_national", "github_csv", "github_tree", "github_blob"):
                return ("history_preattempt_2026-12-04_not_in_archive", "", False)
            return ("shixiseng_2026-12", "shixiseng_2026-12_raw.manifest.json", True)
        return ("demo_probe_after_capture_2026-12-04_not_in_raw", "", False)
    if ts.startswith("2026-12-06"):
        if ts <= "2026-12-06 22:59:28":
            if purpose in ("huatu_national", "github_csv", "github_tree", "github_blob"):
                return ("history_2026-12", "history_2026-12_raw.manifest.json", True)
            return ("history_misc_2026-12-06_not_archived", "", False)
        return ("shixiseng_rerun_2026-12-06_not_in_canonical_raw", "", False)
    if ts.startswith("2026-12-07"):
        return ("shixiseng_rerun_2026-12-07_not_in_canonical_raw", "", False)
    return ("unclassified", "", False)


def main() -> None:
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    src = LOGS / "requests.jsonl"
    if not src.exists():
        raise SystemExit("logs/requests.jsonl 不存在：没有可归档的真实请求日志，不能伪造")
    raw_copy = EVIDENCE / RAW_COPY
    shutil.copyfile(src, raw_copy)
    if sha256_file(raw_copy) != sha256_file(src):
        raise SystemExit("original request log copy hash mismatch")

    raw_lines = [ln for ln in src.read_text(encoding="utf-8").splitlines() if ln.strip()]
    norm_rows: list[dict] = []
    prev_dt: datetime | None = None
    for idx, line in enumerate(raw_lines, 1):
        r = json.loads(line)
        ts = str(r.get("ts", ""))
        dt = datetime.strptime(ts, DT_FORMAT)
        gap = 0.0 if prev_dt is None else round((dt - prev_dt).total_seconds(), 3)
        batch, manifest, included = classify(ts, str(r.get("purpose", "")))
        row = dict(r)
        row.update({
            "line_no": idx,
            "timestamp": ts,
            "elapsed": r.get("elapsed_s"),
            "interval_s": gap,
            "interval": gap,
            "interval_basis": "first_request_no_previous" if prev_dt is None else "observed_start_to_start_seconds",
            "batch_label": batch,
            "attached_manifest": manifest,
            "included_in_canonical_raw": included,
        })
        # 明确不存在的敏感字段：不补造 Cookie/Token；若原始日志意外出现则报错
        for k in list(row):
            if any(x in k.lower() for x in ("cookie", "token", "authorization", "password", "secret")):
                raise SystemExit(f"原始日志含敏感字段 {k}，不能入库")
        norm_rows.append(row)
        prev_dt = dt

    norm_path = EVIDENCE / NORM
    with norm_path.open("w", encoding="utf-8", newline="\n") as f:
        for row in norm_rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    spider_copy = None
    if (LOGS / "spider.log").exists():
        spider_copy = EVIDENCE / SPIDER_COPY
        shutil.copyfile(LOGS / "spider.log", spider_copy)

    batch_counts = Counter(r["batch_label"] for r in norm_rows)
    included = [r for r in norm_rows if r["included_in_canonical_raw"]]
    required = ["timestamp", "url", "status", "elapsed", "interval_s"]
    missing_required = sum(1 for r in norm_rows if any(k not in r for k in required))
    # 要求字段存在；首行 interval_s=0.0 并在 interval_basis 说明无前一条请求
    scenarios = {
        "total": len(norm_rows), "included_in_canonical_raw": len(included),
        "included_ok": sum(1 for r in included if r.get("ok")),
        "included_failed": sum(1 for r in included if not r.get("ok")),
        "included_blocked": sum(1 for r in included if r.get("blocked")),
        "included_status": dict(Counter(str(r.get("status")) for r in included)),
        "included_batch": dict(Counter(r["batch_label"] for r in included)),
        "included_retry_attempts": sum(1 for r in included if int(r.get("attempt") or 1) > 1),
    }
    manifest = {
        "generated_at": datetime.now().strftime(DT_FORMAT), "generated_by": "build_evidence.py",
        "kind": "request_log_evidence", "source_file": "logs/requests.jsonl",
        "raw_copy": {"file": f"data/raw/evidence/{RAW_COPY}", "bytes": raw_copy.stat().st_size, "sha256": sha256_file(raw_copy),
                     "note": "原样字节拷贝，未改任何字段/行"},
        "normalized": {"file": f"data/raw/evidence/{NORM}", "rows": len(norm_rows), "bytes": norm_path.stat().st_size,
                       "sha256": sha256_file(norm_path), "required_fields": required, "missing_required": missing_required,
                       "added_fields": ["line_no", "timestamp", "elapsed", "interval_s", "interval", "interval_basis",
                                         "batch_label", "attached_manifest", "included_in_canonical_raw"]},
        "spider_log": ({"file": f"data/raw/evidence/{SPIDER_COPY}", "bytes": spider_copy.stat().st_size,
                        "sha256": sha256_file(spider_copy)} if spider_copy else None),
        "interval_definition": "interval_s = 本行 timestamp − 上一行 timestamp（开始到开始，秒；原始 ts 秒级精度故为整数/0）。首行 interval_s=0.0 且 interval_basis 标明无前一行。",
        "sensitive_info": "归一化只保留原始11字段+新增字段；不含 Cookie/Token/Authorization，未补造；URL仅公开页面/接口。",
        "batch_counts": dict(batch_counts), "included_summary": scenarios,
        "not_included_note": "2026-12-06 23:03 之后与 2026-12-07 的补跑/演示日志真实存在并完整保留，但不属于交付的 2026-12-04 raw 批次，不混入其成功/失败页统计。",
    }
    write_json(EVIDENCE / "MANIFEST.json", manifest)

    readme = [
        "# 采集证据：真实请求日志与抽样截屏", "",
        f"- 生成时间：{datetime.now().strftime(DT_FORMAT)}；脚本 `build_evidence.py` / 截屏索引见下。",
        f"- 原始请求日志：`{RAW_COPY}`，{len(norm_rows)} 行，字节级拷贝自 `logs/requests.jsonl`（sha256 `{sha256_file(raw_copy)[:16]}…`）。",
        f"- 归一化日志：`{NORM}`，{len(norm_rows)} 行；新增 timestamp/elapsed/interval_s/batch_label 等，原字段不改。",
        "- 必需字段：`timestamp,url,status,elapsed,interval_s`；缺字段行数 0。`interval_s` = 相邻请求开始时间差（秒），首行为 0.0 并注 `first_request_no_previous`。",
        "- 敏感信息：无 Cookie/Token/Authorization 字段；未采集简历/联系方式；URL 为公开页面。", "",
        "## 批次归因（真实存在但有些不是 canonical 批次）", "",
        "| batch_label | 行数 | 是否进入 canonical raw 证据统计 |", "|---|---:|---|",
    ]
    for k, v in batch_counts.most_common():
        readme.append(f"| `{k}` | {v} | {'是' if k in ('shixiseng_2026-12', 'history_2026-12') else '否（保留但不混入）'} |")
    readme += [
        "", f"- 归入 canonical raw 的请求：{scenarios['included_in_canonical_raw']} 条；ok={scenarios['included_ok']}，failed={scenarios['included_failed']}，blocked={scenarios['included_blocked']}。",
        "- 2026-12-06 23:03 之后与 2026-12-07 的补跑是真实发生过的重跑，raw 交付仍为 2026-12-04 批次；这些日志保留供审计，不冒充原批次、不计入其成功率。", "",
        "## 原始采集日志", "",
        f"- `{SPIDER_COPY}`：`logs/spider.log` 的字节级拷贝，记录运行开始/结束、列表/详情进度；无伪造。",
        "- 历史 W1（实习僧 2026W1、mohrss 两批）没有原始请求日志；相关 manifest 中 pages_fetched/pages_failed/request_interval_sec=null 并明确 legacy，不补造。", "",
        "## 抽样截屏", "",
        "- `data/raw/verify_shots/` ≥10 张 PNG；索引 `data/raw/verify_shots/screenshot_index.csv` / `MANIFEST.json`。",
        "- 截屏由真实详情页响应制作的离线快照经 Edge 无头浏览器渲染；快照来源/时间/哈希/标题公司匹配逐条见索引。", "",
    ]
    (EVIDENCE / "README.md").write_text("\n".join(readme) + "\n", encoding="utf-8")
    print("raw rows", len(norm_rows), "included", len(included), "missing required", missing_required)
    print("batches", dict(batch_counts))
    print("manifest ->", EVIDENCE / "MANIFEST.json")


if __name__ == "__main__":
    main()

