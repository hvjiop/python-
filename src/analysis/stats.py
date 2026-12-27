# -*- coding: utf-8 -*-
"""统计分析脚本（角色 C 交付物 2/3）

输入
----
data/clean/clean_data.csv       清洗后的岗位明细
data/clean/history_clean.csv    去重后的历史趋势数据

输出
----
data/clean/agg/chart1_edu_salary.csv        学历 × 薪资
data/clean/agg/chart2_city_salary_box.csv   城市 × 薪资分位（箱线）
data/clean/agg/chart3_exp_salary.csv        经验 × 薪资（散点）
data/clean/agg/chart4_city_industry_heat.csv 城市 × 行业热力
data/clean/agg/chart5_province_map.csv      省份 × 岗位数/人数（地图）
data/clean/agg/chart6_skill_wordcloud.csv   技能词云
data/clean/agg/chart7_kaoyan_line.csv       考研国家线
data/clean/agg/chart8_two_wave_compare.csv  两期变化
data/clean/agg/kpi_cards.csv                KPI 卡片
data/clean/agg/agg_stats.json               结论用到的关键数字（可复核）

列名严格按 docs/接口契约.md §2.2；口径说明见 docs/统计结论.md。
运行：python -m src.analysis.stats  （或 python src/analysis/stats.py）
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from src.clean.dicts import PROVINCES  # type: ignore
else:
    from ..clean.dicts import PROVINCES

# 中国大陆 31 个省级单位（与 echarts china.js 的简称一致，香港/澳门/台湾不计入地图）
MAP_PROVINCES = [p for p in PROVINCES if p not in ("香港", "澳门", "台湾")]

EDU_ORDER = ["大专", "本科", "硕士", "博士", "不限"]
EXP_ORDER = ["在校/实习", "经验优先", "1年以内", "1-3年", "3-5年", "5-10年", "10年以上"]
RNG_SEED = 20261210


# ---------------------------------------------------------------------------
# 通用工具
# ---------------------------------------------------------------------------
def read_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def to_num(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series.replace("", np.nan), errors="coerce")


def save(df: pd.DataFrame, path: Path, cols: list[str]) -> pd.DataFrame:
    """按契约列顺序落盘：缺列补空、浮点保留 2 位、缺失写空字段。"""
    out = df.copy()
    for c in cols:
        if c not in out.columns:
            out[c] = ""
    out = out[cols]
    for c in out.columns:
        # Categorical 列不能直接 fillna("")（pandas 2.x 会抛 TypeError），先转 object
        if isinstance(out[c].dtype, pd.CategoricalDtype):
            out[c] = out[c].astype(object)
        if pd.api.types.is_float_dtype(out[c]):
            out[c] = out[c].round(2)
        out[c] = out[c].fillna("")
    path.parent.mkdir(parents=True, exist_ok=True)
    # 整数样浮点（如 KPI 岗位总数 3803.0）写成 3803，避免契约检查把它当「非数值」
    out.to_csv(path, index=False, encoding="utf-8-sig",
               float_format=lambda v: f"{v:.2f}".rstrip("0").rstrip("."))
    return out


def pct(x: float) -> float:
    return round(float(x) * 100, 2)


# ---------------------------------------------------------------------------
# 维度①：薪资分布（学历 / 城市 / 经验）
# ---------------------------------------------------------------------------
def chart1_edu_salary(df: pd.DataFrame) -> pd.DataFrame:
    """学历 × 薪资。

    口径：学历字段只存在于实习岗（shixiseng，日薪），全职岗（mohrss）学历全部未标注，
    因此本图**只用日薪样本**，不做月/日混合，输出单位为 元/天。样本 < 10 的档位剔除。
    """
    sub = df[(df["salary_type"] == "daily") & (df["education_std"].isin(EDU_ORDER))].copy()
    sub["salary_mid"] = to_num(sub["salary_mid"])
    sub = sub[sub["salary_mid"].notna()]
    rows = []
    for edu in EDU_ORDER:
        s = sub.loc[sub["education_std"] == edu, "salary_mid"]
        if len(s) < 10:
            continue
        rows.append({
            "education": edu,
            "salary_avg": round(float(s.mean()), 2),
            "salary_median": round(float(s.median()), 2),
            "sample_count": int(len(s)),
        })
    return pd.DataFrame(rows)


def chart2_city_salary_box(df: pd.DataFrame) -> pd.DataFrame:
    """城市 × 薪资分位（箱线）。日薪、月薪分别算，用 salary_type 列区分（契约 §2.4）。"""
    rows = []
    for kind, top_n in (("monthly", 10), ("daily", 8)):
        sub = df[df["salary_type"] == kind].copy()
        sub["salary_mid"] = to_num(sub["salary_mid"])
        sub = sub[sub["salary_mid"].notna() & sub["city_std"].astype(str).str.len().gt(0)]
        counts = sub["city_std"].value_counts()
        for city in counts.head(top_n).index:
            s = sub.loc[sub["city_std"] == city, "salary_mid"]
            if len(s) < 8:
                continue
            rows.append({
                "city": city,
                "salary_type": kind,
                "p10": round(float(s.quantile(0.10)), 2),
                "p25": round(float(s.quantile(0.25)), 2),
                "p50": round(float(s.quantile(0.50)), 2),
                "p75": round(float(s.quantile(0.75)), 2),
                "p90": round(float(s.quantile(0.90)), 2),
                "sample_count": int(len(s)),
            })
    return pd.DataFrame(rows)


def chart3_exp_salary(df: pd.DataFrame) -> pd.DataFrame:
    """经验 × 薪资（散点，逐岗位）。混合月/日薪，必须带 salary_type 列。"""
    sub = df[df["experience_std"].isin(EXP_ORDER)].copy()
    sub["salary_mid"] = to_num(sub["salary_mid"])
    sub = sub[sub["salary_mid"].notna()]
    sub = sub[sub["salary_type"].isin(["monthly", "daily"])]
    # 单样本档位（如「1-3年」只有 1 条）不进图，避免散点图出现孤立噪声点
    keep = sub["experience_std"].map(sub["experience_std"].value_counts()) >= 5
    sub = sub[keep]
    sub = sub.sort_values("record_id").head(600)
    out = pd.DataFrame({
        "job_id": sub["record_id"].values,
        "exp_level": sub["experience_std"].values,
        "salary_mid": sub["salary_mid"].round(2).values,
        "job_category": sub["job_category"].values,
        "salary_type": sub["salary_type"].values,
    })
    return out


# ---------------------------------------------------------------------------
# 维度③：城市/行业热度
# ---------------------------------------------------------------------------
def chart4_city_industry_heat(df: pd.DataFrame) -> pd.DataFrame:
    """城市 × 行业 岗位数热力。城市取岗位数 Top12，行业取 Top8（剔除未标注）。"""
    sub = df[(df["city_std"].astype(str).str.len().gt(0)) & (df["industry"] != "未标注")].copy()
    top_city = sub["city_std"].value_counts().head(12).index.tolist()
    top_ind = sub["industry"].value_counts().head(8).index.tolist()
    sub = sub[sub["city_std"].isin(top_city) & sub["industry"].isin(top_ind)]
    g = sub.groupby(["city_std", "industry"]).size().reset_index(name="job_count")
    g = g.rename(columns={"city_std": "city"})
    g["city"] = pd.Categorical(g["city"], categories=top_city, ordered=True)
    g["industry"] = pd.Categorical(g["industry"], categories=top_ind, ordered=True)
    return g.sort_values(["city", "industry"])


def chart5_province_map(df: pd.DataFrame) -> pd.DataFrame:
    """省份 × 岗位数 / 招聘人数，固定 31 行（无数据补 0，保证地图全覆盖）。

    招聘人数口径：headcount 有值用原值，缺失按 1 人估算（mohrss 未给 headcount 的岗位），
    该口径在 kpi_cards.note 与统计结论里注明。
    """
    sub = df[df["province"].isin(MAP_PROVINCES)].copy()
    sub["headcount_est"] = to_num(sub["headcount_num"]).fillna(1).clip(lower=1)
    g = sub.groupby("province").agg(
        job_count=("record_id", "size"), headcount_sum=("headcount_est", "sum")
    )
    out = pd.DataFrame({"province": MAP_PROVINCES})
    out = out.merge(g.reset_index(), on="province", how="left")
    out["job_count"] = out["job_count"].fillna(0).astype(int)
    out["headcount_sum"] = out["headcount_sum"].fillna(0).astype(int)
    return out


# ---------------------------------------------------------------------------
# 维度④：技能词云
# ---------------------------------------------------------------------------
def chart6_skill_wordcloud(df: pd.DataFrame, top_n: int = 60) -> pd.DataFrame:
    counter: dict[str, int] = {}
    for s in df["skills_norm"].astype(str):
        for item in s.split("|"):
            if item:
                counter[item] = counter.get(item, 0) + 1
    total = max(len(df), 1)
    rows = [
        {"skill": k, "freq": v, "ratio": round(v / total * 100, 2)}
        for k, v in sorted(counter.items(), key=lambda kv: -kv[1])[:top_n]
    ]
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# 维度⑤：历史趋势（考研国家线）
# ---------------------------------------------------------------------------
RE_SUBJECT = re.compile(r"国家线[-—－]\s*(.+?)\s*[（(]\s*A\s*类\s*[）)]")


def chart7_kaoyan_line(hist: pd.DataFrame) -> pd.DataFrame:
    """考研国家线 A 类总分线。

    现状：数据里只有 2025/2026 两年的 A 类国家线，**没有任何 B 类线**（B 角色未采集），
    因此 type_b 列全部为空 —— 宁可留空也不许用 A 线或估算值填充（契约 §2.3 第 3 条）。
    """
    sub = hist[hist["category"] == "考研"].copy()
    sub = sub[sub["job_or_school"].str.contains("国家线", na=False)]
    rows = []
    for _, r in sub.iterrows():
        m = RE_SUBJECT.search(r["job_or_school"])
        year = int(r["year"]) if str(r["year"]).strip().isdigit() else None
        # 考研行把「总分线」存在 score_line 里（历史数据的实际布局，院校线亦然）
        total = to_num(pd.Series([r["score_line"]])).iloc[0]
        if not m or year is None or pd.isna(total):
            continue
        rows.append({
            "year": year,
            "subject": m.group(1),
            "type_a": int(total),
            "type_b": "",
        })
    out = pd.DataFrame(rows, columns=["year", "subject", "type_a", "type_b"]).drop_duplicates(
        subset=["year", "subject"], keep="first"
    )
    return out.sort_values(["year", "subject"]).reset_index(drop=True)


def kaoyan_yoy(hist: pd.DataFrame) -> dict:
    """2025 → 2026 国家线 A 类变化（用于结论）。"""
    df = chart7_kaoyan_line(hist)
    a = df[df["year"] == 2025].set_index("subject")["type_a"].astype(float)
    b = df[df["year"] == 2026].set_index("subject")["type_a"].astype(float)
    common = sorted(set(a.index) & set(b.index))
    if not common:
        return {}
    diff = (b[common] - a[common]).sort_values()
    return {
        "subjects": common,
        "n": len(common),
        "up": int((diff > 0).sum()),
        "down": int((diff < 0).sum()),
        "flat": int((diff == 0).sum()),
        "mean_change": round(float(diff.mean()), 2),
        "max_up": {"subject": diff.index[-1], "delta": int(diff.iloc[-1])},
        "max_down": {"subject": diff.index[0], "delta": int(diff.iloc[0])},
    }


# ---------------------------------------------------------------------------
# 维度⑥：两期变化（同一爬虫、同一口径的两个期次）
# ---------------------------------------------------------------------------
def wave_metrics(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    return {str(w): sub for w, sub in df.groupby("batch")}


def chart8_two_wave(df: pd.DataFrame) -> pd.DataFrame:
    """W1（814 条）vs 2026-12（1200 条）：只比较 shixiseng 两期，口径完全一致。

    注意 batch 列 mohrss 与 shixiseng 共用 2026W1，不能按 batch 分组（会混入全职岗），
    必须按 source 精确取两期。
    """
    w1 = df[df["source"] == "shixiseng_2026W1"]
    w2 = df[df["source"] == "shixiseng_2026-12"]
    if not len(w1) or not len(w2):
        return pd.DataFrame(columns=["metric", "wave1_value", "wave2_value", "change_abs",
                                     "change_rate", "change_unit", "unit", "note"])

    def rate(a: float, b: float) -> float:
        if a in (0, None) or pd.isna(a):
            return 0.0
        return round((b - a) / a * 100, 2)

    def daily_stats(sub: pd.DataFrame) -> tuple[float, float]:
        s = to_num(sub.loc[sub["salary_type"] == "daily", "salary_mid"]).dropna()
        return (round(float(s.mean()), 2) if len(s) else 0.0,
                round(float(s.median()), 2) if len(s) else 0.0)

    def share(sub: pd.DataFrame, mask: pd.Series) -> float:
        return round(float(mask.mean() * 100), 2)

    m1, m2 = daily_stats(w1), daily_stats(w2)

    def item(metric, a, b, unit, change_unit, change_rate=None, note=""):
        abs_change = round(float(b) - float(a), 2)
        if change_rate is None:
            change_rate = rate(a, b)
        return {
            "metric": metric, "wave1_value": a, "wave2_value": b,
            "change_abs": abs_change, "change_rate": change_rate,
            "change_unit": change_unit, "unit": unit, "note": note,
        }

    # 计数/金额/技能数使用相对变化率；占比类指标使用百分点差（pp），单位分列避免混用
    rows = [
        item("岗位数", len(w1), len(w2), "个", "relative_pct", note="相对变化率"),
        item("日薪均值", m1[0], m2[0], "元/天", "relative_pct", note="元/天"),
        item("日薪中位数", m1[1], m2[1], "元/天", "relative_pct", note="元/天"),
        item("AI 相关岗位占比", share(w1, w1["is_ai_related"].astype(str) == "1"),
             share(w2, w2["is_ai_related"].astype(str) == "1"), "%", "pp",
             change_rate=round(share(w2, w2["is_ai_related"].astype(str) == "1")
                               - share(w1, w1["is_ai_related"].astype(str) == "1"), 2),
             note="百分点差"),
        # 技能类指标统一用「仅描述文本」挖掘口径：W1 没有 skills 标签，若用 skills_norm
        # 会让一期含标签、一期纯文本，两期不可比（见 docs/rules.md RULE-R11）。
        item("人工智能技能占比", share(w1, w1["skills_desc"].str.contains("人工智能")),
             share(w2, w2["skills_desc"].str.contains("人工智能")), "%", "pp",
             change_rate=round(share(w2, w2["skills_desc"].str.contains("人工智能"))
                               - share(w1, w1["skills_desc"].str.contains("人工智能")), 2),
             note="百分点差；仅描述文本口径"),
        item("Python 技能占比", share(w1, w1["skills_desc"].str.contains("Python")),
             share(w2, w2["skills_desc"].str.contains("Python")), "%", "pp",
             change_rate=round(share(w2, w2["skills_desc"].str.contains("Python"))
                               - share(w1, w1["skills_desc"].str.contains("Python")), 2),
             note="百分点差；仅描述文本口径"),
        item("一线城市岗位占比", share(w1, w1["city_tier"] == "一线"),
             share(w2, w2["city_tier"] == "一线"), "%", "pp",
             change_rate=round(share(w2, w2["city_tier"] == "一线")
                               - share(w1, w1["city_tier"] == "一线"), 2),
             note="百分点差"),
        item("平均技能数", round(float(to_num(w1["skill_count_desc"]).mean()), 2),
             round(float(to_num(w2["skill_count_desc"]).mean()), 2), "个", "relative_pct",
             note="仅描述文本口径"),
    ]
    return pd.DataFrame(rows)[["metric", "wave1_value", "wave2_value", "change_abs",
                               "change_rate", "change_unit", "unit", "note"]]


# ---------------------------------------------------------------------------
# KPI 卡片
# ---------------------------------------------------------------------------
def kpi_cards(df: pd.DataFrame) -> pd.DataFrame:
    monthly = to_num(df.loc[df["salary_type"] == "monthly", "salary_mid"]).dropna()
    daily = to_num(df.loc[df["salary_type"] == "daily", "salary_mid"]).dropna()
    rows = [
        {"metric_name": "岗位总数", "value": int(len(df)), "unit": "个",
         "note": "清洗去重后（原始 3981 条，去重 178 条）"},
        {"metric_name": "全职平均月薪", "value": round(float(monthly.mean()), 2), "unit": "元/月",
         "note": f"仅 mohrss 月薪岗位 n={len(monthly)}，薪资面议 {int((df['salary_type'] == 'negotiable').sum())} 条不计入"},
        {"metric_name": "实习日薪中位数", "value": round(float(daily.median()), 2), "unit": "元/天",
         "note": f"仅 shixiseng 日薪岗位 n={len(daily)}；日薪与月薪不混算"},
        {"metric_name": "AI 相关岗位占比", "value": round(float((df["is_ai_related"].astype(str) == "1").mean() * 100), 2),
         "unit": "%", "note": "岗位名/描述/技能标签命中 AI 词表即计入，口径见 docs/rules.md RULE-R13"},
    ]
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# 统计检验 + 结论数字
# ---------------------------------------------------------------------------
def perm_test_diff(a: np.ndarray, b: np.ndarray, n_perm: int = 10000, seed: int = RNG_SEED) -> dict:
    """均值差的置换检验（无 scipy 依赖，纯 numpy）。"""
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    if len(a) < 5 or len(b) < 5:
        return {"n_a": len(a), "n_b": len(b), "diff": 0.0, "p_value": None}
    obs = float(b.mean() - a.mean())
    pool = np.concatenate([a, b])
    rng = np.random.default_rng(seed)
    hits = 0
    for _ in range(n_perm):
        rng.shuffle(pool)
        if abs(pool[len(a):].mean() - pool[: len(a)].mean()) >= abs(obs):
            hits += 1
    return {
        "n_a": int(len(a)), "n_b": int(len(b)),
        "mean_a": round(float(a.mean()), 2), "mean_b": round(float(b.mean()), 2),
        "median_a": round(float(np.median(a)), 2), "median_b": round(float(np.median(b)), 2),
        "diff": round(obs, 2), "p_value": round((hits + 1) / (n_perm + 1), 4),
    }


def digest(df: pd.DataFrame, hist: pd.DataFrame, charts: dict[str, pd.DataFrame]) -> dict:
    out: dict = {}
    daily = df[df["salary_type"] == "daily"].copy()
    daily["mid"] = to_num(daily["salary_mid"])
    monthly = df[df["salary_type"] == "monthly"].copy()
    monthly["mid"] = to_num(monthly["salary_mid"])

    # ① 学历
    edu = charts["chart1"]
    out["edu"] = edu.to_dict(orient="records")
    if len(edu) >= 2:
        b = daily.loc[daily["education_std"] == "本科", "mid"].dropna().values
        m = daily.loc[daily["education_std"] == "硕士", "mid"].dropna().values
        out["edu_test"] = perm_test_diff(b, m)
    out["edu_ratio"] = {
        k: int(v) for k, v in df["education_std"].value_counts().items()
    }

    # ① 城市
    city_monthly = monthly[monthly["city_std"].notna() & (monthly["city_std"] != "")]
    g = city_monthly.groupby("city_std")["mid"].agg(["count", "mean", "median"])
    g = g[g["count"] >= 10].sort_values("median", ascending=False)
    out["city_monthly_top"] = [
        {"city": c, "n": int(r["count"]), "mean": round(float(r["mean"]), 2), "median": round(float(r["median"]), 2)}
        for c, r in g.head(10).iterrows()
    ]
    gd = daily.groupby("city_std")["mid"].agg(["count", "median"]).sort_values("count", ascending=False)
    out["city_daily_top"] = [
        {"city": c, "n": int(r["count"]), "median": round(float(r["median"]), 2)} for c, r in gd.head(10).iterrows()
    ]
    out["city_tier_share"] = {k: pct(v / len(df)) for k, v in df["city_tier"].value_counts().items()}
    out["city_distinct"] = int(df.loc[df["city_std"] != "", "city_std"].nunique())

    # ② 经验（学历/经验-薪资相关性）
    exp_groups = []
    for exp in EXP_ORDER:
        s = daily.loc[daily["experience_std"] == exp, "mid"].dropna()
        if len(s) >= 5:
            exp_groups.append({"exp": exp, "n": int(len(s)), "median": round(float(s.median()), 2),
                               "mean": round(float(s.mean()), 2)})
    out["exp"] = exp_groups
    intern = daily.loc[daily["experience_std"] == "在校/实习", "mid"].dropna().values
    pref = daily.loc[daily["experience_std"] == "经验优先", "mid"].dropna().values
    out["exp_test"] = perm_test_diff(intern, pref)
    out["exp_missing_pct"] = pct((df["experience_std"] == "未标注").mean())
    out["edu_missing_pct"] = pct((df["education_std"] == "未标注").mean())

    # ③ 行业
    ind = df[df["industry"] != "未标注"].groupby("industry").agg(
        n=("record_id", "size"),
        ai=("is_ai_related", lambda s: (s.astype(str) == "1").sum()),
    ).sort_values("n", ascending=False)
    out["industry_top"] = [
        {"industry": i, "n": int(r["n"]), "ai_share": round(float(r["ai"]) / max(int(r["n"]), 1) * 100, 2)}
        for i, r in ind.head(10).iterrows()
    ]

    # ④ 技能
    out["skill_top"] = charts["chart6"].head(20).to_dict(orient="records")
    out["skill_count_distinct"] = int(charts["chart6"].shape[0])

    # ⑤ 历史趋势
    out["kaoyan_yoy"] = kaoyan_yoy(hist)
    if len(charts["chart7"]):
        out["kaoyan_rows"] = int(len(charts["chart7"]))
        out["kaoyan_years"] = sorted(charts["chart7"]["year"].astype(int).unique().tolist())
        out["kaoyan_type_b_missing"] = int((charts["chart7"]["type_b"].astype(str) == "").sum())
    gk = hist[hist["category"] == "考公"].copy()
    gk = gk[to_num(gk["competition_ratio"]).notna()]
    out["gongkao_ratio"] = [
        {"year": int(r["year"]), "ratio": float(r["competition_ratio"]),
         "recruit": int(float(r["recruit_num"])) if str(r["recruit_num"]).strip() else None}
        for _, r in gk.sort_values("year").iterrows()
    ]
    out["gongkao_trend"] = {
        "first_year": out["gongkao_ratio"][0]["year"] if out["gongkao_ratio"] else None,
        "last_year": out["gongkao_ratio"][-1]["year"] if out["gongkao_ratio"] else None,
        "ratio_first": out["gongkao_ratio"][0]["ratio"] if out["gongkao_ratio"] else None,
        "ratio_last": out["gongkao_ratio"][-1]["ratio"] if out["gongkao_ratio"] else None,
    }
    kb = hist[hist["category"] == "考编"].copy()
    out["kaobian"] = [
        {"region": r["region"], "plan": int(float(r["recruit_num"])), "apply": int(float(r["apply_num"])),
         "ratio": float(r["competition_ratio"])}
        for _, r in kb.sort_values("competition_ratio", ascending=False).iterrows()
        if str(r["recruit_num"]).strip() and str(r["apply_num"]).strip()
    ]

    # ⑥ 两期
    out["two_wave"] = charts["chart8"].to_dict(orient="records")
    out["wave_sizes"] = {k: int(v) for k, v in df["source"].value_counts().items()}
    return out


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="岗位数据分析（输出图表用 CSV）")
    ap.add_argument("--data", default="data/clean")
    ap.add_argument("--out", default="data/clean/agg")
    args = ap.parse_args(argv)

    here = Path(__file__).resolve().parents[2]
    data_dir = Path(args.data) if Path(args.data).is_absolute() else here / args.data
    out_dir = Path(args.out) if Path(args.out).is_absolute() else here / args.out
    out_dir.mkdir(parents=True, exist_ok=True)

    df = read_csv(data_dir / "clean_data.csv")
    hist_path = data_dir / "history_clean.csv"
    hist = read_csv(hist_path) if hist_path.exists() else pd.DataFrame(
        columns=["category", "job_or_school", "year", "recruit_num", "apply_num", "competition_ratio", "region"]
    )

    charts: dict[str, pd.DataFrame] = {}
    charts["chart1"] = chart1_edu_salary(df)
    charts["chart2"] = chart2_city_salary_box(df)
    charts["chart3"] = chart3_exp_salary(df)
    charts["chart4"] = chart4_city_industry_heat(df)
    charts["chart5"] = chart5_province_map(df)
    charts["chart6"] = chart6_skill_wordcloud(df)
    charts["chart7"] = chart7_kaoyan_line(hist)
    charts["chart8"] = chart8_two_wave(df)

    files = {
        "chart1": ("chart1_edu_salary.csv", ["education", "salary_avg", "salary_median", "sample_count"]),
        "chart2": ("chart2_city_salary_box.csv", ["city", "salary_type", "p10", "p25", "p50", "p75", "p90", "sample_count"]),
        "chart3": ("chart3_exp_salary.csv", ["job_id", "exp_level", "salary_mid", "job_category", "salary_type"]),
        "chart4": ("chart4_city_industry_heat.csv", ["city", "industry", "job_count"]),
        "chart5": ("chart5_province_map.csv", ["province", "job_count", "headcount_sum"]),
        "chart6": ("chart6_skill_wordcloud.csv", ["skill", "freq", "ratio"]),
        "chart7": ("chart7_kaoyan_line.csv", ["year", "subject", "type_a", "type_b"]),
        "chart8": ("chart8_two_wave_compare.csv", ["metric", "wave1_value", "wave2_value", "change_abs",
                                                   "change_rate", "change_unit", "unit", "note"]),
    }
    for key, (fname, cols) in files.items():
        save(charts[key], out_dir / fname, cols)
        print(f"[stats] {fname:<32} {len(charts[key]):>4} 行  {cols}")

    kpi = kpi_cards(df)
    save(kpi, out_dir / "kpi_cards.csv", ["metric_name", "value", "unit", "note"])
    print(f"[stats] kpi_cards.csv                    {len(kpi):>4} 行")

    dg = digest(df, hist, charts)
    (out_dir / "agg_stats.json").write_text(
        json.dumps(dg, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )

    print("\n[stats] ===== 关键结论数字 =====")
    for k in ("edu_test", "exp_test", "edu_missing_pct", "exp_missing_pct", "kaoyan_yoy",
              "gongkao_trend", "wave_sizes", "city_distinct"):
        print(f"[stats] {k}: {json.dumps(dg.get(k), ensure_ascii=False, default=str)}")
    print(f"[stats] 学历档位: {json.dumps(dg['edu'], ensure_ascii=False)}")
    print(f"[stats] 城市月薪 Top5: {json.dumps(dg['city_monthly_top'][:5], ensure_ascii=False)}")
    print(f"[stats] 技能 Top10: {json.dumps([x['skill'] for x in dg['skill_top'][:10]], ensure_ascii=False)}")
    print(f"[stats] 两期: {json.dumps(dg['two_wave'], ensure_ascii=False)}")
    print(f"[stats] 输出目录：{out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
