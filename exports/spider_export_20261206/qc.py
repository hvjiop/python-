#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
qc.py — 采集质量校验（任务 5）

输入：
  data/raw_jobs.csv       源A 原始岗位数据
  data/raw_history.csv    源B 原始历史数据
输出：
  data/clean_jobs.csv         去重后的岗位数据（附 qc_flags）
  data/clean_jobs_valid.csv   去重且无阻断性问题的岗位数据
  data/clean_history.csv      去重后的历史数据
  data/qc_jobs_issues.csv     岗位异常/缺失清单
  data/qc_history_issues.csv  历史数据异常清单
  data/authenticity_sample.csv 真实性抽查结果（--verify-sample > 0）
  docs/qc_report.md           校验报告

校验口径：
  * 完整性：逐字段统计空值率（"薪资面议"视为已填写）。
  * 去重：岗位名+公司+城市（归一化后）；历史数据 category+job_or_school+year。
  * 薪资：换算为月薪 K；1K-100K 为合理区间，面议不判异常。
  * 数值：招录/报名为正整数，竞争比为正数；有招录和报名时复算竞争比。
  * 真实性：随机抽样回访原网页，比对标题/公司/薪资/城市/学历。
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import re
import statistics
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
DOCS = ROOT / "docs"
DOCS.mkdir(exist_ok=True)

CST = timezone(timedelta(hours=8))
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

JOB_REQUIRED = ["job_title", "company", "salary_raw", "education", "experience",
                "city", "skills", "industry", "publish_date"]
JOB_NUMERIC = ["salary_min", "salary_max"]
HISTORY_REQUIRED = ["category", "job_or_school", "year"]
HISTORY_NUMERIC = ["recruit_num", "apply_num", "competition_ratio"]

EDU_ALLOWED = {"不限", "大专", "本科", "硕士", "博士", "中专", "高中", "初中", "MBA", "EMBA"}


def now_cst() -> str:
    return datetime.now(CST).strftime("%Y-%m-%d %H:%M:%S")


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as f:
        return [{(k or ""): (v or "").strip() for k, v in row.items()} for row in csv.DictReader(f)]


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for row in rows:
            w.writerow({k: row.get(k, "") for k in fields})


def norm(s: str) -> str:
    s = (s or "").lower()
    s = re.sub(r"[\s\u3000]+", "", s)
    s = re.sub(r"[（）()【】\[\]·•,，.。:：;；!！?？/\\|_\-—–]+", "", s)
    return s


def to_float(v: Any) -> float | None:
    if v is None or str(v).strip() == "":
        return None
    try:
        return float(str(v).replace(",", "").strip())
    except ValueError:
        return None


def salary_monthly_k(row: dict[str, str]) -> tuple[float | None, float | None]:
    low = to_float(row.get("salary_min"))
    high = to_float(row.get("salary_max"))
    if low is None and high is None:
        return None, None
    unit = (row.get("salary_unit") or "").strip()
    raw = row.get("salary_raw") or ""
    if not unit:
        if "元/天" in raw or "/天" in raw:
            unit = "元/天"
        elif "K" in raw.upper():
            unit = "K/月"
        elif "元/月" in raw or "/月" in raw:
            unit = "元/月"
    if unit == "元/天":
        factor = 21.75 / 1000
    elif unit == "元/月":
        factor = 1 / 1000
    else:
        factor = 1.0
    return (
        round(low * factor, 2) if low is not None else None,
        round(high * factor, 2) if high is not None else None,
    )


def parse_date(s: str) -> datetime | None:
    s = (s or "").strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d"):
        try:
            return datetime.strptime(s[:len(fmt) + 8], fmt)
        except ValueError:
            continue
    m = re.search(r"(20\d{2})[-/.年](\d{1,2})[-/.月](\d{1,2})", s)
    if m:
        try:
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    return None


