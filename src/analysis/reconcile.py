# -*- coding: utf-8 -*-
"""C-01 对账脚本（角色 C）：agg 产物 vs clean_data 重算。

检查内容
--------
1. 9 个图表 CSV + kpi_cards.csv + agg_stats.json 全部存在且非空；
2. 表格列名严格等于契约（docs/接口契约.md §2.2），行数满足业务约束；
3. 每个图表 CSV / KPI 与「从 clean_data.csv 重新调用 stats 函数」的结果逐格一致；
4. agg_stats.json 与重新调用 stats.digest 的结果一致（结论卡片、检验、CI、AI 复核）；
5. 业务约束：chart5 31 省 + 10 条剔除、chart6 多标签分母、chart8 占比单位 pp、
   chart9 四月批次且 n_monthly 合计 = 1843 = KPI 全职月薪 n；
6. clean_data 自身：3803 行 × 59 列、record_id 唯一。

运行：python src/analysis/reconcile.py [--data data/clean] [--out data/clean/agg]
退出码 0 = 全部通过；非 0 = 有 FAIL。报告写入 <out>/reconcile_report.json。
"""

from __future__ import annotations

import argparse
import io
import json
import sys
from pathlib import Path

import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from src.analysis import stats as st  # type: ignore
    from src.analysis import verify_contract as vc  # type: ignore
else:
    from . import stats as st
    from . import verify_contract as vc

CHART_SPECS: dict[str, dict] = {
    "chart1_edu_salary.csv": {
        "key": "chart1", "calc": st.chart1_edu_salary,
        "cols": ["education", "salary_avg", "salary_median", "sample_count"],
    },
    "chart2_city_salary_box.csv": {
        "key": "chart2", "calc": st.chart2_city_salary_box,
        "cols": ["city", "salary_type", "p10", "p25", "p50", "p75", "p90", "sample_count"],
    },
    "chart3_exp_salary.csv": {
        "key": "chart3", "calc": st.chart3_exp_salary,
        "cols": ["job_id", "exp_level", "salary_mid", "job_category", "salary_type"],
    },
    "chart4_city_industry_heat.csv": {
        "key": "chart4", "calc": st.chart4_city_industry_heat,
        "cols": ["city", "industry", "job_count"],
    },
    "chart5_province_map.csv": {
        "key": "chart5", "calc": st.chart5_province_map,
        "cols": ["province", "job_count", "headcount_sum"],
    },
    "chart6_skill_wordcloud.csv": {
        "key": "chart6", "calc": st.chart6_skill_wordcloud,
        "cols": ["skill", "freq", "ratio"],
    },
    "chart7_kaoyan_line.csv": {
        "key": "chart7", "calc": st.chart7_kaoyan_line,
        "cols": ["year", "subject", "type_a", "type_b"],
    },
    "chart8_two_wave_compare.csv": {
        "key": "chart8", "calc": st.chart8_two_wave,
        "cols": ["metric", "wave1_value", "wave2_value", "change_abs", "change_rate",
                 "change_unit", "unit", "n1", "n2", "note"],
    },
    "chart9_source_trend.csv": {
        "key": "chart9", "calc": st.chart9_source_trend,
        "cols": ["source", "batch", "n_jobs", "n_monthly", "monthly_mean",
                 "monthly_median", "n_daily", "daily_mean", "daily_median"],
    },
}
KPI_COLS = ["metric_name", "value", "unit", "note"]


