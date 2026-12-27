# -*- coding: utf-8 -*-
"""筛选联动聚合引擎（角色 D / 第5周 · 任务4）

设计原则：
    筛选联动需要"按条件重算"，但可视化工程师不做清洗、不改口径。
    本模块直接复用 C 角色已经清洗好的 clean_data.csv，只做「筛选 + 与 stats.py
    完全一致的聚合公式」，不重新发明指标。原始聚合 CSV（data/clean/agg/）在
    无筛选时仍由 data_loader 提供，保证默认视图与队友产出逐字一致。

筛选维度（对齐任务描述）：
    - city        城市（多选，按 city_std 匹配）
    - education   学历（单选）
    - category    类别（source_group：shixiseng / mohrss）
    - ai_only     AI 相关开关（附加维度，数据天然支持）
"""

from __future__ import annotations

import pandas as pd

from .data_loader import AGG_DIR

import os
CLEAN_DATA = AGG_DIR.parent / "clean_data.csv"


def load_clean() -> pd.DataFrame:
    df = pd.read_csv(CLEAN_DATA, dtype=str, keep_default_na=False)
    df["salary_mid_num"] = pd.to_numeric(df["salary_mid"], errors="coerce")
    df["is_ai_num"] = pd.to_numeric(df["is_ai_related"], errors="coerce").fillna(0)
    return df


def get_filter_options() -> dict:
    """返回前端筛选器的可选项。"""
    df = load_clean()
    cities = sorted(c for c in df["city_std"].dropna().unique().tolist() if c and c != "未知")
    # 城市太多（150+），只保留样本量 >= 15 的，保证筛选有意义
    counts = df["city_std"].value_counts()
    cities = [c for c in cities if counts.get(c, 0) >= 15]
    return {
        "cities": cities[:40],
        "educations": ["全部", "大专", "本科", "硕士", "博士", "不限"],
        "categories": [
            {"value": "all", "label": "全部岗位"},
            {"value": "shixiseng", "label": "实习岗位（实习僧）"},
            {"value": "mohrss", "label": "全职岗位（公共招聘网）"},
        ],
        "ai_options": [
            {"value": "all", "label": "全部"},
            {"value": "ai", "label": "仅 AI 相关"},
        ],
    }


def apply_filters(df: pd.DataFrame, city: str = "", education: str = "",
                  category: str = "all", ai: str = "all") -> pd.DataFrame:
    """按筛选参数过滤明细数据。city 支持逗号分隔的多选。"""
    out = df
    if category and category != "all":
        out = out[out["source_group"] == category]
    if education and education != "全部":
        out = out[out["education_std"] == education]
    if ai == "ai":
        out = out[out["is_ai_num"] == 1]
    if city:
        wanted = [c.strip() for c in city.split(",") if c.strip()]
        if wanted:
            out = out[out["city_std"].isin(wanted)]
    return out


def compute_kpi(df: pd.DataFrame) -> list[dict]:
    """实时 KPI：岗位总数 / 全职月薪中位 / 实习日薪中位 / AI 占比。

    口径与 kpi_cards.csv 完全一致：日薪月薪不混算，AI 占比按 is_ai_related。
    """
    n = len(df)
    monthly = pd.to_numeric(df.loc[df["salary_type"] == "monthly", "salary_mid"], errors="coerce").dropna()
    daily = pd.to_numeric(df.loc[df["salary_type"] == "daily", "salary_mid"], errors="coerce").dropna()
    ai_share = round(float(df["is_ai_num"].mean()) * 100, 2) if n else 0.0
    return [
        {"metric_name": "岗位总数", "value": int(n), "unit": "个",
         "note": f"当前筛选命中 {n} 条岗位"},
        {"metric_name": "全职平均月薪", "value": round(float(monthly.mean()), 2) if len(monthly) else 0,
         "unit": "元/月", "note": f"仅月薪岗 n={len(monthly)}，面议不计入"},
        {"metric_name": "实习日薪中位数", "value": round(float(daily.median()), 0) if len(daily) else 0,
         "unit": "元/天", "note": f"仅日薪岗 n={len(daily)}，日薪月薪不混算"},
        {"metric_name": "AI 相关岗位占比", "value": ai_share, "unit": "%",
         "note": "岗位名/描述/技能命中 AI 词表即计入"},
    ]