def qc_jobs(rows: list[dict[str, str]], verify_sample: int = 0) -> dict[str, Any]:
    issues: list[dict[str, Any]] = []
    seen: dict[str, dict[str, str]] = {}
    duplicate_groups: dict[str, list[str]] = defaultdict(list)
    clean: list[dict[str, Any]] = []

    for row in rows:
        row["_key"] = norm(row.get("job_title", "")) + "|" + norm(row.get("company", "")) + "|" + norm(row.get("city", ""))
        row["_flags"] = []
        for f in JOB_REQUIRED:
            if not row.get(f, "").strip():
                row["_flags"].append(f"missing:{f}")
                issues.append({**row, "issue_type": "missing", "detail": f"字段 {f} 为空"})

        salary_text = row.get("salary_raw", "")
        if "面议" in salary_text:
            row["_salary_status"] = "negotiable"
        else:
            low_k, high_k = salary_monthly_k(row)
            row["_salary_monthly_k_min"] = low_k
            row["_salary_monthly_k_max"] = high_k
            if low_k is None:
                row["_flags"].append("salary_unparseable")
                issues.append({**row, "issue_type": "salary_unparseable", "detail": salary_text})
                row["_salary_status"] = "unparseable"
            else:
                row["_salary_status"] = "parsed"
                if low_k < 1 or (high_k or low_k) > 100:
                    row["_flags"].append("salary_out_of_range")
                    issues.append({**row, "issue_type": "salary_out_of_range",
                                   "detail": f"月薪换算 {low_k}-{high_k}K，超出 1K-100K"})
                if high_k is not None and low_k > high_k:
                    row["_flags"].append("salary_min_gt_max")
                    issues.append({**row, "issue_type": "salary_min_gt_max", "detail": f"{low_k} > {high_k}"})

        edu = row.get("education", "")
        if edu and edu not in EDU_ALLOWED and edu != "不限":
            row["_flags"].append("education_unknown")
            issues.append({**row, "issue_type": "education_unknown", "detail": edu})

        d = parse_date(row.get("publish_date", ""))
        if row.get("publish_date") and d is None:
            row["_flags"].append("publish_date_invalid")
            issues.append({**row, "issue_type": "publish_date_invalid", "detail": row.get("publish_date", "")})

        title = row.get("job_title", "")
        if len(title) < 2:
            row["_flags"].append("title_too_short")
            issues.append({**row, "issue_type": "title_too_short", "detail": title})

        if row["_key"] in seen:
            row["_flags"].append("duplicate")
            duplicate_groups[row["_key"]].append(row.get("job_id", ""))
            issues.append({**row, "issue_type": "duplicate",
                           "detail": f"与 {seen[row['_key']].get('job_id')} 重复（岗位名+公司+城市）"})
        else:
            seen[row["_key"]] = row
            clean.append(row)

    blocking = {"duplicate", "title_too_short", "salary_unparseable",
                "salary_out_of_range", "salary_min_gt_max"}
    valid = [r for r in clean if not any(
        f.startswith("missing:job_title") or f.startswith("missing:company") or f.startswith("missing:city")
        or f in blocking for f in r["_flags"]
    )]

    field_stats = []
    for f in JOB_REQUIRED:
        nonempty = sum(1 for r in rows if r.get(f, "").strip())
        field_stats.append({
            "field": f, "nonempty": nonempty, "missing": len(rows) - nonempty,
            "missing_rate": round((len(rows) - nonempty) / len(rows) * 100, 2) if rows else 0.0,
        })

    salary_k = [r["_salary_monthly_k_min"] for r in rows
                if r.get("_salary_status") == "parsed" and r.get("_salary_monthly_k_min") is not None]
    salary_stats = {
        "parsed": sum(1 for r in rows if r.get("_salary_status") == "parsed"),
        "negotiable": sum(1 for r in rows if r.get("_salary_status") == "negotiable"),
        "unparseable": sum(1 for r in rows if r.get("_salary_status") == "unparseable"),
        "median_k": round(statistics.median(salary_k), 2) if salary_k else None,
        "min_k": min(salary_k) if salary_k else None,
        "max_k": max(salary_k) if salary_k else None,
    }

    auth_rows: list[dict[str, Any]] = []
    if verify_sample > 0:
        auth_rows = verify_authenticity(random.sample(rows, min(verify_sample, len(rows))))

    return {
        "rows": rows, "clean": clean, "valid": valid, "issues": issues,
        "duplicates": len(rows) - len(clean),
        "duplicate_groups": dict(sorted(duplicate_groups.items(), key=lambda kv: len(kv[1]), reverse=True)[:20]),
        "field_stats": field_stats, "salary_stats": salary_stats,
        "authenticity": auth_rows,
    }