def _frame_diff(calc: pd.DataFrame, saved_path: Path, cols: list[str]) -> tuple[bool, str]:
    """把重算结果按落盘规则序列化为内存 CSV 再读回，与现有 CSV 逐格比对。

    不写临时文件：DSH 沙箱下系统临时目录可能不可写。
    """
    out = calc.copy()
    for c in cols:
        if c not in out.columns:
            out[c] = ""
    out = out[cols]
    for c in out.columns:
        if pd.api.types.is_float_dtype(out[c]):
            out[c] = out[c].round(2)
        if isinstance(out[c].dtype, pd.CategoricalDtype):
            out[c] = out[c].astype(object)
        out[c] = out[c].astype(object).where(pd.notna(out[c]), "")
    buf = io.StringIO()
    out.to_csv(buf, index=False, lineterminator="\n",
               float_format=lambda v: f"{v:.2f}".rstrip("0").rstrip("."))
    left = pd.read_csv(io.StringIO(buf.getvalue()), dtype=str, keep_default_na=False)
    right = st.read_csv(saved_path)
    if list(left.columns) != list(right.columns):
        return False, f"列名不一致: 重算 {list(left.columns)} vs 落盘 {list(right.columns)}"
    if len(left) != len(right):
        return False, f"行数不一致: 重算 {len(left)} vs 落盘 {len(right)}"
    diffs = []
    for col in cols:
        if not left[col].astype(str).equals(right[col].astype(str)):
            for idx, (a, b) in enumerate(zip(left[col].astype(str), right[col].astype(str))):
                if a != b:
                    diffs.append(f"行 {idx + 2}.{col}: 重算 {a!r} vs 落盘 {b!r}")
                    if len(diffs) >= 3:
                        break
        if len(diffs) >= 3:
            break
    if diffs:
        return False, "; ".join(diffs)
    return True, f"{len(left)} 行 × {len(cols)} 列逐格一致"


