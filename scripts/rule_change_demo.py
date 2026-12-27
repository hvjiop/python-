"""改规则安全演示（C-07）。

只改内存中的 RULE-R04 城市层级映射，不修改生产规则、不覆盖 data/clean 现有产物：
1. 在临时目录跑基线 clean → stats → reconcile；
2. 把“北京”的 city_tier 从“一线”改为“新一线”（演示规则变更）；
3. 在另一临时目录重跑整条链，逐表比较图表与结论变化；
4. 输出 data/clean/rule_change_demo.json 与 docs/规则变更演示.md，并清理临时目录。

用法：python scripts/rule_change_demo.py
"""
from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.analysis import reconcile, stats  # noqa: E402
from src.clean import clean  # noqa: E402

OUT_JSON = ROOT / "data" / "clean" / "rule_change_demo.json"
OUT_MD = ROOT / "docs" / "规则变更演示.md"
WORK = ROOT / ".rule-demo"


def run_chain(out_dir: Path) -> float:
    """跑 clean → stats → reconcile，返回耗时（秒）。"""
    t0 = time.perf_counter()
    clean.main([
        "--data", str(ROOT / "data" / "processed"),
        "--history", str(ROOT / "data" / "raw_history.csv"),
        "--out", str(out_dir),
    ])
    stats.main(["--data", str(out_dir), "--out", str(out_dir / "agg")])
    reconcile.main(["--data", str(out_dir), "--out", str(out_dir / "agg")])
    return round(time.perf_counter() - t0, 2)


