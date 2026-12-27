# -*- coding: utf-8 -*-
"""契约自检脚本（角色 C）

按 docs/接口契约.md §2.2 / §2.3 / §2.5 逐项检查 C 的交付物：
data/clean/clean_data.csv、history_clean.csv、anomaly_list.csv、quality_report.json、
data/clean/agg/*.csv（9 张图 + KPI）；以及 agg_stats.json 存在性。

运行：python src/analysis/verify_contract.py [--root .]
退出码 0 = 全部通过；非 0 = 有 FAIL。
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

AGG = Path("data/clean/agg")
CONTRACT = {
    "chart1_edu_salary.csv": ["education", "salary_avg", "salary_median", "sample_count"],
    "chart2_city_salary_box.csv": ["city", "salary_type", "p10", "p25", "p50", "p75", "p90", "sample_count"],
    "chart3_exp_salary.csv": ["job_id", "exp_level", "salary_mid", "job_category", "salary_type"],
    "chart4_city_industry_heat.csv": ["city", "industry", "job_count"],
    "chart5_province_map.csv": ["province", "job_count", "headcount_sum"],
    "chart6_skill_wordcloud.csv": ["skill", "freq", "ratio"],
    "chart7_kaoyan_line.csv": ["year", "subject", "type_a", "type_b"],
    "chart8_two_wave_compare.csv": ["metric", "wave1_value", "wave2_value", "change_abs",
                                    "change_rate", "change_unit", "unit", "n1", "n2", "note"],
    "chart9_source_trend.csv": ["source", "batch", "n_jobs", "n_monthly", "monthly_mean",
                                "monthly_median", "n_daily", "daily_mean", "daily_median"],
    "kpi_cards.csv": ["metric_name", "value", "unit", "note"],
}
NUMERIC_COLS = {"salary_avg", "salary_median", "sample_count", "p10", "p25", "p50", "p75", "p90",
                "salary_mid", "job_count", "headcount_sum", "freq", "ratio", "year",
                "wave1_value", "wave2_value", "change_abs", "change_rate", "n1", "n2",
                "value", "type_a", "n_jobs", "n_monthly", "monthly_mean", "monthly_median",
                "n_daily", "daily_mean", "daily_median"}
BAD_TOKENS = {"nan", "NaN", "NULL", "null", "None", "-1"}


def read_rows(path: Path) -> tuple[list[str], list[dict]]:
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        rd = csv.DictReader(fh)
        rows = list(rd)
        return list(rd.fieldnames or []), rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    args = ap.parse_args(argv)
    root = Path(args.root).resolve()
    fails: list[str] = []
    oks: list[str] = []

    def check(name: str, cond: bool, detail: str = "") -> None:
        (oks if cond else fails).append(f"{name}{(' — ' + detail) if (detail and not cond) else ''}")

    clean_path = root / "data/clean/clean_data.csv"
    if not clean_path.exists():
        print("FAIL 缺少 data/clean/clean_data.csv，请先运行 src/clean/clean.py")
        return 2

    header, rows = read_rows(clean_path)
    check("clean_data 行数 >= 1000", len(rows) >= 1000, f"实际 {len(rows)}")
    check("clean_data 含 record_id", "record_id" in header)
    check("clean_data 含 salary_type", "salary_type" in header)
    check("clean_data 无 NaN/NULL/-1 占位值",
          all(v.strip() not in BAD_TOKENS for r in rows for v in r.values()))

    # 聚合图
    present = []
    for fname, cols in CONTRACT.items():
        p = root / AGG / fname
        if not p.exists():
            fails.append(f"缺少 {fname}")
            continue
        present.append(fname)
        h, rs = read_rows(p)
        check(f"{fname} 列名与契约一致", h == cols, f"实际 {h}")
        if len(rs) == 0:
            fails.append(f"{fname} 为空表")
        for c in cols:
            if c in NUMERIC_COLS:
                bad = [r[c] for r in rs if r[c] not in ("",) and not _is_number(r[c])]
                check(f"{fname}.{c} 为纯数字/空", not bad, f"示例 {bad[:3]}")
    check("10 个聚合文件齐全（9 图 + KPI）", len(present) == 10, f"实际 {len(present)}")

    # 业务约束
    try:
        import pandas as pd

        c = pd.read_csv(root / "data/clean/clean_data.csv", dtype=str, keep_default_na=False)
        n_daily = int((c["salary_type"] == "daily").sum())
        n_monthly = int((c["salary_type"] == "monthly").sum())
        a2 = pd.read_csv(root / AGG / "chart2_city_salary_box.csv", dtype=str, keep_default_na=False)
        check("chart2 行数在 10–20", 10 <= len(a2) <= 20, f"实际 {len(a2)}")
        check("chart2 分日/月薪", set(a2["salary_type"]) <= {"daily", "monthly"})
        a5 = pd.read_csv(root / AGG / "chart5_province_map.csv", dtype=str, keep_default_na=False)
        check("chart5 为 31 个省级单位", len(a5) == 31, f"实际 {len(a5)}")
        check("chart5 无直辖市缺失", {"北京", "上海", "天津", "重庆"} <= set(a5["province"]))
        a1 = pd.read_csv(root / AGG / "chart1_edu_salary.csv", dtype=str, keep_default_na=False)
        check("chart1 只用日薪样本", int(a1["sample_count"].astype(int).sum()) <= n_daily,
              f"{int(a1['sample_count'].astype(int).sum())} > {n_daily}")
        a3 = pd.read_csv(root / AGG / "chart3_exp_salary.csv", dtype=str, keep_default_na=False)
        check("chart3 job_id 均来自 clean_data", set(a3["job_id"]) <= set(c["record_id"]))
        a6 = pd.read_csv(root / AGG / "chart6_skill_wordcloud.csv", dtype=str, keep_default_na=False)
        check("chart6 ratio 在 0–100", a6["ratio"].astype(float).between(0, 100).all())
        a7 = pd.read_csv(root / AGG / "chart7_kaoyan_line.csv", dtype=str, keep_default_na=False)
        check("chart7 type_b 未用 A 线填充（允许为空）", (a7["type_b"] == "").all())
        a8 = pd.read_csv(root / AGG / "chart8_two_wave_compare.csv", dtype=str, keep_default_na=False)
        check("chart8 指标数 8", len(a8) == 8, f"实际 {len(a8)}")
        check("chart8 change_unit 仅 relative_pct/pp",
              set(a8["change_unit"]) <= {"relative_pct", "pp"})
        check("chart8 unit 非空且为合法单位",
              set(a8["unit"]) <= {"个", "元/天", "%", "个/岗"} and (a8["unit"] != "").all())
        pp = a8[a8["change_unit"] == "pp"]
        check("chart8 占比类 change_abs=change_rate(pp)", len(pp) == 4
              and (pp["change_abs"].astype(float) - pp["change_rate"].astype(float)).abs().max() <= 0.011)
        excluded = c.loc[c["province"].isin(["全国", "香港", "澳门", "台湾"]), "record_id"].nunique()
        check("chart5 合计 + 剔除的全国/港澳台 = clean 行数",
              int(a5["job_count"].astype(int).sum()) + excluded == len(c),
              f"{int(a5['job_count'].astype(int).sum())}+{excluded}!={len(c)}")
        a9 = pd.read_csv(root / AGG / "chart9_source_trend.csv", dtype=str, keep_default_na=False)
        check("chart9 四批次齐全", len(a9) == 4, f"实际 {len(a9)}")
        check("chart9 n_monthly 合计 = 1843", int(a9["n_monthly"].astype(int).sum()) == 1843,
              f"实际 {int(a9['n_monthly'].astype(int).sum())}")
        check("chart9 n_jobs 合计 = clean_data 行数",
              int(a9["n_jobs"].astype(int).sum()) == len(c),
              f"{int(a9['n_jobs'].astype(int).sum())} vs {len(c)}")
        check("agg_stats.json 存在且可解析",
              (root / AGG / "agg_stats.json").exists()
              and (root / AGG / "agg_stats.json").read_text(encoding="utf-8").lstrip().startswith("{"))
        check("月薪样本数 > 0", n_monthly > 0)
        hr = pd.read_csv(root / "data/clean/history_clean.csv", dtype=str, keep_default_na=False)
        check("history_clean 覆盖 3 类", {"考研", "考公", "考编"} == set(hr["category"]))
        an = pd.read_csv(root / "data/clean/anomaly_list.csv", dtype=str, keep_default_na=False)
        check("anomaly_list 列齐全", list(an.columns) == ["record_id", "type", "field", "original", "action"])
        qr = (root / "data/clean/quality_report.json")
        check("quality_report.json 存在且可解析", qr.exists() and bool(qr.read_text(encoding="utf-8")[:1] == "{"))
    except ImportError as exc:  # pragma: no cover
        fails.append(f"pandas 不可用：{exc}")

    # BOM 检查
    for f in [clean_path, root / AGG / "chart1_edu_salary.csv"]:
        check(f"{f.name} 带 UTF-8 BOM", f.read_bytes()[:3] == b"\xef\xbb\xbf")

    print(f"\n通过 {len(oks)} 项，失败 {len(fails)} 项")
    for f in fails:
        print("FAIL", f)
    return 0 if not fails else 1


def _is_number(s: str) -> bool:
    try:
        float(s)
        return True
    except ValueError:
        return False


if __name__ == "__main__":
    sys.exit(main())