def _json_diff(a, b, path: str = "") -> str | None:
    """返回第一个差异路径与值；完全一致返回 None。"""
    if isinstance(a, dict) and isinstance(b, dict):
        keys = sorted(set(a) | set(b))
        for k in keys:
            p = f"{path}.{k}" if path else k
            if k not in a:
                return f"{p}: 重算缺失，落盘={b[k]!r}"
            if k not in b:
                return f"{p}: 落盘缺失，重算={a[k]!r}"
            d = _json_diff(a[k], b[k], p)
            if d:
                return d
        return None
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return f"{path}: 长度 重算={len(a)} vs 落盘={len(b)}"
        for i, (x, y) in enumerate(zip(a, b)):
            d = _json_diff(x, y, f"{path}[{i}]")
            if d:
                return d
        return None
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        if abs(float(a) - float(b)) <= 1e-9:
            return None
    if a != b:
        return f"{path}: 重算={a!r} vs 落盘={b!r}"
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="C-01 agg 产物对账")
    ap.add_argument("--data", default="data/clean")
    ap.add_argument("--out", default="data/clean/agg")
    args = ap.parse_args(argv)

    here = Path(__file__).resolve().parents[2]
    data_dir = Path(args.data) if Path(args.data).is_absolute() else here / args.data
    out_dir = Path(args.out) if Path(args.out).is_absolute() else here / args.out

    checks: list[dict] = []

    def add(cid: str, name: str, passed: bool, detail: str = "") -> None:
        checks.append({"id": cid, "name": name, "passed": bool(passed), "detail": detail})

    # ---------- 输入 ----------
    clean_path = data_dir / "clean_data.csv"
    if not clean_path.exists():
        add("REC-00", "clean_data.csv 存在", False, str(clean_path))
        report = {"passed": False, "checks": checks,
                  "summary": {"total": len(checks), "passed": 0, "failed": len(checks)}}
        (out_dir / "reconcile_report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print("[reconcile] FAIL 缺少 clean_data.csv，请先运行 clean.py")
        return 2

    df = st.read_csv(clean_path).sort_values("record_id", kind="mergesort").reset_index(drop=True)
    add("REC-01", "clean_data 行×列 = 3803×59", df.shape == (3803, 59), f"实际 {df.shape[0]}×{df.shape[1]}")
    add("REC-02", "clean_data record_id 唯一", df["record_id"].is_unique,
        f"重复 {int(df['record_id'].duplicated().sum())} 个")

    hist_path = data_dir / "history_clean.csv"
    hist = st.read_csv(hist_path) if hist_path.exists() else pd.DataFrame(
        columns=["category", "job_or_school", "year", "recruit_num", "apply_num",
                 "competition_ratio", "region"])
    add("REC-03", "history_clean.csv 存在", hist_path.exists(), str(hist_path))

    report_path = data_dir / "quality_report.json"
    qr = json.loads(report_path.read_text(encoding="utf-8")) if report_path.exists() else None
    add("REC-04", "quality_report.json 可解析", isinstance(qr, dict), str(report_path))

    # ---------- 重算图谱 ----------
    charts: dict[str, pd.DataFrame] = {}
    chart_rows: dict[str, int] = {}
    calc: dict[str, pd.DataFrame] = {}
    for fname, spec in CHART_SPECS.items():
        arg = hist if spec["key"] == "chart7" else df
        frame = spec["calc"](arg)
        calc[fname] = frame
        charts[spec["key"]] = frame
        chart_rows[fname] = len(frame)

    # 1) 文件存在/非空 + 契约列 + 逐格重算
    for i, (fname, spec) in enumerate(CHART_SPECS.items(), start=1):
        p = out_dir / fname
        cols = spec["cols"]
        if not p.exists():
            add(f"REC-1{i:02d}", f"{fname} 存在", False, "缺少文件")
            continue
        size = p.stat().st_size
        add(f"REC-1{i:02d}", f"{fname} 非空", size > 0, f"{size} bytes")
        saved_cols = st.read_csv(p).columns.tolist()
        add(f"REC-2{i:02d}", f"{fname} 列名=契约", saved_cols == cols,
            f"落盘 {saved_cols}")
        ok, detail = _frame_diff(calc[fname], p, cols)
        add(f"REC-3{i:02d}", f"{fname} vs clean_data 重算一致", ok, detail)
    add("REC-40", "chart5 31 个省级单位", chart_rows["chart5_province_map.csv"] == 31,
        f"实际 {chart_rows['chart5_province_map.csv']}")
    add("REC-41", "chart5 剔除 10 条无法映射记录", len(st.chart5_excluded(df)) == 10,
        f"实际 {len(st.chart5_excluded(df))}")
    a2 = charts["chart2"]
    add("REC-42", "chart2 行数 10–20 且 日/月分列", 10 <= len(a2) <= 20
        and set(a2["salary_type"]) <= {"daily", "monthly"}, f"{len(a2)} 行")
    a1 = charts["chart1"]
    n_daily = int((df["salary_type"] == "daily").sum())
    add("REC-43", "chart1 仅日薪样本", int(a1["sample_count"].sum()) <= n_daily,
        f"{int(a1['sample_count'].sum())} <= {n_daily}")
    a3 = charts["chart3"]
    add("REC-44", "chart3 job_id 均来自 clean_data",
        set(a3["job_id"].astype(str)) <= set(df["record_id"].astype(str)))
    a6 = charts["chart6"].copy()
    a6["_calc_ratio"] = (a6["freq"].astype(float) / max(len(df), 1) * 100).round(2)
    add("REC-45", "chart6 ratio = freq/全部岗位数×100（多标签可>100）",
        (a6["ratio"].astype(float) - a6["_calc_ratio"]).abs().max() <= 0.011
        and float(a6["ratio"].sum()) > 100,
        f"ratio 合计 {float(a6['ratio'].sum()):.2f}, 行数 {len(a6)}")
    a7 = charts["chart7"]
    add("REC-46", "chart7 type_b 不用 A 线填充", (a7["type_b"].astype(str) == "").all())
    a8 = charts["chart8"].copy()
    pp_rows = a8[a8["change_unit"] == "pp"]
    rel_rows = a8[a8["change_unit"] == "relative_pct"]
    pp_ok = (
        len(pp_rows) == 4
        and (pp_rows["change_abs"].astype(float) - pp_rows["change_rate"].astype(float)).abs().max() <= 0.011
        and pp_rows["note"].astype(str).str.contains("百分点\\(pp\\)").all()
    )
    rel_ok = True
    for _, row in rel_rows.iterrows():
        a, b = float(row["wave1_value"]), float(row["wave2_value"])
        if abs(float(row["change_rate"]) - st._relative_change(a, b)) > 0.011:
            rel_ok = False
    add("REC-47", "chart8 占比类 change_abs=pp、change_rate=pp、note 注明百分点",
        len(pp_rows) == 4 and len(rel_rows) == 4 and pp_ok and rel_ok,
        f"pp {len(pp_rows)} 行, relative_pct {len(rel_rows)} 行")
    a9 = charts["chart9"]
    n_monthly = int(a9["n_monthly"].sum())
    n_daily9 = int(a9["n_daily"].sum())
    n_jobs9 = int(a9["n_jobs"].sum())
    kpi_calc = st.kpi_cards(df, qr)

    def _kpi_str(v) -> str:
        if isinstance(v, float) and v.is_integer():
            return str(int(v))
        return str(v)

    kpi_val = {str(r["metric_name"]): _kpi_str(r["value"]) for _, r in kpi_calc.iterrows()}
    add("REC-48", "chart9 四批次齐全且 n_jobs 合计=清理后总数",
        len(a9) == 4 and n_jobs9 == len(df), f"行数 {len(a9)}, n_jobs {n_jobs9}")
    add("REC-49", "chart9 n_monthly 合计 = 1843 = KPI 全职月薪 n",
        n_monthly == 1843 and "n=1843" in str(kpi_calc.loc[
            kpi_calc["metric_name"] == "全职平均月薪", "note"].iloc[0]),
        f"n_monthly {n_monthly}, n_daily {n_daily9}")
    add("REC-50", "KPI 岗位总数 = clean_data 行数 3803", kpi_val.get("岗位总数") == str(len(df)),
        f"KPI {kpi_val.get('岗位总数')} vs {len(df)}")
    add("REC-51", "KPI AI 相关岗位占比 = 22.43%", kpi_val.get("AI 相关岗位占比") == "22.43",
        f"KPI {kpi_val.get('AI 相关岗位占比')}")

    # KPI 文件
    kpi_path = out_dir / "kpi_cards.csv"
    if not kpi_path.exists():
        add("REC-60", "kpi_cards.csv 存在", False, "缺少文件")
    else:
        size = kpi_path.stat().st_size
        add("REC-60", "kpi_cards.csv 非空", size > 0, f"{size} bytes")
        save_cols = st.read_csv(kpi_path).columns.tolist()
        add("REC-61", "kpi_cards.csv 列名=契约", save_cols == KPI_COLS, f"落盘 {save_cols}")
        ok, detail = _frame_diff(kpi_calc, kpi_path, KPI_COLS)
        add("REC-62", "kpi_cards.csv vs clean_data 重算一致", ok, detail)

    # ---------- agg_stats.json ----------
    av_path = data_dir / "ai_validation_report.json"
    extra: dict = {}
    if av_path.exists():
        try:
            extra["ai_validation"] = json.loads(av_path.read_text(encoding="utf-8"))
        except Exception as exc:  # pragma: no cover
            add("REC-63", "ai_validation_report.json 可解析", False, str(exc))
    dg = st.digest(df, hist, charts, extra)
    agg_path = out_dir / "agg_stats.json"
    if not agg_path.exists():
        add("REC-64", "agg_stats.json 存在", False, "缺少文件")
    else:
        add("REC-64", "agg_stats.json 非空", agg_path.stat().st_size > 0)
        saved_dg = json.loads(agg_path.read_text(encoding="utf-8"))
        diff = _json_diff(dg, saved_dg)
        add("REC-65", "agg_stats.json vs clean_data 重算一致", diff is None, diff or "全部键值一致")
        add("REC-66", "结论卡片数 = 12", len(dg.get("conclusions", [])) == 12,
            f"实际 {len(dg.get('conclusions', []))}")
        av = dg.get("ai_validation") or {}
        add("REC-67", "AI 人工复核指标(TP=20/FP=30/TN=50/FN=0, precision=0.4)",
            av.get("metrics", {}).get("precision") == 0.4
            and av.get("confusion") == {"tp": 20, "fp": 30, "tn": 50, "fn": 0},
            json.dumps(av.get("metrics", {}), ensure_ascii=False, default=str))

    failed = [c for c in checks if not c["passed"]]
    report = {
        "generated_by": "src/analysis/reconcile.py",
        "passed": not failed,
        "summary": {
            "total": len(checks),
            "passed": len(checks) - len(failed),
            "failed": len(failed),
            "charts": len(CHART_SPECS),
            "chart_rows": chart_rows,
        },
        "checks": checks,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    report_path_out = out_dir / "reconcile_report.json"
    report_path_out.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    print(f"[reconcile] 通过 {len(checks) - len(failed)} / {len(checks)} 项，失败 {len(failed)} 项")
    for c in failed:
        print(f"[reconcile] FAIL {c['id']} {c['name']}: {c['detail']}")
    print(f"[reconcile] 报告: {report_path_out}")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