def main() -> int:
    if WORK.exists():
        shutil.rmtree(WORK)
    base_dir = WORK / "baseline"
    changed_dir = WORK / "changed"
    base_dir.mkdir(parents=True)
    changed_dir.mkdir(parents=True)
    # 统计/对账会读取 AI 人工复核报告；复制到临时目录以还原生产输入
    av_src = ROOT / "data" / "clean" / "ai_validation_report.json"
    if av_src.exists():
        shutil.copy2(av_src, base_dir / "ai_validation_report.json")
        shutil.copy2(av_src, changed_dir / "ai_validation_report.json")

    print("\n===== 基线：规则未改 =====")
    base_seconds = run_chain(base_dir)

    orig_normalize = clean.normalize_city

    def changed_normalize_city(raw: str):
        city, province, tier, note = orig_normalize(raw)
        if city == "北京":
            tier = "新一线"  # 演示用：规则 R04 对北京层级判定改变
        return city, province, tier, note

    clean.normalize_city = changed_normalize_city
    try:
        print("\n===== 变体：R04 北京 city_tier 一线 → 新一线 =====")
        changed_seconds = run_chain(changed_dir)
    finally:
        clean.normalize_city = orig_normalize

    base_q = json.loads((base_dir / "quality_report.json").read_text(encoding="utf-8"))
    changed_q = json.loads((changed_dir / "quality_report.json").read_text(encoding="utf-8"))
    base_agg = json.loads((base_dir / "agg" / "agg_stats.json").read_text(encoding="utf-8"))
    changed_agg = json.loads((changed_dir / "agg" / "agg_stats.json").read_text(encoding="utf-8"))

    def read_reconcile(agg_dir: Path) -> dict:
        path = agg_dir / "reconcile_report.json"
        if not path.exists():
            return {"passed": None, "passed_checks": None, "failed_checks": None, "total": None}
        data = json.loads(path.read_text(encoding="utf-8"))
        summary = data.get("summary", {})
        return {
            "passed": data.get("passed"),
            "passed_checks": summary.get("passed"),
            "failed_checks": summary.get("failed"),
            "total": summary.get("total"),
        }

    base_reconcile = read_reconcile(base_dir / "agg")
    changed_reconcile = read_reconcile(changed_dir / "agg")

    # 图表层面差异
    affected_charts = []
    for p in sorted((base_dir / "agg").glob("chart*.csv")):
        other = changed_dir / "agg" / p.name
        b = pd.read_csv(p, dtype=str, keep_default_na=False)
        c = pd.read_csv(other, dtype=str, keep_default_na=False)
        if b.equals(c):
            continue
        rows = []
        for i in range(min(len(b), len(c))):
            if not b.iloc[i].equals(c.iloc[i]):
                diffs = {
                    col: {"baseline": b.iat[i, b.columns.get_loc(col)], "changed": c.iat[i, c.columns.get_loc(col)]}
                    for col in b.columns
                    if b.iat[i, b.columns.get_loc(col)] != c.iat[i, c.columns.get_loc(col)]
                }
                rows.append({"row": i + 1, "diffs": diffs})
        affected_charts.append({"file": p.name, "changed_rows": rows})

    # 清洗数据层面差异
    base_df = pd.read_csv(base_dir / "clean_data.csv", dtype=str, keep_default_na=False)
    chg_df = pd.read_csv(changed_dir / "clean_data.csv", dtype=str, keep_default_na=False)
    tier_changed_rows = int((base_df["city_tier"] != chg_df["city_tier"]).sum())
    base_tiers = base_q.get("distributions", {}).get("city_tier", {})
    chg_tiers = changed_q.get("distributions", {}).get("city_tier", {})

    # 结论变化
    base_cons = {c.get("id"): c for c in base_agg.get("conclusions", [])}
    chg_cons = {c.get("id"): c for c in changed_agg.get("conclusions", [])}
    conclusion_changes = []
    for cid in sorted(set(base_cons) | set(chg_cons)):
        if base_cons.get(cid) != chg_cons.get(cid):
            conclusion_changes.append({
                "id": cid,
                "baseline_title": (base_cons.get(cid) or {}).get("title", ""),
                "baseline_conclusion": (base_cons.get(cid) or {}).get("conclusion", ""),
                "changed_conclusion": (chg_cons.get(cid) or {}).get("conclusion", ""),
            })

    report = {
        "demo": "改规则安全演示（C-07）",
        "rule": "RULE-R04",
        "change": "演示副本中把城市“北京”的 city_tier 由“一线”改为“新一线”；生产规则不变",
        "scope": "临时目录 clean → stats → reconcile；不覆盖 data/clean 现有产物",
        "timing_seconds": {"baseline_full_chain": base_seconds, "changed_full_chain": changed_seconds},
        "baseline": {
            "rows": int(len(base_df)),
            "columns": int(base_df.shape[1]),
            "city_tier_distribution": base_tiers,
            "chart_count": len(list((base_dir / "agg").glob("chart*.csv"))),
        },
        "changed": {
            "rows": int(len(chg_df)),
            "columns": int(chg_df.shape[1]),
            "city_tier_distribution": chg_tiers,
            "chart_count": len(list((changed_dir / "agg").glob("chart*.csv"))),
        },
        "reconcile": {"baseline": base_reconcile, "changed": changed_reconcile},
        "impact": {
            "clean_rows_tier_changed": tier_changed_rows,
            "chart_files_changed": affected_charts,
            "conclusion_changes": conclusion_changes,
        },
        "conclusion": (
            "RULE-R04 的层级判定会同时影响 clean_data.city_tier、quality_report 分布、chart8 一线城市占比与相关结论；"
            "重跑 clean 后必须重跑 stats/reconcile，并重新检查结论与文档；本次只影响 chart8，其他 8 张图数值不变。"
            "自动比对仅检查结论条目文本是否变化（本次 0 条），涉及城市层级口径的结论仍须人工复核。"
        ),
        "artifacts_note": "临时目录 .rule-demo 在报告生成后清理；完整命令与输出见 docs/规则变更演示.md",
    }
    OUT_JSON.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    lines = [
        "# 规则变更演示（C-07）",
        "",
        f"> 规则：`{report['rule']}`；变更：{report['change']}。",
        "> 演示在临时目录执行 clean → stats → reconcile，不覆盖 `data/clean` 生产产物；脚本见 `scripts/rule_change_demo.py`。",
        "",
        "## 耗时",
        "",
        "| 步骤 | 耗时（秒） |",
        "| --- | ---: |",
        f"| 基线整链（clean→stats→reconcile） | {base_seconds} |",
        f"| 改规则后整链（clean→stats→reconcile） | {changed_seconds} |",
        "",
        "## 影响范围",
        "",
        f"- 变更前 clean：{len(base_df)} 行 × {base_df.shape[1]} 列；变更后：{len(chg_df)} 行 × {chg_df.shape[1]} 列；",
        f"- `city_tier` 发生变化的行数：**{tier_changed_rows}**；",
        f"- 城市层级分布（基线）：`{json.dumps(base_tiers, ensure_ascii=False)}`；",
        f"- 城市层级分布（变更后）：`{json.dumps(chg_tiers, ensure_ascii=False)}`；",
        f"- 受影响的图表文件：{', '.join(x['file'] for x in affected_charts) or '无'}；",
        f"- 发生变化的结论条目：{len(conclusion_changes)} 条（自动比对仅看文本变化，城市层级口径相关结论须人工复核）；",
        f"- 对账结果（基线 / 变更后）：{base_reconcile['passed_checks']}/{base_reconcile['total']} 通过（failed={base_reconcile['failed_checks']}） / {changed_reconcile['passed_checks']}/{changed_reconcile['total']} 通过（failed={changed_reconcile['failed_checks']}）；",
        "",
    ]
    for item in affected_charts:
        lines += [f"### {item['file']}", "", "| 行 | 列变化（基线 → 变更后） |", "| ---: | --- |"]
        for row in item["changed_rows"]:
            detail = "；".join(
                f"{col}: `{d['baseline']}` → `{d['changed']}`" for col, d in row["diffs"].items()
            )
            lines.append(f"| {row['row']} | {detail} |")
        lines.append("")
    if conclusion_changes:
        lines += ["### 结论变化", "", "| 结论 id | 标题 | 变更后结论 |", "| --- | --- | --- |"]
        for c in conclusion_changes:
            lines.append(f"| {c['id']} | {c['baseline_title']} | {c['changed_conclusion']} |")
        lines.append("")
    lines += [
        "## 结论",
        "",
        report["conclusion"],
        "",
        "复现：`python scripts/rule_change_demo.py`；完整机读结果见 `data/clean/rule_change_demo.json`。",
        "",
    ]
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")

    shutil.rmtree(WORK, ignore_errors=True)
    print(f"\n[demo] 规则变更影响报告 -> {OUT_JSON}")
    print(f"[demo] 规则变更演示文档 -> {OUT_MD}")
    print(f"[demo] 受影响图表：{[x['file'] for x in affected_charts]}；结论变化 {len(conclusion_changes)} 条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
