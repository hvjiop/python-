# -*- coding: utf-8 -*-
"""数据清洗脚本（角色 C 交付物 1/3）

输入
----
data/processed/jobs_recent_1y.csv   B 的清洗前岗位数据（3981 行 / 30 列）
data/raw_history.csv                B 的历史趋势数据（54 行）

输出
----
data/clean/clean_data.csv      清洗后的岗位明细（含派生字段）
data/clean/history_clean.csv   去重后的历史趋势数据
data/clean/anomaly_list.csv    异常清单（异常行保留原始值，只做标记）
data/clean/quality_report.json 质量报告（行数变化、缺失率、分布）

运行
----
    python -m src.clean.clean
    python -m src.clean.clean --data data/processed --out data/clean

设计说明见 docs/rules.md；本文件里的每条处理规则都有 RULE-xx 编号，可逐条对照。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

if __package__ in (None, ""):  # 允许 `python src/clean/clean.py` 这种直接运行方式
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from src.clean import dicts  # type: ignore
else:
    from . import dicts

# ---------------------------------------------------------------------------
# 规则常量
# ---------------------------------------------------------------------------
RULE_VERSIONS = "clean-v1"

# 日薪 / 月薪的合理区间。超出区间的值**不删除**，只标 anomaly 供分析层排除（RULE-R12）。
DAILY_RANGE = (30, 3000)        # 元/天
MONTHLY_RANGE = (800, 150_000)  # 元/月
WORKDAYS_PER_MONTH = 21.75      # 日薪 → 月等效的折算系数（法定月计薪天数）

# 关键字段：缺失即删行（RULE-R02）
KEY_FIELDS = ["job_title", "salary_raw", "city"]

# 非关键字段：缺失填「未标注」，不删行（RULE-R03）
NON_KEY_FIELDS = ["education", "experience", "industry", "skills"]

# 薪资正则（RULE-R05）
RE_RANGE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:-|~|～|—|－|至)\s*(\d+(?:\.\d+)?)\s*(元|k|K|千|万)?\s*[/／]\s*(月|天)")
RE_SINGLE = re.compile(r"(\d+(?:\.\d+)?)\s*(元|k|K|千|万)?\s*[/／]\s*(月|天)")
RE_K_RANGE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:-|~|～|—|－|至)\s*(\d+(?:\.\d+)?)\s*[kK]")
RE_K_UNDER = re.compile(r"(\d+(?:\.\d+)?)\s*[kK]\s*以下")
RE_K_OVER = re.compile(r"(\d+(?:\.\d+)?)\s*[kK]\s*以上")
RE_MONTHS = re.compile(r"[·・]?\s*(\d{1,2})\s*薪")

# 描述文本清洗（RULE-R07）
RE_HTML = re.compile(r"<[^>]+>")
RE_SPACES = re.compile(r"[ \t\u3000]+")
RE_MULTI_NL = re.compile(r"\n{3,}")
RE_NOISE_TAIL = re.compile(r"(举报|申请职位|投递简历|立即沟通|收藏|分享|返回顶部|扫一扫).{0,20}$")

# 技能匹配用词边界（RULE-R09）：英文/符号别名两侧不能紧邻字母数字
RE_ASCII_ALIAS = re.compile(r"(?<![A-Za-z0-9]){alias}(?![A-Za-z0-9])", re.I)

# AI 相关判定词（RULE-R13）
AI_TERMS = [
    "人工智能", "大模型", "大语言模型", "机器学习", "深度学习", "神经网络", "自然语言处理",
    "计算机视觉", "aigc", "gpt", "chatgpt", "llm", "nlp", "rag", "微调", "提示工程",
    "transformer", "强化学习", "算法工程师", "ai",
]
RE_AI = re.compile(
    r"(?<![A-Za-z0-9])(ai|gpt|chatgpt|llm|nlp|rag|aigc)(?![A-Za-z0-9])"
    r"|人工智能|大模型|大语言模型|机器学习|深度学习|神经网络|自然语言处理|计算机视觉|"
    r"微调|提示工程|transformer|强化学习|算法工程师",
    re.I,
)


_FULLWIDTH = {
    ord(ch): str(i) for i, ch in enumerate("０１２３４５６７８９")
}
_FULLWIDTH.update({ord("／"): "/", ord("．"): ".", ord("－"): "-", ord("～"): "-", ord("　"): " "})


def _norm(s: str) -> str:
    """RULE-R01：全角转半角、去不可见字符、去首尾空白。"""
    if s is None:
        return ""
    s = str(s)
    s = s.translate(_FULLWIDTH)
    s = s.replace("\u00a0", " ").replace("\u200b", "").replace("\ufeff", "")
    return s.strip()


def clean_description(s: str) -> str:
    """RULE-R07：去 HTML、压缩空白、去平台操作按钮类噪声。"""
    s = _norm(s)
    if not s:
        return ""
    s = RE_HTML.sub(" ", s)
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    s = RE_SPACES.sub(" ", s)
    s = RE_MULTI_NL.sub("\n\n", s)
    s = RE_NOISE_TAIL.sub("", s)
    return s.strip()


# ---------------------------------------------------------------------------
# RULE-R05 薪资解析
# ---------------------------------------------------------------------------
def parse_salary(raw: str, unit_hint: str = "") -> dict:
    """把 salary_raw 解析成结构化字段。

    返回 dict：
        salary_min / salary_max : 原始单位下的上下界（面议/无法解析为 None）
        salary_type             : monthly / daily / negotiable / unknown
        salary_months           : 12（默认）或 ·13薪 里的 13
        parse_status            : ok / negotiable / swapped / under / over / single / invalid / unknown
        anomaly                 : 异常标记（空字符串表示正常）

    特殊值处理：
        「薪资面议」→ salary_type=negotiable，数值留空，**保留该行**（实习岗常见，删掉会丢样本）；
        min>max     → 交换后标记 swapped（RULE-R12 保守取值）；
        min<=0      → 判为无效，数值留空；
        低于/高于合理区间 → 保留数值但标 anomaly，分析层排除。
    """
    out = {
        "salary_min": None,
        "salary_max": None,
        "salary_type": "unknown",
        "salary_months": 12,
        "parse_status": "unknown",
        "anomaly": "",
    }
    s = _norm(raw)
    if s in ("", "nan", "none", "null", "-"):
        return out

    if "面议" in s or "薪资面议" in s:
        out["salary_type"] = "negotiable"
        out["parse_status"] = "negotiable"
        return out

    months_m = RE_MONTHS.search(s)
    if months_m:
        out["salary_months"] = max(12, min(int(months_m.group(1)), 24))

    unit = unit_hint if unit_hint in ("元/月", "元/天") else ""

    # ① 带单位的区间：3000-5000元/月、150-200/天
    m = RE_RANGE.search(s)
    if m:
        lo, hi = float(m.group(1)), float(m.group(2))
        mult = {"万": 10000, "千": 1000, "k": 1000, "K": 1000}.get(m.group(3) or "", 1)
        lo, hi = lo * mult, hi * mult
        out["salary_type"] = "monthly" if m.group(4) in ("月", "月") else "daily"
        lo, hi = _ordered(lo, hi, out)
        out["salary_min"], out["salary_max"] = lo, hi
        out["parse_status"] = "swapped" if out["parse_status"] == "swapped" else "ok"
        return _post_validate(out)

    # ② 单值：5000元/月、150/天
    m = RE_SINGLE.search(s)
    if m:
        v = float(m.group(1))
        mult = {"万": 10000, "千": 1000, "k": 1000, "K": 1000}.get(m.group(2) or "", 1)
        v *= mult
        out["salary_type"] = "monthly" if m.group(3) == "月" else "daily"
        out["salary_min"] = out["salary_max"] = v
        out["parse_status"] = "single"
        return _post_validate(out)

    # ③ K 区间：10-15K（月薪，spec 里要求的格式）
    m = RE_K_RANGE.search(s)
    if m:
        lo, hi = float(m.group(1)) * 1000, float(m.group(2)) * 1000
        out["salary_type"] = "monthly"
        lo, hi = _ordered(lo, hi, out)
        out["salary_min"], out["salary_max"] = lo, hi
        out["parse_status"] = "ok" if out["parse_status"] != "swapped" else "swapped"
        return _post_validate(out)

    # ④ 15K以下 / 15K以上（单边区间）
    m = RE_K_UNDER.search(s)
    if m:
        out["salary_type"] = "monthly"
        out["salary_max"] = float(m.group(1)) * 1000
        out["parse_status"] = "under"
        return _post_validate(out)
    m = RE_K_OVER.search(s)
    if m:
        out["salary_type"] = "monthly"
        out["salary_min"] = float(m.group(1)) * 1000
        out["parse_status"] = "over"
        return _post_validate(out)

    # ⑤ 只有单位提示、没有数字：按面议处理
    if unit:
        out["salary_type"] = "negotiable" if unit == "元/月" else "daily"
        out["parse_status"] = "negotiable"
        return out

    out["parse_status"] = "invalid"
    out["anomaly"] = "salary_unparseable"
    return out


def _ordered(lo: float, hi: float, out: dict) -> tuple[float, float]:
    """RULE-R12：min>max 时交换并打标记，不丢数据。"""
    if hi < lo:
        out["parse_status"] = "swapped"
        out["anomaly"] = "salary_swapped"
        return hi, lo
    return lo, hi


def _post_validate(out: dict) -> dict:
    """校验区间合理性；无效值置空，越界值保留但打异常标记。"""
    lo, hi = out["salary_min"], out["salary_max"]
    if lo is None and hi is None:
        out["salary_type"] = "unknown"
        return out
    if lo is not None and lo <= 0:
        out["salary_min"] = out["salary_max"] = None
        out["salary_type"] = "unknown"
        out["parse_status"] = "invalid"
        out["anomaly"] = "salary_nonpositive"
        return out
    if lo is None and hi is not None and hi <= 0:
        out["salary_max"] = None
        out["salary_type"] = "unknown"
        out["parse_status"] = "invalid"
        out["anomaly"] = "salary_nonpositive"
        return out

    kind = out["salary_type"]
    real_lo = lo if lo is not None else (hi or 0)
    real_hi = hi if hi is not None else (lo or 0)
    if kind == "daily":
        low, high = DAILY_RANGE
    elif kind == "monthly":
        low, high = MONTHLY_RANGE
    else:
        return out
    if real_lo < low and not out["anomaly"]:
        out["anomaly"] = "salary_outlier_low"
    elif real_hi > high and not out["anomaly"]:
        out["anomaly"] = "salary_outlier_high"
    return out


def salary_mid_of(row: dict) -> float | None:
    """中点：(min+max)/2；只有单边时取该边（RULE-R06 的「保守取值」）。"""
    lo, hi = row.get("salary_min"), row.get("salary_max")
    if lo is not None and hi is not None:
        return (lo + hi) / 2
    return lo if lo is not None else hi


# ---------------------------------------------------------------------------
# RULE-R04 地区标准化
# ---------------------------------------------------------------------------
RE_JUNK_CITY = re.compile(r"^[省市\-—\s]+$")


def normalize_city(raw: str) -> tuple[str, str, str, str]:
    """返回 (city_std, province, city_tier, city_note)。"""
    s = _norm(raw)
    if not s or s.lower() in ("nan", "none"):
        return "", "未知", "未知", "missing"
    if s in ("北京市-北京市", "上海市-上海市", "天津市-天津市", "重庆市-重庆市"):
        base = s.split("-")[0]
        s = base
    if s.startswith("省-"):
        s = s[2:]
    if s in ("全国", "不限", "remote", "远程"):
        return "", "全国", "未知", "national"
    city, province, tier = dicts.lookup_city(s)
    if province == "未知":
        return city, "未知", "未知", "unmapped"
    if not city:
        return "", province, tier, "province_only"
    return city, province, tier, ""


# ---------------------------------------------------------------------------
# RULE-R08 学历 / 经验标准化
# ---------------------------------------------------------------------------
def normalize_education(raw: str) -> str:
    s = _norm(raw)
    if s in dicts.EDUCATION_MAP:
        return dicts.EDUCATION_MAP[s]
    for key, val in dicts.EDUCATION_MAP.items():
        if key and key != "nan" and key in s:
            return val
    return "未标注" if not s else "未标注"


def normalize_experience(raw: str) -> str:
    s = _norm(raw)
    if s in dicts.EXPERIENCE_MAP:
        return dicts.EXPERIENCE_MAP[s]
    # 兜底：抽取「x年以上 / x-y年」里的数字区间（RULE-R08）
    m = re.search(r"(\d+)\s*(?:-|~|～)\s*(\d+)\s*年", s)
    if m:
        lo, hi = int(m.group(1)), int(m.group(2))
        for label, (a, b) in {
            "1-3年": (1, 3), "3-5年": (3, 5), "5-10年": (5, 10), "10年以上": (10, 99),
        }.items():
            if lo == a and hi == b:
                return label
        if lo <= 1:
            return "1-3年"
    m = re.search(r"(\d+)\s*年以上", s)
    if m:
        n = int(m.group(1))
        if n >= 10:
            return "10年以上"
        if n >= 5:
            return "5-10年"
        if n >= 3:
            return "3-5年"
        return "1-3年"
    return "未标注" if not s else "未标注"


def exp_years_of(label: str) -> float | None:
    """经验档位 → 代表年限（用于相关性系数，取档位中点）。"""
    return {
        "在校/实习": 0.0, "经验优先": None, "1年以内": 0.5,
        "1-3年": 2.0, "3-5年": 4.0, "5-10年": 7.5, "10年以上": 12.0,
        "不限": None, "未标注": None,
    }.get(label)


# ---------------------------------------------------------------------------
# RULE-R10 技能抽取
# ---------------------------------------------------------------------------
def build_skill_index() -> list[tuple[str, str, re.Pattern | None]]:
    """把 SKILL_DICT 展开成 [(标准名, 分类, 匹配器)]，匹配器 None 表示中文子串匹配。"""
    index: list[tuple[str, str, re.Pattern | None]] = []
    for canon, (cat, aliases) in dicts.SKILL_DICT.items():
        for alias in [canon.lower(), *[a.lower() for a in aliases]]:
            alias = alias.strip()
            if not alias:
                continue
            if re.search(r"[a-z0-9+#.]", alias):
                pat = re.compile(RE_ASCII_ALIAS.pattern.format(alias=re.escape(alias)), re.I)
                index.append((canon, cat, pat))
            else:
                index.append((canon, cat, None))
    return index


SKILL_INDEX = build_skill_index()


def _skill_hit(text_lower: str, pat: re.Pattern | None, alias_lower: str = "") -> bool:
    if pat is not None:
        return pat.search(text_lower) is not None
    return alias_lower in text_lower if alias_lower else False


def extract_skills(skills_raw: str, description: str) -> tuple[list[str], list[str], list[str]]:
    """返回 (标准技能列表, 仅由描述文本命中的技能列表, 命中的分类列表)。

    ① 先用 `skills` 字段里的标签直接映射（RULE-R10）；
    ② 再用 description 文本做词典匹配兜底（RULE-R11）。
    第 ② 步单独回传，是为了做「两期对比」时统一口径：一期有 skills 标签、一期没有，
    只有纯文本挖掘的结果才可跨期比较（见 docs/rules.md RULE-R11）。
    """
    found: dict[str, str] = {}
    raw_labels = [x.strip() for x in _norm(skills_raw).split("|") if x.strip()]
    for label in raw_labels:
        label_low = label.lower()
        # 标签与标准名/别名的最长匹配
        best = None
        for canon, (cat, aliases) in dicts.SKILL_DICT.items():
            cands = [canon.lower(), *[a.lower() for a in aliases]]
            if label_low in cands or any(c and c in label_low for c in cands if len(c) >= 2):
                if best is None or len(canon) > len(best[0]):
                    best = (canon, cat)
        if best:
            found[best[0]] = best[1]
        elif len(label) >= 2:
            found[label] = "其他"

    desc_found: dict[str, str] = {}
    text = (description or "").lower()
    if text:
        for canon, cat, pat in SKILL_INDEX:
            if pat is not None:
                if pat.search(text):
                    desc_found[canon] = cat
            else:
                # 中文别名：需要至少 2 字，避免「ps」「ae」这类误命中
                for alias in [canon, *dicts.SKILL_DICT[canon][1]]:
                    if len(alias) >= 2 and alias.lower() in text:
                        desc_found[canon] = cat
                        break
    for canon, cat in desc_found.items():
        found.setdefault(canon, cat)

    skills = sorted(found)
    cats = sorted({c for c in found.values()})
    return skills, sorted(desc_found), cats


# ---------------------------------------------------------------------------
# RULE-R13 AI 相关判定
# ---------------------------------------------------------------------------
def is_ai_related(title: str, description: str, skills: list[str]) -> bool:
    text = f"{title}\n{description}"
    if RE_AI.search(text):
        return True
    return any(s in dicts.AI_SKILLS for s in skills)


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def load_jobs(data_dir: Path) -> pd.DataFrame:
    path = data_dir / "jobs_recent_1y.csv"
    if not path.exists():
        raise FileNotFoundError(f"找不到输入文件：{path}")
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    return df


def compute_headcount(raw: str) -> int | None:
    """RULE-R14：headcount 可能是 '65' 这类字符串，也可能是 '招5人'；解析不出就留空。"""
    s = _norm(raw)
    if not s:
        return None
    m = re.search(r"(\d{1,5})", s)
    if not m:
        return None
    n = int(m.group(1))
    return n if n > 0 else None


def clean_jobs(df: pd.DataFrame, report: dict) -> tuple[pd.DataFrame, list[dict]]:
    """逐行清洗 + 派生字段。返回 (清洗后 DataFrame, 异常清单)。"""
    n_raw = len(df)
    anomalies: list[dict] = []

    # ---- 基础规整 -------------------------------------------------------
    df["job_title"] = df["job_title"].map(_norm)
    df["company"] = df["company"].map(_norm)
    df["industry"] = df["industry"].map(_norm)
    df["skills_raw"] = df["skills"].map(_norm)
    df["salary_raw"] = df["salary_raw"].map(_norm)
    df["description_clean"] = df["description"].map(clean_description)

    # ---- RULE-R02 关键字段缺失 → 删行 -----------------------------------
    key_mask = (
        df["job_title"].str.len().gt(0)
        & df["salary_raw"].str.len().gt(0)
        & df["city"].map(lambda x: bool(_norm(x)))
    )
    dropped_key = int((~key_mask).sum())
    for _, row in df[~key_mask].iterrows():
        anomalies.append({
            "record_id": row.get("record_id", ""),
            "type": "drop_missing_key_field",
            "field": "job_title/salary_raw/city",
            "original": json.dumps(
                {"job_title": row["job_title"], "salary_raw": row["salary_raw"], "city": row["city"]},
                ensure_ascii=False,
            ),
            "action": "删除该行",
        })
    df = df[key_mask].copy()

    # ---- RULE-R04 地区 ---------------------------------------------------
    city_info = df["city"].map(normalize_city)
    df["city_std"] = city_info.map(lambda t: t[0])
    df["province"] = city_info.map(lambda t: t[1])
    df["city_tier"] = city_info.map(lambda t: t[2])
    df["city_note"] = city_info.map(lambda t: t[3])
    province_only = int((df["city_note"] == "province_only").sum())
    unmapped = int((df["city_note"] == "unmapped").sum())

    # ---- RULE-R05 薪资 ---------------------------------------------------
    parsed = [
        parse_salary(r, u)
        for r, u in zip(df["salary_raw"].tolist(), df["salary_unit"].fillna("").tolist())
    ]
    df["salary_min"] = [p["salary_min"] for p in parsed]
    df["salary_max"] = [p["salary_max"] for p in parsed]
    df["salary_type"] = [p["salary_type"] for p in parsed]
    df["salary_months"] = [p["salary_months"] for p in parsed]
    df["salary_parse_status"] = [p["parse_status"] for p in parsed]
    df["salary_anomaly"] = [p["anomaly"] for p in parsed]
    df["salary_mid"] = [salary_mid_of(p) for p in parsed]

    # 派生：月等效 / 年薪（RULE-R06）
    def month_equiv(row) -> float | None:
        mid = row["salary_mid"]
        if mid is None or pd.isna(mid):
            return None
        if row["salary_type"] == "daily":
            return round(float(mid) * WORKDAYS_PER_MONTH, 2)
        if row["salary_type"] == "monthly":
            return float(mid)
        return None

    df["salary_month_equiv"] = df.apply(month_equiv, axis=1)
    df["annual_salary"] = [
        None if (m is None or pd.isna(m)) else round(float(m) * int(n), 2)
        for m, n in zip(df["salary_month_equiv"].tolist(), df["salary_months"].tolist())
    ]

    # ---- RULE-R08 学历 / 经验 -------------------------------------------
    df["education_std"] = df["education"].map(normalize_education)
    df["experience_std"] = df["experience"].map(normalize_experience)
    df["exp_years"] = df["experience_std"].map(exp_years_of)
    df["education_rank"] = df["education_std"].map(dicts.EDUCATION_RANK)

    # ---- RULE-R10/R11 技能 + AI 判定 ------------------------------------
    skills_list, desc_list, cats_list = [], [], []
    for skills_raw, desc in zip(df["skills_raw"].tolist(), df["description_clean"].tolist()):
        s, d, c = extract_skills(skills_raw, desc)
        skills_list.append(s)
        desc_list.append(d)
        cats_list.append(c)
    df["skills_norm"] = ["|".join(s) for s in skills_list]
    df["skills_desc"] = ["|".join(s) for s in desc_list]
    df["skill_categories"] = ["|".join(c) for c in cats_list]
    df["skill_count"] = [len(s) for s in skills_list]
    df["skill_count_desc"] = [len(s) for s in desc_list]
    df["is_ai_related"] = [
        int(is_ai_related(t, d, s))
        for t, d, s in zip(df["job_title"].tolist(), df["description_clean"].tolist(), skills_list)
    ]

    # ---- RULE-R03 非关键字段缺失 → 填「未标注」 --------------------------
    for col in ("industry",):
        df[col] = df[col].replace("", "未标注")
    df["education"] = df["education"].replace("", "未标注")
    df["experience"] = df["experience"].replace("", "未标注")

    # ---- RULE-R14 人数 ---------------------------------------------------
    df["headcount_num"] = df["headcount"].map(compute_headcount)

    # ---- 时间（RULE-R17：publish_date 缺失时用 collected_at 兜底并留痕） ----
    df["publish_dt"] = pd.to_datetime(df["publish_date"], errors="coerce")
    fallback = df["publish_dt"].isna()
    if fallback.any():
        df.loc[fallback, "publish_dt"] = pd.to_datetime(
            df.loc[fallback, "collected_at"], errors="coerce"
        )
    df["date_source"] = ["publish_date" if not f else "collected_at" for f in fallback]
    df["year"] = df["publish_dt"].dt.year.astype("Int64")
    df["month"] = df["publish_dt"].dt.month.astype("Int64")
    bad_date = int(df["publish_dt"].isna().sum())

    # ---- RULE-R15 去重 ---------------------------------------------------
    df["_title_key"] = df["job_title"].str.replace(r"[\s【】\[\]()（）·\-—/]", "", regex=True)
    df["_company_key"] = df["company"].str.replace(r"[\s（）()·\-—]", "", regex=True)
    before = len(df)
    # 重复发布次数≈招聘量信号：先计数，再去重（保留输入顺序中的第一条，符合任务书）
    df["repost_count"] = df.groupby(["_title_key", "_company_key", "city_std"])["record_id"].transform("size")
    df = df.drop_duplicates(subset=["_title_key", "_company_key", "city_std"], keep="first")
    dup_removed = before - len(df)
    if dup_removed:
        anomalies.append({
            "record_id": "-",
            "type": "drop_duplicate_job",
            "field": "job_title+company+city",
            "original": f"重复 {dup_removed} 行（139 组左右，保留首次出现；重复次数存入 repost_count）",
            "action": "删除重复行",
        })
        report["dedup"] = {
            "key": "job_title+company+city_std",
            "removed_rows": int(dup_removed),
            "max_repost": int(df["repost_count"].max()),
            "repost_gt1_rows": int((df["repost_count"] > 1).sum()),
        }

    # ---- 明细里的异常行？薪资异常的**保留**，只记录 ----------------------
    for _, row in df[df["salary_anomaly"] != ""].iterrows():
        anomalies.append({
            "record_id": row["record_id"],
            "type": "salary_anomaly_kept",
            "field": "salary_raw",
            "original": row["salary_raw"],
            "action": f"保留原值，标记 {row['salary_anomaly']}",
        })

    # 额外：城市无法映射的记录（不进异常清单的「异常」，但报告里统计）
    report["city"]["province_only"] = province_only
    report["city"]["unmapped"] = unmapped
    report["rows"]["dropped_missing_key"] = dropped_key
    report["rows"]["dropped_duplicate"] = dup_removed
    report["rows"]["bad_publish_date"] = bad_date
    report["rows"]["salary_negotiable"] = int((df["salary_type"] == "negotiable").sum())
    report["rows"]["salary_unparseable"] = int((df["salary_parse_status"] == "invalid").sum())
    report["rows"]["salary_anomaly_rows"] = int((df["salary_anomaly"] != "").sum())
    report["rows"]["total_in"] = n_raw
    report["rows"]["total_out"] = len(df)

    return df, anomalies


def clean_history(path: Path, anomalies: list[dict]) -> pd.DataFrame:
    """历史趋势数据：按 category+job_or_school+year 去重（RULE-R16）。"""
    if not path.exists():
        return pd.DataFrame()
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    for col in ("category", "job_or_school", "field"):
        if col in df.columns:
            df[col] = df[col].map(_norm)
    before = len(df)
    df = df.drop_duplicates(subset=["category", "job_or_school", "year"], keep="first")
    removed = before - len(df)
    if removed:
        anomalies.append({
            "record_id": "history",
            "type": "drop_duplicate_history",
            "field": "category+job_or_school+year",
            "original": f"重复 {removed} 行（保留首次出现）",
            "action": "删除重复行",
        })
    return df


# ---------------------------------------------------------------------------
# 质量报告
# ---------------------------------------------------------------------------
def build_report(df: pd.DataFrame, history: pd.DataFrame, report: dict) -> dict:
    report.setdefault("rows", {})
    report.setdefault("city", {})
    report["rule_version"] = RULE_VERSIONS
    report["generated_at"] = pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S")
    report.setdefault("columns", {})
    report.setdefault("missing", {})
    report.setdefault("distributions", {})
    report.setdefault("salary", {})
    report["rows"]["history_in"] = int(len(history)) if len(history) else 0

    # 缺失率（对清洗后数据）：空串、None、NaN 都算缺失
    def _is_missing(v) -> bool:
        if v is None:
            return True
        if isinstance(v, float) and pd.isna(v):
            return True
        if isinstance(v, str) and not v.strip():
            return True
        return False

    miss = {}
    for col in df.columns:
        if col.startswith("_"):
            continue
        miss[col] = round(float(df[col].map(_is_missing).mean() * 100), 2)
    report["missing"] = dict(sorted(miss.items(), key=lambda kv: -kv[1]))

    # 关键分类分布
    for col in ("education_std", "experience_std", "city_tier", "salary_type", "source_group"):
        vc = df[col].value_counts()
        report["distributions"][col] = {str(k): int(v) for k, v in vc.head(30).items()}

    # 城市覆盖
    report["city"]["distinct_raw"] = int(df["city"].nunique())
    report["city"]["distinct_std"] = int(df["city_std"].nunique())
    report["city"]["province_known_rate"] = round(float((df["province"] != "未知").mean() * 100), 2)

    # 薪资覆盖
    valid_salary = df["salary_mid"].notna()
    report["salary"]["coverage_pct"] = round(float(valid_salary.mean() * 100), 2)
    for kind in ("monthly", "daily"):
        sub = df.loc[df["salary_type"] == kind, "salary_mid"].dropna()
        if len(sub):
            report["salary"][kind] = {
                "n": int(len(sub)),
                "mean": round(float(sub.mean()), 2),
                "median": round(float(sub.median()), 2),
                "min": round(float(sub.min()), 2),
                "max": round(float(sub.max()), 2),
            }
    report["salary"]["month_equiv_coverage_pct"] = round(float(df["salary_month_equiv"].notna().mean() * 100), 2)
    # IQR 异常：分析层会排除，这里先给出规模（RULE-R12）
    eq = df.loc[df["salary_type"].isin(["monthly", "daily"]), "salary_month_equiv"].dropna().astype(float)
    if len(eq) > 10:
        q1, q3 = float(eq.quantile(0.25)), float(eq.quantile(0.75))
        iqr = q3 - q1
        lo_f, hi_f = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        report["salary"]["iqr_bounds"] = [round(lo_f, 2), round(hi_f, 2)]
        report["salary"]["iqr_outlier_rows"] = int(((eq < lo_f) | (eq > hi_f)).sum())
        report["salary"]["iqr_outlier_pct"] = round(float(((eq < lo_f) | (eq > hi_f)).mean() * 100), 2)

    # 技能
    all_skills = Counter()
    for s in df["skills_norm"]:
        for item in str(s).split("|"):
            if item:
                all_skills[item] += 1
    report["skills"] = {
        "distinct": len(all_skills),
        "top30": dict(all_skills.most_common(30)),
        "zero_skill_rows": int((df["skill_count"] == 0).sum()),
    }
    report["ai_related_pct"] = round(float(df["is_ai_related"].mean() * 100), 2)
    report["dedup_key"] = "job_title+company+city_std（历史：category+job_or_school+year）"
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="岗位数据清洗")
    ap.add_argument("--data", default="data/processed", help="输入目录（含 jobs_recent_1y.csv）")
    ap.add_argument("--history", default="data/raw_history.csv", help="历史趋势原始文件")
    ap.add_argument("--out", default="data/clean", help="输出目录")
    args = ap.parse_args(argv)

    here = Path(__file__).resolve().parents[2]
    data_dir = Path(args.data) if Path(args.data).is_absolute() else here / args.data
    out_dir = Path(args.out) if Path(args.out).is_absolute() else here / args.out
    hist_path = Path(args.history) if Path(args.history).is_absolute() else here / args.history
    out_dir.mkdir(parents=True, exist_ok=True)

    df_raw = load_jobs(data_dir)
    report: dict = {"city": {}, "rows": {}}
    anomalies: list[dict] = []
    df, anomalies = clean_jobs(df_raw, report)

    history = clean_history(hist_path, anomalies)
    build_report(df, history, report)

    # 列顺序：业务字段在前、派生字段在后，便于人工核对
    ordered = [
        "record_id", "job_title", "company", "city", "city_std", "province", "city_tier", "city_note",
        "salary_raw", "salary_min", "salary_max", "salary_type", "salary_months", "salary_mid",
        "salary_month_equiv", "annual_salary", "salary_parse_status", "salary_anomaly",
        "education", "education_std", "education_rank", "experience", "experience_std", "exp_years",
        "industry", "skills_raw", "skills_norm", "skills_desc", "skill_categories",
        "skill_count", "skill_count_desc", "is_ai_related",
        "description_clean", "publish_date", "publish_dt", "year", "month",
        "source", "source_group", "job_category", "headcount", "headcount_num",
        "days_per_week", "duration", "area_code", "date_basis", "repost_count",
    ]
    ordered = [c for c in ordered if c in df.columns] + [c for c in df.columns if c not in ordered and not c.startswith("_")]
    df_out = df[ordered].copy()

    clean_path = out_dir / "clean_data.csv"
    df_out.to_csv(clean_path, index=False, encoding="utf-8-sig")

    if len(history):
        history.to_csv(out_dir / "history_clean.csv", index=False, encoding="utf-8-sig")

    an_df = pd.DataFrame(anomalies)
    if len(an_df):
        an_df.to_csv(out_dir / "anomaly_list.csv", index=False, encoding="utf-8-sig")
    else:
        pd.DataFrame(columns=["record_id", "type", "field", "original", "action"]).to_csv(
            out_dir / "anomaly_list.csv", index=False, encoding="utf-8-sig"
        )

    report["outputs"] = {
        "clean_data": str(clean_path.name),
        "rows": int(len(df_out)),
        "columns": int(df_out.shape[1]),
    }
    (out_dir / "quality_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(f"[clean] 输入 {report['rows'].get('total_in', 0)} 行 → 输出 {len(df_out)} 行 / {df_out.shape[1]} 列")
    print(f"[clean] 删关键字段缺失 {report['rows'].get('dropped_missing_key', 0)} 行，"
          f"删重复 {report['rows'].get('dropped_duplicate', 0)} 行")
    print(f"[clean] 薪资解析覆盖 {report['salary'].get('coverage_pct', 0)}%，"
          f"异常行 {report['rows'].get('salary_anomaly_rows', 0)} 行")
    print(f"[clean] 地区：{report['city'].get('distinct_raw', 0)} 个原始城市 → "
          f"{report['city'].get('distinct_std', 0)} 个标准城市，省份识别率 "
          f"{report['city'].get('province_known_rate', 0)}%")
    print(f"[clean] 技能：{report['skills'].get('distinct', 0)} 个标准技能，AI 相关岗位 "
          f"{report['ai_related_pct']}%")
    print(f"[clean] 输出目录：{out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