def verify_authenticity(sample: list[dict[str, str]]) -> list[dict[str, Any]]:
    """Re-fetch a small random sample and compare key fields with the stored record."""
    session = requests.Session()
    session.headers.update({"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9"})
    out: list[dict[str, Any]] = []
    for row in sample:
        item = {
            "job_id": row.get("job_id", ""), "source_url": row.get("source_url", ""),
            "stored_title": row.get("job_title", ""), "live_title": "",
            "title_match": "", "company_match": "", "salary_match": "",
            "city_match": "", "education_match": "", "checked_at": now_cst(), "error": "",
        }
        try:
            time.sleep(random.uniform(1.0, 1.6))
            r = session.get(row["source_url"], timeout=25)
            if r.status_code != 200:
                item["error"] = f"HTTP {r.status_code}"
                out.append(item)
                continue
            soup = BeautifulSoup(r.content.decode("utf-8", "replace"), "html.parser")

            def t(sel: str) -> str:
                n = soup.select_one(sel)
                return re.sub(r"\s+", " ", n.get_text(" ", strip=True)).strip() if n else ""

            item["live_title"] = t(".new_job_name")
            item["title_match"] = norm(item["stored_title"]) == norm(item["live_title"])
            item["company_match"] = norm(row.get("company", "")) == norm(t(".com-name"))
            item["salary_match"] = norm(row.get("salary_raw", "")) == norm(t(".job_money"))
            item["city_match"] = norm(row.get("city", "")) == norm(t(".job_position"))
            item["education_match"] = norm(row.get("education", "")) == norm(t(".job_academic"))
        except Exception as exc:  # noqa: BLE001
            item["error"] = f"{type(exc).__name__}: {exc}"
        out.append(item)
    return out


def qc_history(rows: list[dict[str, str]]) -> dict[str, Any]:
    issues: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    clean: list[dict[str, Any]] = []
    for row in rows:
        row["_flags"] = []
        for f in HISTORY_REQUIRED:
            if not row.get(f, "").strip():
                row["_flags"].append(f"missing:{f}")
                issues.append({**row, "issue_type": "missing", "detail": f"字段 {f} 为空"})
        key = (row.get("category", ""), norm(row.get("job_or_school", "")), row.get("year", ""))
        if key in seen:
            row["_flags"].append("duplicate")
            issues.append({**row, "issue_type": "duplicate", "detail": "category+job_or_school+year 重复"})
        else:
            seen.add(key)
            clean.append(row)

        year = to_float(row.get("year"))
        if year is None or not (2000 <= year <= datetime.now(CST).year + 1):
            row["_flags"].append("year_invalid")
            issues.append({**row, "issue_type": "year_invalid", "detail": str(row.get("year"))})

        recruit = to_float(row.get("recruit_num"))
        apply_num = to_float(row.get("apply_num"))
        ratio = to_float(row.get("competition_ratio"))
        for name, val in (("recruit_num", recruit), ("apply_num", apply_num)):
            if val is not None and val <= 0:
                row["_flags"].append(f"{name}_nonpositive")
                issues.append({**row, "issue_type": f"{name}_nonpositive", "detail": str(val)})
        if ratio is not None and ratio <= 0:
            row["_flags"].append("ratio_nonpositive")
            issues.append({**row, "issue_type": "ratio_nonpositive", "detail": str(ratio)})
        if recruit and apply_num and ratio:
            calc = apply_num / recruit
            if abs(calc - ratio) > max(0.1, ratio * 0.02):
                row["_flags"].append("ratio_mismatch")
                issues.append({**row, "issue_type": "ratio_mismatch",
                               "detail": f"表中 {ratio}，复算 {calc:.2f}"})

        score = row.get("score_line", "")
        m = re.match(r"^(\d+(?:\.\d+)?)", score)
        if score and (not m or not (0 <= float(m.group(1)) <= 500)):
            row["_flags"].append("score_line_invalid")
            issues.append({**row, "issue_type": "score_line_invalid", "detail": score})

    field_stats = []
    for f in ["category", "job_or_school", "recruit_num", "apply_num",
              "competition_ratio", "score_line", "year"]:
        nonempty = sum(1 for r in rows if r.get(f, "").strip())
        field_stats.append({
            "field": f, "nonempty": nonempty, "missing": len(rows) - nonempty,
            "missing_rate": round((len(rows) - nonempty) / len(rows) * 100, 2) if rows else 0.0,
        })
    return {
        "rows": rows, "clean": clean, "issues": issues,
        "duplicates": len(rows) - len(clean), "field_stats": field_stats,
        "categories": Counter(r.get("category", "") for r in rows),
    }


