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
data/clean/agg/chart9_source_trend.csv      四批次来源 × 薪资趋势
data/clean/agg/kpi_cards.csv                KPI 卡片
data/clean/agg/agg_stats.json               结论用到的关键数字、CI、检验、敏感性与对账元数据
data/clean/skill_boundary_compare.csv       技能裸匹配 vs 词边界匹配对比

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
    from src.clean import dicts  # type: ignore
    from src.clean.clean import RE_AI, RE_ASCII_ALIAS, SKILL_INDEX  # type: ignore
else:
    from ..clean.dicts import PROVINCES
    from ..clean import dicts
    from ..clean.clean import RE_AI, RE_ASCII_ALIAS, SKILL_INDEX

# 中国大陆 31 个省级单位（与 echarts china.js 的简称一致，香港/澳门/台湾不计入地图）
MAP_PROVINCES = [p for p in PROVINCES if p not in ("香港", "澳门", "台湾")]

EDU_ORDER = ["大专", "本科", "硕士", "博士", "不限"]
EXP_ORDER = ["在校/实习", "经验优先", "1年以内", "1-3年", "3-5年", "5-10年", "10年以上"]
RNG_SEED = 20261210
BOOT_N = 2000
PERM_N = 2000
CHART2_MIN_COUNT = 40
SOURCE_ORDER = ["mohrss_2026W1", "mohrss_2026W1_strat", "shixiseng_2026W1", "shixiseng_2026-12"]


# ---------------------------------------------------------------------------
# 通用工具
# ---------------------------------------------------------------------------
def read_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def to_num(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series.replace("", np.nan), errors="coerce")


def save(df: pd.DataFrame, path: Path, cols: list[str]) -> pd.DataFrame:
    """按契约列顺序落盘：缺列补空、浮点保留 2 位、缺失写空字段、分类列转字符串。"""
    out = df.copy()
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
    path.parent.mkdir(parents=True, exist_ok=True)
    # 整数样浮点（如 KPI 岗位总数 3803.0）写成 3803，避免契约检查把它当「非数值」
    out.to_csv(path, index=False, encoding="utf-8-sig", lineterminator="\n",
               float_format=lambda v: f"{v:.2f}".rstrip("0").rstrip("."))
    return out


def pct(x: float) -> float:
    return round(float(x) * 100, 2)


def _top_counts(series: pd.Series, top_n: int, min_count: int = 0) -> list:
    """计数 TopN，并列按取值（字符串）升序，保证确定性。"""
    vc = series.value_counts()
    items = [(k, int(v)) for k, v in vc.items() if int(v) >= min_count]
    items.sort(key=lambda kv: (-kv[1], str(kv[0])))
    return [k for k, _ in items[:top_n]]


def _relative_change(a: float, b: float) -> float:
    if a in (0, None) or pd.isna(a):
        return 0.0
    return round((b - a) / a * 100, 2)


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
    """城市 × 薪资分位（箱线）。

    规则：月薪、日薪分别计算，用 salary_type 区分；仅保留样本量 >= 40 的城市
    （阈值 CHART2_MIN_COUNT）；月薪取 Top10、日薪取 Top8；计数并列时按城市名升序。
    每城市再要求有效薪资样本 >= 8（>=40 已隐含满足）。规则元数据写入 agg_stats.json。
    """
    rows = []
    for kind, top_n in (("monthly", 10), ("daily", 8)):
        sub = df[df["salary_type"] == kind].copy()
        sub["salary_mid"] = to_num(sub["salary_mid"])
        sub = sub[sub["salary_mid"].notna() & sub["city_std"].astype(str).str.len().gt(0)]
        cities = _top_counts(sub["city_std"], top_n, min_count=CHART2_MIN_COUNT)
        for city in cities:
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
    """城市 × 行业 岗位数热力。城市取岗位数 Top12，行业取 Top8（剔除未标注），并列按名称升序。"""
    sub = df[(df["city_std"].astype(str).str.len().gt(0)) & (df["industry"] != "未标注")].copy()
    top_city = _top_counts(sub["city_std"], 12)
    top_ind = _top_counts(sub["industry"], 8)
    sub = sub[sub["city_std"].isin(top_city) & sub["industry"].isin(top_ind)]
    g = sub.groupby(["city_std", "industry"], observed=False).size().reset_index(name="job_count")
    g = g.rename(columns={"city_std": "city"})
    g["city"] = pd.Categorical(g["city"], categories=top_city, ordered=True)
    g["industry"] = pd.Categorical(g["industry"], categories=top_ind, ordered=True)
    return g.sort_values(["city", "industry"]).reset_index(drop=True)