def compute_edu_salary(df: pd.DataFrame) -> dict:
    """学历 × 日薪（筛选联动版）——复用 stats.py 的分档与均值/中位口径。"""
    d = df[df["salary_type"] == "daily"].copy()
    order = ["大专", "本科", "硕士", "不限"]
    rows = []
    for edu in order:
        g = d[d["education_std"] == edu]
        if len(g) == 0:
            continue
        s = g["salary_mid_num"].dropna()
        if len(s) == 0:
            continue
        rows.append({
            "education": edu,
            "salary_avg": round(float(s.mean()), 2),
            "salary_median": float(s.median()),
            "sample_count": int(len(s)),
        })
    return {"categories": [r["education"] for r in rows],
            "avg": [r["salary_avg"] for r in rows],
            "median": [r["salary_median"] for r in rows],
            "samples": [r["sample_count"] for r in rows]}


def compute_skill_top(df: pd.DataFrame, topn: int = 15) -> dict:
    """技能词频 TopN（筛选联动版）——按 skills_norm 分号切分计数。"""
    from collections import Counter
    cnt: Counter = Counter()
    for raw in df["skills_norm"]:
        if not raw:
            continue
        for sk in str(raw).replace("|", ";").split(";"):
            sk = sk.strip()
            if sk:
                cnt[sk] += 1
    top = cnt.most_common(topn)
    return {"skills": [k for k, _ in top], "freqs": [v for _, v in top]}


def compute_city_count(df: pd.DataFrame, topn: int = 12) -> dict:
    """城市岗位数 TopN（筛选联动版）。"""
    vc = df[df["city_std"] != ""]["city_std"].value_counts().head(topn)
    return {"cities": vc.index.tolist(), "counts": [int(v) for v in vc.values]}


def compute_salary_trend(df: pd.DataFrame) -> dict:
    """按来源批次看薪资对比（双期联动版）。

    mohrss 包含主批次与分层批次两个 source 值，必须合并为「全职」，
    使全职样本量 n=1,843 与 kpi_cards.csv 的口径一致。
    """
    rows = []
    for srcs, label in [(["shixiseng_2026W1"], "W1 实习"),
                        (["shixiseng_2026-12"], "W2 实习"),
                        (["mohrss_2026W1", "mohrss_2026W1_strat"], "全职")]:
        g = df[df["source"].isin(srcs)]
        daily = pd.to_numeric(g.loc[g["salary_type"] == "daily", "salary_mid"], errors="coerce").dropna()
        monthly = pd.to_numeric(g.loc[g["salary_type"] == "monthly", "salary_mid"], errors="coerce").dropna()
        rows.append({"label": label, "n": int(len(g)),
                     "daily_median": float(daily.median()) if len(daily) else 0,
                     "monthly_median": float(monthly.median()) if len(monthly) else 0})
    return {"rows": rows}


def compute_filtered(chity: str = "", education: str = "", category: str = "all",
                     ai: str = "all") -> dict:
    """对外主入口：返回筛选后的全部聚合结果（供前端 setOption 增量更新）。"""
    df = apply_filters(load_clean(), chity, education, category, ai)
    return {
        "filters": {"city": chity, "education": education, "category": category, "ai": ai},
        "kpi": compute_kpi(df),
        "edu_salary": compute_edu_salary(df),
        "skill_top": compute_skill_top(df),
        "city_count": compute_city_count(df),
        "salary_trend": compute_salary_trend(df),
        "matched": int(len(df)),
    }