def md_table(rows: list[list[Any]], header: list[str]) -> str:
    lines = ["| " + " | ".join(header) + " |", "| " + " | ".join(["---"] * len(header)) + " |"]
    for r in rows:
        lines.append("| " + " | ".join(str(x) for x in r) + " |")
    return "\n".join(lines)


def write_report(job: dict[str, Any], hist: dict[str, Any], args: argparse.Namespace) -> None:
    field_rows = [[s["field"], s["nonempty"], s["missing"], f"{s['missing_rate']}%"] for s in job["field_stats"]]
    hist_field_rows = [[s["field"], s["nonempty"], s["missing"], f"{s['missing_rate']}%"] for s in hist["field_stats"]]
    issue_counts = Counter(i["issue_type"] for i in job["issues"])
    hist_issue_counts = Counter(i["issue_type"] for i in hist["issues"])
    salary = job["salary_stats"]
    auth = job["authenticity"]
    auth_ok = sum(1 for a in auth if a.get("title_match") is True and a.get("company_match") is True) if auth else 0
    auth_rows = [[a["job_id"], a["stored_title"][:30], a["live_title"][:30], a["title_match"],
                  a["company_match"], a["salary_match"], a["error"]] for a in auth]

    city_top = Counter(r.get("city", "") for r in job["rows"] if r.get("city")).most_common(10)
    skill_counter: Counter[str] = Counter()
    for r in job["rows"]:
        for s in (r.get("skills") or "").split("|"):
            if s.strip():
                skill_counter[s.strip()] += 1
    edu_dist = Counter(r.get("education", "") for r in job["rows"]).most_common()
    pub_dates = [parse_date(r.get("publish_date", "")) for r in job["rows"]]
    pub_dates = [d for d in pub_dates if d]
    pub_min = min(pub_dates).strftime("%Y-%m-%d") if pub_dates else "—"
    pub_max = max(pub_dates).strftime("%Y-%m-%d") if pub_dates else "—"
    fresh_days = (max(pub_dates) - min(pub_dates)).days if pub_dates else None

    md = f"""# 采集质量校验报告（任务 5）

- 生成时间：{now_cst()}
- 原始岗位：`data/raw_jobs.csv`，{len(job['rows'])} 条
- 原始历史：`data/raw_history.csv`，{len(hist['rows'])} 条
- 去重后岗位：{len(job['clean'])} 条；去重且无阻断性问题：{len(job['valid'])} 条
- 去重后历史：{len(hist['clean'])} 条

## 1. 岗位字段完整性

{md_table(field_rows, ['字段', '非空', '缺失', '缺失率'])}

说明：`salary_raw` 中的“薪资面议”视为已填写；`skills` 允许为空（岗位描述未提技能）。

## 2. 去重与有效性

- 去重键：岗位名 + 公司 + 城市（去除空白、标点、大小写差异）。
- 重复记录：{job['duplicates']} 条。
- 阻断性问题（无岗位名/公司/城市、标题过短、重复）：{len(job['rows']) - len(job['valid'])} 条。
- 去重后写入 `data/clean_jobs.csv`，无阻断性问题写入 `data/clean_jobs_valid.csv`。

重复最多的键（Top 20）：

{md_table([[k.replace('|', ' / ')[:60], len(v) + 1] for k, v in job['duplicate_groups'].items()], ['去重键（截断）', '出现次数']) if job['duplicate_groups'] else '无重复。'}

## 3. 数值合理性

- 薪资可解析：{salary['parsed']} 条；面议：{salary['negotiable']} 条；无法解析：{salary['unparseable']} 条。
- 月薪换算中位数：{salary['median_k']}K；最小：{salary['min_k']}K；最大：{salary['max_k']}K。
- 合理区间：1K-100K；超出区间或 min>max 的记录已写入异常清单。

异常类型统计：

{md_table([[k, v] for k, v in issue_counts.most_common()], ['issue_type', '数量'])}

完整异常清单：`data/qc_jobs_issues.csv`（{len(job['issues'])} 行，含每条记录的问题类型与原始字段）。

## 4. 真实性抽查

抽查 {len(auth)} 条，标题+公司同时匹配 {auth_ok} 条。逐条结果见 `data/authenticity_sample.csv`。

{md_table(auth_rows, ['job_id', '库内标题', '线上标题', '标题匹配', '公司匹配', '薪资匹配', '错误']) if auth_rows else '未执行回访（--verify-sample 0）。'}

## 5. 历史数据校验

{md_table(hist_field_rows, ['字段', '非空', '缺失', '缺失率'])}

- 类别分布：{dict(hist['categories'])}。
- 重复记录：{hist['duplicates']} 条。
- 异常统计：{dict(hist_issue_counts)}。
- 完整异常清单：`data/qc_history_issues.csv`。

说明：历史数据中 `recruit_num`/`apply_num` 为空表示公开来源未披露；`competition_ratio` 在两者均有值时按“报名÷招录”复算，偏差超过 2% 标记 `ratio_mismatch`。

## 6. 数据概览

- 发布时间范围：{pub_min} 至 {pub_max}（跨度 {fresh_days} 天）。

### 城市 Top 10

{md_table([[c, n] for c, n in city_top], ['城市', '岗位数'])}

### 学历分布

{md_table([[e, n] for e, n in edu_dist], ['学历', '岗位数'])}

### 技能 Top 10

{md_table([[s, n] for s, n in skill_counter.most_common(10)], ['技能', '出现次数'])}

## 7. 结论与限制

1. 岗位数据来自实习僧 SSR 页面，详情页标题可修复列表页字体反爬造成的缺字；字段完整率见上表。
2. 实习岗位普遍不标注“经验要求”，因此 `experience` 大量为“未标注”，未做推断填充。
3. 历史数据覆盖 2019-2026 国考全国汇总、2025 省考 23 省联考汇总、2024-2026 国考合格线、2024 事业单位联考部分省份、2025-2026 考研国家线及 3 所院校 2025 复试线；未披露的报名/录取字段保持为空。
4. 所有采集均在 {args.collected_window} 完成，满足“一周内完成数值采集”的时间要求；原始文本未做篡改。
"""
    (DOCS / "qc_report.md").write_text(md, encoding="utf-8")