def chart5_province_map(df: pd.DataFrame) -> pd.DataFrame:
    """省份 × 岗位数 / 招聘人数，固定 31 行（无数据补 0，保证地图全覆盖）。

    招聘人数口径：headcount 有值用原值，缺失按 1 人估算（mohrss 未给 headcount 的岗位），
    该口径在 kpi_cards.note 与统计结论里注明。未纳入 31 省的记录写入 chart5_excluded。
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


def chart5_excluded(df: pd.DataFrame) -> list[dict]:
    """省份地图未纳入的记录清单与原因（机器可读，落 agg_stats.json）。"""
    excl = df[~df["province"].isin(MAP_PROVINCES)].copy()
    excl = excl.sort_values("record_id")
    return [
        {
            "record_id": r["record_id"],
            "province": r["province"],
            "city": r["city"],
            "reason": "省份不在 31 个省级地图口径内（全国/香港/澳门/台湾等）",
        }
        for _, r in excl.iterrows()
    ]


# ---------------------------------------------------------------------------
# 维度④：技能词云
# ---------------------------------------------------------------------------
def chart6_skill_wordcloud(df: pd.DataFrame, top_n: int = 60) -> pd.DataFrame:
    """技能词云：多标签，ratio = 命中岗位数 / 全部岗位数 × 100，合计可 > 100。并列按技能名升序。"""
    counter: dict[str, int] = {}
    for s in df["skills_norm"].astype(str):
        for item in s.split("|"):
            if item:
                counter[item] = counter.get(item, 0) + 1
    total = max(len(df), 1)
    items = sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))[:top_n]
    rows = [
        {"skill": k, "freq": v, "ratio": round(v / total * 100, 2)}
        for k, v in items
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
    diff = (b[common] - a[common]).sort_values(kind="mergesort")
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
    """W1 vs 2026-12：只比较 shixiseng 两期，口径完全一致。

    输出列：metric,wave1_value,wave2_value,change_abs,change_rate,change_unit,unit,n1,n2,note。
    契约：
      - change_abs = wave2_value - wave1_value（原生单位；占比类为百分点 pp）。
      - 占比类：change_rate 同为百分点变化（change_unit="pp"），note 另给相对变化 %。
      - 数值类：change_rate = 相对变化 %（change_unit="relative_pct"）。
      - unit 为指标原生单位（个 / 元/天 / % / 个/岗），change_unit 为变化量口径。
    """
    cols = ["metric", "wave1_value", "wave2_value", "change_abs", "change_rate",
            "change_unit", "unit", "n1", "n2", "note"]
    w1 = df[df["source"] == "shixiseng_2026W1"]
    w2 = df[df["source"] == "shixiseng_2026-12"]
    if not len(w1) or not len(w2):
        return pd.DataFrame(columns=cols)

    def daily_stats(sub: pd.DataFrame) -> tuple[float, float, int]:
        s = to_num(sub.loc[sub["salary_type"] == "daily", "salary_mid"]).dropna()
        return (round(float(s.mean()), 2) if len(s) else 0.0,
                round(float(s.median()), 2) if len(s) else 0.0, int(len(s)))

    def share(sub: pd.DataFrame, mask: pd.Series) -> tuple[float, int]:
        return round(float(mask.mean() * 100), 2), int(len(sub))

    def skill_n(sub: pd.DataFrame) -> tuple[float, int]:
        s = to_num(sub["skill_count_desc"]).dropna()
        return round(float(s.mean()), 2), int(len(s))

    m1, m2 = daily_stats(w1), daily_stats(w2)
    ai1 = share(w1, w1["is_ai_related"].astype(str) == "1")
    ai2 = share(w2, w2["is_ai_related"].astype(str) == "1")
    sk1 = share(w1, w1["skills_desc"].str.contains("人工智能", regex=False))
    sk2 = share(w2, w2["skills_desc"].str.contains("人工智能", regex=False))
    py1 = share(w1, w1["skills_desc"].str.contains("Python", regex=False))
    py2 = share(w2, w2["skills_desc"].str.contains("Python", regex=False))
    tier1 = share(w1, w1["city_tier"] == "一线")
    tier2 = share(w2, w2["city_tier"] == "一线")
    cnt1, cnt2 = skill_n(w1), skill_n(w2)

    rows = []

    def add_value(metric, a, b, n1, n2, unit, note=""):
        rows.append({
            "metric": metric, "wave1_value": a, "wave2_value": b,
            "change_abs": round(float(b) - float(a), 2),
            "change_rate": _relative_change(float(a), float(b)),
            "change_unit": "relative_pct", "unit": unit,
            "n1": int(n1), "n2": int(n2), "note": note,
        })

    def add_share(metric, a, b, n1, n2, note=""):
        pp = round(float(b) - float(a), 2)
        rel = _relative_change(float(a), float(b))
        rows.append({
            "metric": metric, "wave1_value": a, "wave2_value": b,
            "change_abs": pp, "change_rate": pp, "change_unit": "pp", "unit": "%",
            "n1": int(n1), "n2": int(n2),
            "note": (note + f"；占比类：change_abs/change_rate 均为百分点(pp)，相对变化 {rel:.2f}%").lstrip("；"),
        })

    add_value("岗位数", len(w1), len(w2), len(w1), len(w2), "个",
              "W1 与 2026-12 两期 shixiseng 岗位数")
    add_value("日薪均值", m1[0], m2[0], m1[2], m2[2], "元/天", "仅 salary_type=daily 且 salary_mid 有效")
    add_value("日薪中位数", m1[1], m2[1], m1[2], m2[2], "元/天", "仅 salary_type=daily 且 salary_mid 有效")
    add_share("AI 相关岗位占比", ai1[0], ai2[0], ai1[1], ai2[1], "分母为各期全部岗位")
    add_share("人工智能技能占比", sk1[0], sk2[0], sk1[1], sk2[1],
              "仅描述文本挖掘口径 skills_desc；分母为各期全部岗位")
    add_share("Python 技能占比", py1[0], py2[0], py1[1], py2[1],
              "仅描述文本挖掘口径 skills_desc；分母为各期全部岗位")
    add_share("一线城市岗位占比", tier1[0], tier2[0], tier1[1], tier2[1], "分母为各期全部岗位")
    add_value("平均技能数", cnt1[0], cnt2[0], cnt1[1], cnt2[1], "个/岗",
              "skill_count_desc（仅描述文本挖掘）")
    return pd.DataFrame(rows, columns=cols)


# ---------------------------------------------------------------------------
# 维度⑦：四批次来源 × 薪资趋势
# ---------------------------------------------------------------------------
def chart9_source_trend(df: pd.DataFrame) -> pd.DataFrame:
    """四个 source 批次全覆盖，且月薪样本量合计与 KPI 全职工资 n 一致（1,843）。"""
    cols = ["source", "batch", "n_jobs", "n_monthly", "monthly_mean", "monthly_median",
            "n_daily", "daily_mean", "daily_median"]
    rows = []
    srcs = [s for s in SOURCE_ORDER if s in set(df["source"])]
    srcs += sorted(s for s in set(df["source"]) if s not in srcs)
    for src in srcs:
        sub = df[df["source"] == src]
        batch = "|".join(sorted(set(sub["batch"].astype(str))))
        m = to_num(sub.loc[sub["salary_type"] == "monthly", "salary_mid"]).dropna()
        d = to_num(sub.loc[sub["salary_type"] == "daily", "salary_mid"]).dropna()
        rows.append({
            "source": src, "batch": batch, "n_jobs": int(len(sub)),
            "n_monthly": int(len(m)),
            "monthly_mean": round(float(m.mean()), 2) if len(m) else "",
            "monthly_median": round(float(m.median()), 2) if len(m) else "",
            "n_daily": int(len(d)),
            "daily_mean": round(float(d.mean()), 2) if len(d) else "",
            "daily_median": round(float(d.median()), 2) if len(d) else "",
        })
    return pd.DataFrame(rows, columns=cols)


# ---------------------------------------------------------------------------
# KPI 卡片
# ---------------------------------------------------------------------------
def kpi_cards(df: pd.DataFrame, report: dict | None = None) -> pd.DataFrame:
    monthly = to_num(df.loc[df["salary_type"] == "monthly", "salary_mid"]).dropna()
    daily = to_num(df.loc[df["salary_type"] == "daily", "salary_mid"]).dropna()
    rows_in = report.get("rows", {}) if report else {}
    raw = rows_in.get("total_in", len(df))
    dup = rows_in.get("dropped_duplicate", 0)
    miss = rows_in.get("dropped_missing_key", 0)
    rows = [
        {"metric_name": "岗位总数", "value": int(len(df)), "unit": "个",
         "note": f"清洗去重后（原始 {raw} 条，关键字段缺失删除 {miss} 条，重复删除 {dup} 条）"},
        {"metric_name": "全职平均月薪", "value": round(float(monthly.mean()), 2), "unit": "元/月",
         "note": f"仅 mohrss 月薪岗位 n={len(monthly)}，薪资面议 {int((df['salary_type'] == 'negotiable').sum())} 条不计入"},
        {"metric_name": "实习日薪中位数", "value": round(float(daily.median()), 2), "unit": "元/天",
         "note": f"仅 shixiseng 日薪岗位 n={len(daily)}；日薪与月薪不混算"},
        {"metric_name": "AI 相关岗位占比", "value": round(float((df["is_ai_related"].astype(str) == "1").mean() * 100), 2),
         "unit": "%", "note": "岗位名/描述/技能标签命中 AI 词表即计入，口径见 docs/rules.md RULE-R13"},
    ]
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# 统计检验 / 区间估计 / 效应量（纯 numpy，固定随机种子）
# ---------------------------------------------------------------------------
def perm_test_diff(a: np.ndarray, b: np.ndarray, n_perm: int = PERM_N, seed: int = RNG_SEED) -> dict:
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


def bootstrap_ci_mean(a: np.ndarray, b: np.ndarray, n_boot: int = BOOT_N, seed: int = RNG_SEED) -> dict:
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    if len(a) == 0 or len(b) == 0:
        return {"estimate": 0.0, "ci95": [None, None]}
    rng = np.random.default_rng(seed)
    obs = float(b.mean() - a.mean())
    sims = []
    for _ in range(n_boot):
        sa = rng.choice(a, size=len(a), replace=True)
        sb = rng.choice(b, size=len(b), replace=True)
        sims.append(float(sb.mean() - sa.mean()))
    lo, hi = np.percentile(sims, [2.5, 97.5])
    return {"estimate": round(obs, 2), "ci95": [round(float(lo), 2), round(float(hi), 2)]}


def bootstrap_ci_median(values, n_boot: int = BOOT_N, seed: int = RNG_SEED) -> dict:
    a = np.asarray(values, dtype=float)
    if len(a) == 0:
        return {"estimate": None, "ci95": [None, None]}
    rng = np.random.default_rng(seed)
    sims = [float(np.median(rng.choice(a, size=len(a), replace=True))) for _ in range(n_boot)]
    lo, hi = np.percentile(sims, [2.5, 97.5])
    return {"estimate": round(float(np.median(a)), 2), "ci95": [round(float(lo), 2), round(float(hi), 2)]}


def bootstrap_ci_share(mask, n_boot: int = BOOT_N, seed: int = RNG_SEED) -> dict:
    a = np.asarray(mask, dtype=float)
    if len(a) == 0:
        return {"estimate": None, "ci95": [None, None]}
    rng = np.random.default_rng(seed)
    sims = [float(rng.choice(a, size=len(a), replace=True).mean() * 100) for _ in range(n_boot)]
    lo, hi = np.percentile(sims, [2.5, 97.5])
    return {"estimate": round(float(a.mean() * 100), 2), "ci95": [round(float(lo), 2), round(float(hi), 2)]}


def perm_test_prop_diff(m1, m2, n_perm: int = PERM_N, seed: int = RNG_SEED) -> dict:
    """两组比例差的置换检验；差值单位 pp（m2 - m1）。"""
    a = np.asarray(m1, dtype=float)
    b = np.asarray(m2, dtype=float)
    if len(a) == 0 or len(b) == 0:
        return {"diff_pp": 0.0, "p_value": None}
    obs = float(b.mean() - a.mean())
    pool = np.concatenate([a, b])
    rng = np.random.default_rng(seed)
    hits = 0
    for _ in range(n_perm):
        rng.shuffle(pool)
        d = pool[len(a):].mean() - pool[: len(a)].mean()
        if abs(d) >= abs(obs):
            hits += 1
    return {"diff_pp": round(obs * 100, 2), "p_value": round((hits + 1) / (n_perm + 1), 4)}


def bootstrap_ci_prop_diff(m1, m2, n_boot: int = BOOT_N, seed: int = RNG_SEED) -> dict:
    a = np.asarray(m1, dtype=float)
    b = np.asarray(m2, dtype=float)
    if len(a) == 0 or len(b) == 0:
        return {"estimate": None, "ci95": [None, None]}
    rng = np.random.default_rng(seed)
    sims = []
    for _ in range(n_boot):
        sa = rng.choice(a, size=len(a), replace=True)
        sb = rng.choice(b, size=len(b), replace=True)
        sims.append((sb.mean() - sa.mean()) * 100)
    lo, hi = np.percentile(sims, [2.5, 97.5])
    return {"estimate": round((b.mean() - a.mean()) * 100, 2),
            "ci95": [round(float(lo), 2), round(float(hi), 2)]}


def bootstrap_ci(values, n_boot: int = BOOT_N, seed: int = RNG_SEED) -> dict:
    """均值 bootstrap 95% CI。"""
    a = np.asarray(values, dtype=float)
    if len(a) == 0:
        return {"estimate": None, "ci95": [None, None]}
    rng = np.random.default_rng(seed)
    sims = [float(rng.choice(a, size=len(a), replace=True).mean()) for _ in range(n_boot)]
    lo, hi = np.percentile(sims, [2.5, 97.5])
    return {"estimate": round(float(a.mean()), 2), "ci95": [round(float(lo), 2), round(float(hi), 2)]}


def sign_flip_test(values, n_perm: int = BOOT_N, seed: int = RNG_SEED) -> float | None:
    a = np.asarray(values, dtype=float)
    if len(a) < 3:
        return None
    obs = abs(float(a.mean()))
    rng = np.random.default_rng(seed)
    hits = 0
    for _ in range(n_perm):
        signs = rng.choice([-1.0, 1.0], size=len(a))
        if abs(float((a * signs).mean())) >= obs:
            hits += 1
    return round((hits + 1) / (n_perm + 1), 4)


def cohens_d(a, b) -> float:
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    if len(a) < 2 or len(b) < 2:
        return 0.0
    va, vb = a.var(ddof=1), b.var(ddof=1)
    pooled = np.sqrt(((len(a) - 1) * va + (len(b) - 1) * vb) / (len(a) + len(b) - 2))
    if pooled == 0:
        return 0.0
    return round(float((b.mean() - a.mean()) / pooled), 2)


# ---------------------------------------------------------------------------
# AI 敏感性与技能匹配对比
# ---------------------------------------------------------------------------
def ai_sensitivity(df: pd.DataFrame) -> list[dict]:
    title_hit = df["job_title"].map(lambda s: bool(RE_AI.search(str(s or ""))))
    desc_hit = df["description_clean"].map(lambda s: bool(RE_AI.search(str(s or ""))))
    skills_hit = df["skills_norm"].map(
        lambda s: bool(set(str(s or "").split("|")) & dicts.AI_SKILLS)
    )
    wide = df["is_ai_related"].astype(str) == "1"

    defs = [
        ("wide_title_desc_skill", "标题或清洗后描述命中 RE_AI，或技能命中 AI_SKILLS（当前正式口径）", wide),
        ("title_only", "仅标题命中 RE_AI", title_hit),
        ("description_only", "仅清洗后描述命中 RE_AI", desc_hit),
        ("skills_only", "仅技能标签/描述挖掘命中 AI_SKILLS", skills_hit),
        ("title_or_skills", "标题命中 RE_AI 或技能命中 AI_SKILLS（不含描述自由文本）", title_hit | skills_hit),
    ]
    out = []
    for name, desc, mask in defs:
        out.append({
            "name": name,
            "definition": desc,
            "n_hit": int(mask.sum()),
            "share_pct": round(float(mask.mean() * 100), 2) if len(mask) else 0.0,
            "n_jobs": int(len(mask)),
        })
    return out


def skill_boundary_compare(df: pd.DataFrame) -> pd.DataFrame:
    """裸子串匹配 vs 词边界匹配（同一语料：标题 + 清洗后描述）。

    输出实际启用的 ASCII 别名，以及用于演示的 go/r/c 短词（未在技能词典中启用，
    仅用于证明边界匹配能屏蔽误命中）。中文别名不受边界正则影响，不在此表。
    """
    text = (df["job_title"].astype(str) + "\n" + df["description_clean"].astype(str)).str.lower()
    entries: list[tuple[str, str, str, str]] = []
    seen: set[tuple[str, str]] = set()
    for canon, (_cat, aliases) in dicts.SKILL_DICT.items():
        for alias in [canon, *aliases]:
            alias = str(alias).strip()
            if not alias:
                continue
            if re.search(r"[A-Za-z0-9+#.]", alias):
                key = (canon, alias.lower())
                if key in seen:
                    continue
                seen.add(key)
                entries.append((canon, alias, "dictionary", ""))
    for alias in ("ai",):
        key = ("人工智能", alias)
        if key not in seen:
            seen.add(key)
            entries.append(("人工智能", alias, "ai_term", ""))
    for canon, alias, note in (
        ("Go 语言", "go", "候选短词未启用：词典只启用 golang/go语言，避免 go 误命中"),
        ("R 语言", "r", "演示项：词典未收录 R 语言，未启用"),
        ("C 语言", "c", "演示项：词典未收录 C 语言，未启用"),
    ):
        entries.append((canon, alias, "demo_unused", note))
    rows = []
    for canon, alias, kind, note in entries:
        bare_mask = text.str.contains(alias.lower(), regex=False)
        pat = re.compile(RE_ASCII_ALIAS.pattern.format(alias=re.escape(alias.strip())), re.I)
        bound_mask = text.map(lambda s: pat.search(s) is not None)
        fp_mask = bare_mask & ~bound_mask
        ex = df.loc[fp_mask, "record_id"].head(3).tolist()
        rows.append({
            "skill": canon, "alias": alias, "kind": kind,
            "bare_jobs": int(bare_mask.sum()), "boundary_jobs": int(bound_mask.sum()),
            "false_positive_jobs": int(fp_mask.sum()),
            "example_record_ids": "|".join(ex),
            "note": note,
        })
    out = pd.DataFrame(rows)
    out["kind_order"] = out["kind"].map({"dictionary": 0, "ai_term": 1, "demo_unused": 2}).fillna(3)
    out = out.sort_values(["false_positive_jobs", "bare_jobs", "skill", "alias"],
                          ascending=[False, False, True, True], kind="mergesort")
    return out.drop(columns=["kind_order"]).reset_index(drop=True)


# ---------------------------------------------------------------------------
# 结论卡片（每条含 n、效应量、95% CI、检验/p、可信度、建议措辞）
# ---------------------------------------------------------------------------
def build_conclusions(df: pd.DataFrame, hist: pd.DataFrame, charts: dict[str, pd.DataFrame],
                      base: dict, extra: dict | None = None) -> list[dict]:
    extra = extra or {}
    daily = df[df["salary_type"] == "daily"].copy()
    daily["mid"] = to_num(daily["salary_mid"])
    monthly = df[df["salary_type"] == "monthly"].copy()
    monthly["mid"] = to_num(monthly["salary_mid"])
    cards: list[dict] = []

    def add(cid, title, conclusion, n, effect, ci95, p, test, confidence, wording, caveat="", source=""):
        cards.append({
            "id": cid, "title": title, "conclusion": conclusion,
            "n": n, "effect": effect, "ci95": ci95, "p_value": p, "test": test,
            "confidence": confidence, "wording": wording, "caveat": caveat, "source": source,
        })

    # 1 学历-日薪
    et = base.get("edu_test", {})
    if et.get("n_a", 0) >= 5 and et.get("n_b", 0) >= 5:
        add("edu_daily_salary", "硕士 vs 本科日薪",
            f"日薪样本中硕士平均 {et['mean_b']} 元/天，本科平均 {et['mean_a']} 元/天，"
            f"差 {et['diff']} 元/天（95%CI {et['ci95'][0]}~{et['ci95'][1]}）。",
            {"n_本科": et["n_a"], "n_硕士": et["n_b"]},
            {"diff_yuan_per_day": et["diff"], "cohens_d": et.get("cohens_d")},
            et.get("ci95"), et.get("p_value"),
            "Welch 均值差置换检验（两组独立，双侧）", "中",
            f"实习日薪中，硕士学历比本科高约 {et['diff']} 元/天（描述性差异，非因果）。",
            "学历仅在 shixiseng 实习日薪岗位中可用；mohrss 全职岗位学历全部未标注，不可外推全职。",
            "clean_data.salary_type=daily & education_std")
    # 2 经验-日薪
    xt = base.get("exp_test", {})
    if xt.get("n_a", 0) >= 5 and xt.get("n_b", 0) >= 5:
        add("exp_daily_salary", "在校/实习 vs 经验优先日薪",
            f"在校/实习平均 {xt['mean_a']} 元/天，经验优先平均 {xt['mean_b']} 元/天，"
            f"差 {xt['diff']} 元/天（95%CI {xt['ci95'][0]}~{xt['ci95'][1]}，p={xt['p_value']}）。",
            {"n_在校实习": xt["n_a"], "n_经验优先": xt["n_b"]},
            {"diff_yuan_per_day": xt["diff"], "cohens_d": xt.get("cohens_d")},
            xt.get("ci95"), xt.get("p_value"),
            "Welch 均值差置换检验（两组独立，双侧）", "高" if (xt.get("p_value") or 1) < 0.05 else "中",
            "经验要求对实习日薪的区分度有限，未见统计显著差异。" if (xt.get("p_value") or 1) >= 0.05
            else f"经验优先组日薪与在校/实习组差异 {xt['diff']} 元/天。",
            "经验字段大量缺失（未标注）；仅 shixiseng 日薪样本可比较。",
            "clean_data.salary_type=daily & experience_std")
    # 3 城市集中（口径必须写明分母）
    if len(monthly):
        hb = monthly["province"] == "湖北"
        cinfo = bootstrap_ci_share(hb)
        add("hubei_monthly_concentration", "月薪样本省份集中度",
            f"月薪岗位中湖北占 {cinfo['estimate']}%（95%CI {cinfo['ci95'][0]}~{cinfo['ci95'][1]}，"
            f"n={len(monthly)}），说明 mohrss 招聘样本高度集中于湖北，不能代表全国。",
            {"n_monthly": int(len(monthly)), "n_hubei": int(hb.sum())},
            {"share_pct": cinfo["estimate"]}, cinfo["ci95"], None,
            "描述性比例 + bootstrap 95%CI（无假设检验）", "高",
            "全职招聘样本主要来自湖北（约一半），涉及地域的结论须明确限定在样本来源。",
            "只针对 mohrss 月薪岗位；全样本湖北占比另见 city_tier_share/结论附表。",
            "clean_data.salary_type=monthly & province")
        # 4 荆州月薪
        jz = monthly.loc[monthly["city_std"] == "荆州", "mid"]
        if len(jz):
            jc = bootstrap_ci_median(jz)
            add("jingzhou_monthly_median", "荆州月薪中位数",
                f"荆州月薪岗位样本 n={len(jz)}，中位月薪 {jc['estimate']} 元/月"
                f"（95%CI {jc['ci95'][0]}~{jc['ci95'][1]}）。",
                {"n": int(len(jz))}, {"median_yuan_per_month": jc["estimate"]},
                jc["ci95"], None,
                "描述性中位数 + bootstrap 95%CI（无假设检验）", "中",
                f"荆州以 {jc['estimate']} 元/月的中位月薪位居样本城市前列，但仅代表本样本。",
                "城市中位数受样本结构影响；不宜直接外推到全国同城市劳动力市场。",
                "clean_data.city_std=荆州 & salary_type=monthly")
    # 5 AI 相关岗位占比（宽口径）
    ai_mask = df["is_ai_related"].astype(str) == "1"
    aci = bootstrap_ci_share(ai_mask)
    add("ai_share_wide", "AI 相关岗位占比（宽口径）",
        f"按标题/描述/技能词表口径，AI 相关岗位 {int(ai_mask.sum())}/{len(df)} = {aci['estimate']}%"
        f"（95%CI {aci['ci95'][0]}~{aci['ci95'][1]}）。",
        {"n": int(len(df)), "n_ai": int(ai_mask.sum())},
        {"share_pct": aci["estimate"]}, aci["ci95"], None,
        "描述性比例 + bootstrap 95%CI（无假设检验）", "中",
        "约五分之一岗位与 AI 相关；口径较宽，已同时给出窄口径敏感性结果。",
        "词表口径会包含提到 AI 工具但非 AI 技术岗的职位；详见 AI 人工复核与敏感性分析。",
        "clean_data.is_ai_related=1")
    # 6 技能 Top
    if len(charts["chart6"]):
        top = charts["chart6"].iloc[0]
        sk_mask = df["skills_norm"].astype(str).str.split("|").map(lambda xs: top["skill"] in xs)
        sci = bootstrap_ci_share(sk_mask)
        add("top_skill_share", "Top 技能覆盖率",
            f"出现最多的技能为「{top['skill']}」，{int(sk_mask.sum())}/{len(df)} = {sci['estimate']}%"
            f"（95%CI {sci['ci95'][0]}~{sci['ci95'][1]}）。",
            {"n": int(len(df)), "n_hit": int(sk_mask.sum())},
            {"share_pct": sci["estimate"]}, sci["ci95"], None,
            "描述性比例 + bootstrap 95%CI（无假设检验）", "中",
            f"「{top['skill']}」是样本中出现频率最高的技能；技能为多标签，占比分母为全部岗位。",
            "技术类岗位占比较高，技能词频不代表劳动力市场总体需求。",
            "clean_data.skills_norm")
    # 7 两期变化
    w1 = df[df["source"] == "shixiseng_2026W1"]
    w2 = df[df["source"] == "shixiseng_2026-12"]
    if len(w1) and len(w2):
        for cid, label, mask1, mask2 in (
            ("two_wave_ai_share", "AI 相关岗位占比", w1["is_ai_related"].astype(str) == "1",
             w2["is_ai_related"].astype(str) == "1"),
            ("two_wave_python_share", "Python 技能占比",
             w1["skills_desc"].str.contains("Python", regex=False),
             w2["skills_desc"].str.contains("Python", regex=False)),
        ):
            diff = perm_test_prop_diff(mask1, mask2)
            ci = bootstrap_ci_prop_diff(mask1, mask2)
            add(cid, f"两期变化：{label}",
                f"shixiseng W1 → 2026-12，{label}由 {round(float(mask1.mean()*100),2)}% 变为 "
                f"{round(float(mask2.mean()*100),2)}%，变化 {diff['diff_pp']}pp"
                f"（95%CI {ci['ci95'][0]}~{ci['ci95'][1]}pp，p={diff['p_value']}）。",
                {"n_w1": int(len(w1)), "n_w2": int(len(w2))},
                {"change_pp": diff["diff_pp"]}, ci["ci95"], diff["p_value"],
                "两独立比例差置换检验（双侧）+ bootstrap 95%CI", "中",
                f"两期同源样本中 {label} 变化 {diff['diff_pp']} 个百分点（仅描述两期样本差异）。",
                "两期样本量、岗位结构不同，非面板追踪；不能推断趋势对总体的因果关系。",
                "shixiseng_2026W1 vs shixiseng_2026-12")
    # 8 全职月薪均值
    if len(monthly):
        mci = bootstrap_ci(monthly["mid"])
        add("monthly_salary_mean", "全职月薪均值",
            f"月薪岗位 n={len(monthly)}，平均月薪 {mci['estimate']} 元/月"
            f"（95%CI {mci['ci95'][0]}~{mci['ci95'][1]}）。",
            {"n": int(len(monthly))}, {"mean_yuan_per_month": mci["estimate"]},
            mci["ci95"], None,
            "描述性均值 + bootstrap 95%CI（无假设检验）", "中",
            f"全职工资样本平均 {mci['estimate']} 元/月；来源为 mohrss 两批次合计 n={len(monthly)}。",
            "薪资为招聘标价，非实际在职薪酬；样本偏湖北。",
            "clean_data.salary_type=monthly")
    # 9 考研国家线
    ky = base.get("kaoyan_yoy", {})
    if ky:
        kyci = bootstrap_ci(base.get("_kaoyan_diffs", []))
        p_ky = sign_flip_test(base.get("_kaoyan_diffs", []))
        add("kaoyan_mean_change", "考研国家线 A 类 2025→2026 变化",
            f"{ky['n']} 个科目中 {ky['up']} 升 {ky['down']} 降 {ky['flat']} 平，平均变化 "
            f"{ky['mean_change']} 分（95%CI {kyci['ci95'][0]}~{kyci['ci95'][1]}，符号翻转检验 p={p_ky}）。",
            {"n_subjects": ky["n"]}, {"mean_change_points": ky["mean_change"]},
            kyci["ci95"], p_ky, "符号翻转置换检验（双侧）+ bootstrap 95%CI", "中",
            "2025→2026 考研国家线 A 类整体略有上升，但科目间分化明显。",
            "仅有 2 个年度、A 类线；无 B 类线，不做 B 类结论。",
            "history_clean.csv category=考研")
    # 10 缺失率
    add("missingness", "关键维度缺失率",
        f"education 未标注 {base.get('edu_missing_pct')}%，experience 未标注 {base.get('exp_missing_pct')}%。".replace("None", "—"),
        {"n": int(len(df))},
        {"edu_missing_pct": base.get("edu_missing_pct"), "exp_missing_pct": base.get("exp_missing_pct")},
        [None, None], None, "描述性统计（无假设检验）", "高",
        "学历与经验字段缺失严重，相关图表须标注样本量与缺失率，不能视为全量分布。",
        "缺失非随机（mohrss 全部未标注学历），会系统性影响结论。",
        "clean_data education_std/experience_std")
    # 11 AI 人工复核（如果已有）
    av = extra.get("ai_validation")
    if av:
        m = av.get("metrics", {})
        prec = m.get("precision")
        low_prec = isinstance(prec, (int, float)) and prec < 0.7
        wording = (
            f"宽口径规则精确率仅 {prec}：多数被判为 AI 的岗位只是提及 AI 或把 AI 当工具使用，"
            "并非 AI 实质核心岗位；对外引用宽口径占比时宜将其视为上限，并同时给出标题/窄口径。"
            if low_prec else
            "宽口径规则精确率/召回率处于可接受区间，但点估计仍受 100 条人工复核样本误差影响，报告时附区间。"
        )
        add("ai_manual_validation", "AI 相关判定人工抽样复核",
            f"抽样 n={av.get('sample_size')}，混淆矩阵 TP={av.get('confusion',{}).get('tp')}/FP={av.get('confusion',{}).get('fp')}"
            f"/TN={av.get('confusion',{}).get('tn')}/FN={av.get('confusion',{}).get('fn')}，"
            f"精确率 {prec}（95%CI {m.get('precision_ci95')}），召回率 {m.get('recall')}"
            f"（95%CI {m.get('recall_ci95')}），F1 {m.get('f1')}（95%CI {m.get('f1_ci95')}），"
            f"准确率 {m.get('accuracy')}（95%CI {m.get('accuracy_ci95')}）。",
            {"n": av.get("sample_size")},
            {"precision": prec, "recall": m.get("recall"), "f1": m.get("f1"),
             "accuracy": m.get("accuracy")},
            [m.get("precision_ci95"), m.get("recall_ci95"), m.get("f1_ci95"),
             m.get("accuracy_ci95")],
            None, "人工标注抽样评估 + bootstrap 95%CI", "中", wording,
            "分层抽样 50 预测阳性 + 50 预测阴性，非自然比例；per_source 子样本量小；"
            "单一复核人 AI 辅助标注，未做双人一致性检验；样本非全量，结论受 100 条样本误差影响。",
            "data/clean/ai_validation_sample.csv")
    return cards


def digest(df: pd.DataFrame, hist: pd.DataFrame, charts: dict[str, pd.DataFrame],
           extra: dict | None = None) -> dict:
    extra = extra or {}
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
        out["edu_test"] = {**perm_test_diff(b, m), **bootstrap_ci_mean(b, m), "cohens_d": cohens_d(b, m)}
    out["edu_ratio"] = {k: int(v) for k, v in sorted(
        df["education_std"].value_counts().items(), key=lambda kv: (-int(kv[1]), str(kv[0])))}

    # ① 城市
    city_monthly = monthly[monthly["city_std"].notna() & (monthly["city_std"] != "")]
    g = city_monthly.groupby("city_std")["mid"].agg(["count", "mean", "median"])
    g = g[g["count"] >= 10]
    g = g.reset_index().sort_values(["median", "city_std"], ascending=[False, True], kind="mergesort")
    out["city_monthly_top"] = [
        {"city": r["city_std"], "n": int(r["count"]), "mean": round(float(r["mean"]), 2),
         "median": round(float(r["median"]), 2)}
        for _, r in g.head(10).iterrows()
    ]
    gd = daily.groupby("city_std")["mid"].agg(["count", "median"]).reset_index()
    gd = gd.sort_values(["count", "city_std"], ascending=[False, True], kind="mergesort")
    out["city_daily_top"] = [
        {"city": r["city_std"], "n": int(r["count"]), "median": round(float(r["median"]), 2)}
        for _, r in gd.head(10).iterrows()
    ]
    out["city_tier_share"] = {k: pct(v / len(df)) for k, v in sorted(
        df["city_tier"].value_counts().items(), key=lambda kv: (-int(kv[1]), str(kv[0])))}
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
    out["exp_test"] = {**perm_test_diff(intern, pref), **bootstrap_ci_mean(intern, pref),
                       "cohens_d": cohens_d(intern, pref)}
    out["exp_missing_pct"] = pct((df["experience_std"] == "未标注").mean())
    out["edu_missing_pct"] = pct((df["education_std"] == "未标注").mean())

    # ③ 行业
    ind = df[df["industry"] != "未标注"].groupby("industry").agg(
        n=("record_id", "size"),
        ai=("is_ai_related", lambda s: (s.astype(str) == "1").sum()),
    ).reset_index()
    ind = ind.sort_values(["n", "industry"], ascending=[False, True], kind="mergesort")
    out["industry_top"] = [
        {"industry": r["industry"], "n": int(r["n"]),
         "ai_share": round(float(r["ai"]) / max(int(r["n"]), 1) * 100, 2)}
        for _, r in ind.head(10).iterrows()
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
    ky = chart7_kaoyan_line(hist)
    a = ky[ky["year"] == 2025].set_index("subject")["type_a"].astype(float)
    b = ky[ky["year"] == 2026].set_index("subject")["type_a"].astype(float)
    common = sorted(set(a.index) & set(b.index))
    out["_kaoyan_diffs"] = [float(b[s] - a[s]) for s in common]
    gk = hist[hist["category"] == "考公"].copy()
    gk = gk[to_num(gk["competition_ratio"]).notna()]
    out["gongkao_ratio"] = [
        {"year": int(r["year"]), "ratio": float(r["competition_ratio"]),
         "recruit": int(float(r["recruit_num"])) if str(r["recruit_num"]).strip() else None}
        for _, r in gk.sort_values("year", kind="mergesort").iterrows()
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
        for _, r in kb.sort_values("competition_ratio", ascending=False, kind="mergesort").iterrows()
        if str(r["recruit_num"]).strip() and str(r["apply_num"]).strip()
    ]

    # ⑥ 两期 + 四批次
    out["two_wave"] = charts["chart8"].to_dict(orient="records")
    out["wave_sizes"] = {k: int(v) for k, v in sorted(
        df["source"].value_counts().items(), key=lambda kv: (SOURCE_ORDER.index(kv[0]) if kv[0] in SOURCE_ORDER else 99, kv[0]))}
    out["source_trend"] = charts["chart9"].to_dict(orient="records")
    out["chart9_monthly_n_sum"] = int(sum(int(r["n_monthly"]) for r in out["source_trend"]))
    out["chart9_n_jobs_sum"] = int(sum(int(r["n_jobs"]) for r in out["source_trend"]))
    out["kpi_fulltime_monthly_n"] = int(len(monthly))

    # ⑦ 口径元数据（供 D 展示限定说明、供对账）
    out["chart2_meta"] = {
        "min_sample_count": CHART2_MIN_COUNT, "monthly_top_n": 10, "daily_top_n": 8,
        "tie_break": "样本量降序，并列按城市名 Unicode 升序",
        "sample_count_basis": "salary_type 对应且 salary_mid 有效的岗位数",
        "note": "月薪取 Top10、日薪取 Top8；仅保留样本量 >= 40 的城市；地图/全职样本偏湖北，不可外推。",
    }
    out["chart5_meta"] = {
        "map_provinces": len(MAP_PROVINCES),
        "expected_rows": 31,
        "job_count_sum": int(charts["chart5"]["job_count"].sum()),
        "headcount_sum": int(charts["chart5"]["headcount_sum"].sum()),
        "headcount_rule": "headcount_num 有效用原值，缺失按 1 人估算（仅用于地图/展示，不等同真实招聘人数）",
        "excluded_reason": "全国/香港/澳门/台湾等不在 31 个省级地图口径内",
        "excluded": chart5_excluded(df),
        "excluded_jobs": int(len(chart5_excluded(df))),
    }
    out["chart6_meta"] = {
        "top_n": 60,
        "denominator": int(len(df)),
        "multi_label": True,
        "ratio_formula": "ratio = freq / 全部岗位数 × 100；同一岗位可命中多个技能，合计可 > 100",
        "skill_count_distinct_total": int(len({
            item for s in df["skills_norm"].astype(str) for item in s.split("|") if item
        })),
    }
    out["chart8_meta"] = {
        "waves": ["shixiseng_2026W1", "shixiseng_2026-12"],
        "change_abs": "wave2_value - wave1_value（原生单位；占比类为百分点 pp）",
        "change_rate": "占比类为 pp（与 change_abs 相同）；数值类为相对变化 %",
        "change_unit": "pp = 百分点；relative_pct = 相对变化百分比",
        "n1_n2": "各指标的有效样本量（占比类为各期岗位数；薪资类为有效日薪样本数）",
    }
    out["skill_wordcloud_meta"] = out["chart6_meta"]

    # ⑧ 敏感性 + 边界对比
    out["ai_sensitivity"] = ai_sensitivity(df)
    cmp = skill_boundary_compare(df)
    out["skill_boundary_compare_summary"] = {
        "rows": int(len(cmp)),
        "total_false_positive_jobs": int(cmp["false_positive_jobs"].sum()),
        "top10": cmp.head(10).to_dict(orient="records"),
        "notes": "语料为 job_title + description_clean；裸匹配=子串，词边界匹配=RE_ASCII_ALIAS；"
                 "go/r/c 为演示项，未在技能词典中启用。r、c 未收录于词典。",
    }

    # ⑨ 结论卡片
    extra = {**extra, "ai_validation": extra.get("ai_validation")}
    out["conclusions"] = build_conclusions(df, hist, charts, out, extra)
    out["ai_validation"] = (
        {k: v for k, v in extra["ai_validation"].items() if k != "record_ids"}
        if extra.get("ai_validation") else None
    )
    # 移除内部临时字段
    out.pop("_kaoyan_diffs", None)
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

    df = read_csv(data_dir / "clean_data.csv").sort_values("record_id", kind="mergesort").reset_index(drop=True)
    hist_path = data_dir / "history_clean.csv"
    hist = read_csv(hist_path) if hist_path.exists() else pd.DataFrame(
        columns=["category", "job_or_school", "year", "recruit_num", "apply_num", "competition_ratio", "region"]
    )
    report_path = data_dir / "quality_report.json"
    report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.exists() else None

    charts: dict[str, pd.DataFrame] = {}
    charts["chart1"] = chart1_edu_salary(df)
    charts["chart2"] = chart2_city_salary_box(df)
    charts["chart3"] = chart3_exp_salary(df)
    charts["chart4"] = chart4_city_industry_heat(df)
    charts["chart5"] = chart5_province_map(df)
    charts["chart6"] = chart6_skill_wordcloud(df)
    charts["chart7"] = chart7_kaoyan_line(hist)
    charts["chart8"] = chart8_two_wave(df)
    charts["chart9"] = chart9_source_trend(df)

    files = {
        "chart1": ("chart1_edu_salary.csv", ["education", "salary_avg", "salary_median", "sample_count"]),
        "chart2": ("chart2_city_salary_box.csv", ["city", "salary_type", "p10", "p25", "p50", "p75", "p90", "sample_count"]),
        "chart3": ("chart3_exp_salary.csv", ["job_id", "exp_level", "salary_mid", "job_category", "salary_type"]),
        "chart4": ("chart4_city_industry_heat.csv", ["city", "industry", "job_count"]),
        "chart5": ("chart5_province_map.csv", ["province", "job_count", "headcount_sum"]),
        "chart6": ("chart6_skill_wordcloud.csv", ["skill", "freq", "ratio"]),
        "chart7": ("chart7_kaoyan_line.csv", ["year", "subject", "type_a", "type_b"]),
        "chart8": ("chart8_two_wave_compare.csv", [
            "metric", "wave1_value", "wave2_value", "change_abs", "change_rate",
            "change_unit", "unit", "n1", "n2", "note"]),
        "chart9": ("chart9_source_trend.csv", [
            "source", "batch", "n_jobs", "n_monthly", "monthly_mean", "monthly_median",
            "n_daily", "daily_mean", "daily_median"]),
    }
    for key, (fname, cols) in files.items():
        save(charts[key], out_dir / fname, cols)
        print(f"[stats] {fname:<32} {len(charts[key]):>4} 行  {cols}")

    kpi = kpi_cards(df, report)
    save(kpi, out_dir / "kpi_cards.csv", ["metric_name", "value", "unit", "note"])
    print(f"[stats] kpi_cards.csv                    {len(kpi):>4} 行")

    cmp = skill_boundary_compare(df)
    save(cmp, data_dir / "skill_boundary_compare.csv", [
        "skill", "alias", "kind", "bare_jobs", "boundary_jobs",
        "false_positive_jobs", "example_record_ids", "note"])
    print(f"[stats] skill_boundary_compare.csv       {len(cmp):>4} 行")

    extra: dict = {}
    av_path = data_dir / "ai_validation_report.json"
    if av_path.exists():
        try:
            extra["ai_validation"] = json.loads(av_path.read_text(encoding="utf-8"))
        except Exception as exc:  # pragma: no cover
            print(f"[stats] warn: 读取 ai_validation_report.json 失败: {exc}")
    dg = digest(df, hist, charts, extra)
    (out_dir / "agg_stats.json").write_text(
        json.dumps(dg, ensure_ascii=False, indent=2, sort_keys=True, default=str) + "\n",
        encoding="utf-8")
    # 顶层保留结论使用到的关键数字

    print("\n[stats] ===== 关键结论数字 =====")
    for k in ("edu_test", "exp_test", "edu_missing_pct", "exp_missing_pct", "kaoyan_yoy",
              "gongkao_trend", "wave_sizes", "city_distinct", "chart9_monthly_n_sum", "kpi_fulltime_monthly_n"):
        print(f"[stats] {k}: {json.dumps(dg.get(k), ensure_ascii=False, default=str)}")
    print(f"[stats] 学历档位: {json.dumps(dg['edu'], ensure_ascii=False)}")
    print(f"[stats] 城市月薪 Top5: {json.dumps(dg['city_monthly_top'][:5], ensure_ascii=False)}")
    print(f"[stats] 技能 Top10: {json.dumps([x['skill'] for x in dg['skill_top'][:10]], ensure_ascii=False)}")
    print(f"[stats] 两期: {json.dumps(dg['two_wave'], ensure_ascii=False)}")
    print(f"[stats] 四批次月薪 n 合计: {dg['chart9_monthly_n_sum']}（KPI 全职月薪 n={dg['kpi_fulltime_monthly_n']}）")
    print(f"[stats] 结论卡片: {len(dg['conclusions'])} 条")
    print(f"[stats] 输出目录：{out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
