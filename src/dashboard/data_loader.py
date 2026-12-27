# -*- coding: utf-8 -*-
"""大屏数据加载器（角色 D / 第4周）

原则（见 docs/接口契约.md §2.1）：
    只读 data/clean/agg/ 目录下 C 角色产出的 8 张图 CSV + KPI CSV，
    绝不碰原始数据、绝不自己清洗、绝不重新计算指标。

本模块只做两件事：
    1. 读 CSV（UTF-8-sig 兼容 BOM）
    2. 做最小的显示层整形（排序、取 TopN、数值转 float），不改变指标口径
"""

from pathlib import Path

import pandas as pd

# data/clean/agg/ 相对本文件的绝对路径
AGG_DIR = Path(__file__).resolve().parents[2] / "data" / "clean" / "agg"


def _read(name: str) -> pd.DataFrame:
    return pd.read_csv(AGG_DIR / name, dtype=str, keep_default_na=False)


def load_edu_salary() -> pd.DataFrame:
    """学历 × 薪资（日薪）：education, salary_avg, salary_median, sample_count"""
    df = _read("chart1_edu_salary.csv")
    for c in ("salary_avg", "salary_median", "sample_count"):
        df[c] = pd.to_numeric(df[c])
    order = ["大专", "本科", "硕士", "不限"]
    df["_o"] = df["education"].map({v: i for i, v in enumerate(order)}).fillna(99)
    return df.sort_values("_o").reset_index(drop=True)


def load_city_salary_box() -> pd.DataFrame:
    """城市 × 薪资分位：monthly(元/月) 与 daily(元/天) 两类，分开呈现不混算。"""
    df = _read("chart2_city_salary_box.csv")
    for c in ("p10", "p25", "p50", "p75", "p90", "sample_count"):
        df[c] = pd.to_numeric(df[c])
    return df


def load_exp_salary() -> pd.DataFrame:
    """经验 × 日薪明细（散点）：job_id, exp_level, salary_mid, salary_type"""
    df = _read("chart3_exp_salary.csv")
    df["salary_mid"] = pd.to_numeric(df["salary_mid"])
    return df


def load_city_industry_heat() -> pd.DataFrame:
    """城市 × 行业岗位数：city, industry, job_count"""
    df = _read("chart4_city_industry_heat.csv")
    df["job_count"] = pd.to_numeric(df["job_count"])
    return df


def load_province_map() -> pd.DataFrame:
    """省份 × 岗位数/招聘人数：province, job_count, headcount_sum"""
    df = _read("chart5_province_map.csv")
    for c in ("job_count", "headcount_sum"):
        df[c] = pd.to_numeric(df[c])
    return df


def load_skill_wordcloud() -> pd.DataFrame:
    """技能词频：skill, freq, ratio"""
    df = _read("chart6_skill_wordcloud.csv")
    for c in ("freq", "ratio"):
        df[c] = pd.to_numeric(df[c])
    return df


def load_kaoyan_line() -> pd.DataFrame:
    """考研国家线：year, subject, type_a, type_b"""
    df = _read("chart7_kaoyan_line.csv")
    for c in ("year", "type_a"):
        df[c] = pd.to_numeric(df[c])
    return df


def load_two_wave() -> pd.DataFrame:
    """两期对比：metric, wave1_value, wave2_value, change_rate"""
    df = _read("chart8_two_wave_compare.csv")
    for c in ("wave1_value", "wave2_value", "change_rate"):
        df[c] = pd.to_numeric(df[c])
    return df


def load_kpi() -> pd.DataFrame:
    """KPI 卡片：metric_name, value, unit, note"""
    df = _read("kpi_cards.csv")
    df["value"] = pd.to_numeric(df["value"])
    return df


def check_agg_available() -> bool:
    """检查 8 张图数据 + KPI 是否齐全，供主脚本启动前自检。"""
    needed = [f"chart{i}_*.csv" for i in range(1, 9)] + ["kpi_cards.csv"]
    return all(any(AGG_DIR.glob(p)) for p in needed)