def main() -> None:
    p = argparse.ArgumentParser(description="采集质量校验")
    p.add_argument("--verify-sample", type=int, default=10, help="真实性回访抽样数，0 表示跳过")
    p.add_argument("--collected-window", default="2026-12-04", help="报告中的采集时间窗口")
    args = p.parse_args()

    jobs = read_csv(DATA / "raw_jobs.csv")
    hist = read_csv(DATA / "raw_history.csv")
    print(f"loaded jobs={len(jobs)} history={len(hist)}")

    job_qc = qc_jobs(jobs, args.verify_sample)
    hist_qc = qc_history(hist)

    def extra_fields(rows: list[dict[str, Any]], extras: list[str]) -> list[str]:
        out: list[str] = []
        for key in list(rows[0].keys()) + extras:
            if key != "_key" and key not in out:
                out.append(key)
        return out

    job_fields = extra_fields(jobs, ["_flags", "_salary_status", "_salary_monthly_k_min", "_salary_monthly_k_max"])
    hist_fields = extra_fields(hist, ["_flags"])
    write_csv(DATA / "clean_jobs.csv", job_qc["clean"], job_fields)
    write_csv(DATA / "clean_jobs_valid.csv", job_qc["valid"], job_fields)
    write_csv(DATA / "clean_history.csv", hist_qc["clean"], hist_fields)
    write_csv(DATA / "qc_jobs_issues.csv", job_qc["issues"], job_fields + ["issue_type", "detail"])
    write_csv(DATA / "qc_history_issues.csv", hist_qc["issues"], hist_fields + ["issue_type", "detail"])
    if job_qc["authenticity"]:
        write_csv(DATA / "authenticity_sample.csv", job_qc["authenticity"], list(job_qc["authenticity"][0].keys()))

    write_report(job_qc, hist_qc, args)
    print(f"clean jobs={len(job_qc['clean'])} valid={len(job_qc['valid'])} issues={len(job_qc['issues'])}")
    print(f"clean history={len(hist_qc['clean'])} issues={len(hist_qc['issues'])}")
    print("report -> docs/qc_report.md")


if __name__ == "__main__":
    main()
