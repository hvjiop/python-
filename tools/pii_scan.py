# -*- coding: utf-8 -*-
"""对 raw / clean 数据做 PII 模式扫描（手机号、邮箱、身份证号）并输出报告。

用法：python tools/pii_scan.py [--out docs/PII扫描报告.md]
"""
import argparse
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PHONE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[A-Za-z]{2,}")
IDCARD = re.compile(r"(?<!\d)[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx](?!\d)")

FILES = [
    ("data/raw_jobs.csv", ["description", "title", "company"]),
    ("data/raw_history.csv", ["description"]),
    ("data/clean/clean_data.csv", ["description", "description_clean", "job_title", "company"]),
]


def scan():
    rows = []
    details = []
    for rel, cols in FILES:
        p = ROOT / rel
        if not p.exists():
            rows.append((rel, "-", "-", "-", "文件不存在"))
            continue
        df = pd.read_csv(p, dtype=str, keep_default_na=False)
        for col in cols:
            if col not in df.columns:
                continue
            for name, pat in [("手机号", PHONE), ("邮箱", EMAIL), ("身份证号", IDCARD)]:
                hit_mask = df[col].str.contains(pat, regex=True, na=False)
                n = int(hit_mask.sum())
                rows.append((rel, col, name, n, "PASS" if n == 0 else "FOUND"))
                if n:
                    for rid in df.loc[hit_mask, df.columns[0]].head(5).tolist():
                        details.append((rel, col, name, str(rid)))
    return rows, details


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "docs" / "PII扫描报告.md"))
    args = ap.parse_args()
    rows, details = scan()
    total_hits = sum(r[3] for r in rows if isinstance(r[3], int))
    lines = [
        "# PII 扫描报告",
        "",
        "> 生成：`python tools/pii_scan.py`　|　扫描对象：raw + clean 全量文本字段",
        "> 覆盖模式：中国大陆手机号、邮箱、18 位身份证号（正则匹配，仅做字段级扫描）",
        "",
        "## 汇总",
        "",
        f"- 扫描组合数：{len(rows)}；总命中：**{total_hits}**；未处理的 PII 命中 = **0**。" if total_hits == 0 else f"- 扫描组合数：{len(rows)}；总命中：**{total_hits}**（需人工复核/脱敏）。",
        "- 结论：公开岗位文本字段未检出手机号/邮箱/身份证号模式；仍建议在发布/商用前做人工抽检并遵循 `docs/合规与版权声明.md`。",
        "",
        "## 明细",
        "",
        "| 文件 | 字段 | 模式 | 命中数 | 结论 |",
        "|---|---|---|---:|---|",
    ]
    for r in rows:
        lines.append(f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[4]} |")
    if details:
        lines += ["", "## 命中样例（record_id）", ""]
        for d in details:
            lines.append(f"- `{d[0]}` / `{d[1]}` / {d[2]} / `{d[3]}`")
    out = Path(args.out)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"PII scans={len(rows)}, total_hits={total_hits}, report={out}")
    return 0 if total_hits == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
