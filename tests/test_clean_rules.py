"""C-01/C-07 clean rule tests: salary, city, skills, missing/anomaly, encoding, time, dedup."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.clean.clean import (  # noqa: E402
    _fmt_iso,
    clean_description,
    clean_history,
    clean_jobs,
    compute_headcount,
    decode_escapes,
    exp_years_of,
    extract_skills,
    is_ai_related,
    mask_pii,
    normalize_city,
    normalize_education,
    normalize_experience,
    parse_salary,
    salary_mid_of,
)


class SalaryRuleTests(unittest.TestCase):
    def test_monthly_daily_and_negotiable_parsing(self):
        monthly = parse_salary("3000-5000元/月")
        self.assertEqual((monthly["salary_min"], monthly["salary_max"], monthly["salary_type"]),
                         (3000.0, 5000.0, "monthly"))
        self.assertEqual(monthly["parse_status"], "ok")
        self.assertEqual(salary_mid_of(monthly), 4000.0)

        daily = parse_salary("150-200/天")
        self.assertEqual((daily["salary_min"], daily["salary_max"], daily["salary_type"]),
                         (150.0, 200.0, "daily"))

        single = parse_salary("5000元/月")
        self.assertEqual(single["parse_status"], "single")
        self.assertEqual(salary_mid_of(single), 5000.0)

        negotiated = parse_salary("薪资面议")
        self.assertEqual(negotiated["salary_type"], "negotiable")
        self.assertEqual(negotiated["parse_status"], "negotiable")
        self.assertIsNone(salary_mid_of(negotiated))

    def test_k_notation_and_one_sided_ranges(self):
        k_range = parse_salary("10-15K")
        self.assertEqual((k_range["salary_min"], k_range["salary_max"], k_range["salary_type"]),
                         (10000.0, 15000.0, "monthly"))
        under = parse_salary("15K以下")
        self.assertEqual((under["salary_min"], under["salary_max"], under["parse_status"]),
                         (None, 15000.0, "under"))
        over = parse_salary("15K以上")
        self.assertEqual((over["salary_min"], over["salary_max"], over["parse_status"]),
                         (15000.0, None, "over"))
        self.assertEqual(salary_mid_of(over), 15000.0)

    def test_swapped_nonpositive_low_outlier_and_invalid(self):
        swapped = parse_salary("5000-3000元/月")
        self.assertEqual((swapped["salary_min"], swapped["salary_max"]), (3000.0, 5000.0))
        self.assertEqual(swapped["parse_status"], "swapped")
        self.assertEqual(swapped["anomaly"], "salary_swapped")

        nonpositive = parse_salary("100-0/天")
        self.assertEqual(nonpositive["salary_type"], "unknown")
        self.assertIsNone(nonpositive["salary_mid"] if "salary_mid" in nonpositive else None)
        self.assertEqual(nonpositive["parse_status"], "invalid")
        self.assertEqual(nonpositive["anomaly"], "salary_nonpositive")

        low = parse_salary("5-10/天")
        self.assertEqual((low["salary_min"], low["salary_max"]), (5.0, 10.0))
        self.assertEqual(low["anomaly"], "salary_outlier_low")

        invalid = parse_salary("abc")
        self.assertEqual(invalid["salary_type"], "unknown")
        self.assertEqual(invalid["parse_status"], "invalid")
        self.assertEqual(invalid["anomaly"], "salary_unparseable")


class DimensionRuleTests(unittest.TestCase):
    def test_city_normalization(self):
        self.assertEqual(normalize_city("北京市-北京市"), ("北京", "北京", "一线", ""))
        self.assertEqual(normalize_city("上海市")[:3], ("上海", "上海", "一线"))
        self.assertEqual(normalize_city("杭州"), ("杭州", "浙江", "新一线", ""))
        self.assertEqual(normalize_city("省-北京市")[:2], ("北京", "北京"))
        self.assertEqual(normalize_city(""), ("", "未知", "未知", "missing"))
        self.assertEqual(normalize_city("全国"), ("", "全国", "未知", "national"))
        self.assertEqual(normalize_city("火星")[3], "unmapped")

    def test_education_and_experience_mapping(self):
        self.assertEqual(normalize_education("本科"), "本科")
        self.assertEqual(normalize_education("高中"), "大专以下")
        self.assertEqual(normalize_education(""), "未标注")
        self.assertEqual(normalize_experience("1-3年"), "1-3年")
        self.assertEqual(normalize_experience("3年以上"), "3-5年")
        self.assertEqual(normalize_experience("10年以上"), "10年以上")
        self.assertEqual(normalize_experience(""), "未标注")
        self.assertEqual(exp_years_of("3-5年"), 4.0)
        self.assertIsNone(exp_years_of("未知档位"))

    def test_skill_boundaries_and_labels(self):
        skills, desc, cats = extract_skills("Python|人工智能|PS|Excel", "熟悉Java和JavaScript，C++，Go，Python3")
        self.assertEqual(skills, ["C++", "Excel", "Go", "Java", "JavaScript", "PS", "Python", "人工智能"])
        self.assertEqual(desc, ["C++", "Go", "Java", "JavaScript"])
        self.assertIn("AI", cats)
        # ASCII alias boundary: Python3 must not be treated as Python; Java/JavaScript both hit.
        _, only_desc, _ = extract_skills("", "Java JavaScript Python3")
        self.assertEqual(only_desc, ["Java", "JavaScript"])
        # Chinese label only comes from the dictionary; HTML/CSS are not skill tags here.
        _, html_desc, _ = extract_skills("", "HTML/CSS")
        self.assertEqual(html_desc, [])
        self.assertTrue(is_ai_related("算法工程师", "负责大模型", []))
        self.assertTrue(is_ai_related("实习生", "无", ["人工智能"]))
        self.assertFalse(is_ai_related("行政助理", "负责日常事务", ["Excel"]))


class HygieneRuleTests(unittest.TestCase):
    def test_description_encoding_html_and_pii(self):
        raw = "&amp;gt; 联系 13812345678 / test@example.com &lt;b&gt;ok&lt;/b&gt;"
        cleaned = clean_description(raw)
        self.assertTrue(cleaned.startswith(">"))
        self.assertIn("[手机号已脱敏]", cleaned)
        self.assertIn("[邮箱已脱敏]", cleaned)
        self.assertIn("ok", cleaned)
        self.assertNotIn("13812345678", cleaned)
        self.assertNotIn("<b>", cleaned)
        self.assertEqual(decode_escapes("x5c;n and &amp;lt;tag&amp;gt;"), "\n and  ")
        self.assertIn("[手机号已脱敏]", mask_pii("电话 13812345678"))

    def test_missing_and_abnormal_values(self):
        self.assertEqual(compute_headcount("招5人"), 5)
        self.assertIsNone(compute_headcount("0"))
        self.assertIsNone(compute_headcount("abc"))
        self.assertIsNone(salary_mid_of({"salary_min": None, "salary_max": None}))
        self.assertEqual(salary_mid_of({"salary_min": 3000.0, "salary_max": None}), 3000.0)

    def test_time_format_unify_mixed_formats(self):
        out = _fmt_iso(pd.Series(["2026-12-04 19:13:28", "2026-12-04T19:13:28", "bad", ""])).tolist()
        self.assertEqual(out, ["2026-12-04T19:13:28", "2026-12-04T19:13:28", "", ""])


class CleanJobsIntegrationTests(unittest.TestCase):
    def _frame(self):
        rows = [
            dict(record_id="id1", job_title="Python 开发", company="ACME", city="北京市-北京市",
                 salary_raw="150-200/天", salary_unit="元/天", description="描述 x5c;n 内容",
                 skills="Python", industry="互联网", education="本科", experience="1-3年",
                 headcount="5", collected_at="2026-12-04T19:13:28", publish_date="2026-12-04"),
            dict(record_id="id2", job_title="Python-开发", company="ACME", city="北京",
                 salary_raw="150-200/天", salary_unit="元/天", description="重复",
                 skills="Python", industry="互联网", education="本科", experience="1-3年",
                 headcount="5", collected_at="2026-12-04T19:13:28", publish_date="2026-12-04"),
            dict(record_id="id3", job_title="", company="Missing", city="北京",
                 salary_raw="150-200/天", salary_unit="元/天", description="缺标题",
                 skills="", industry="", education="", experience="", headcount="",
                 collected_at="2026-12-04T19:13:28", publish_date="2026-12-04"),
            dict(record_id="id4", job_title="数据 分析", company="Beta", city="杭州",
                 salary_raw="5000元/月", salary_unit="元/月", description="正常描述",
                 skills="SQL", industry="互联网", education="本科", experience="1-3年",
                 headcount="2", collected_at="2026-12-04 19:13:28", publish_date=""),
            dict(record_id="id5", job_title="异常岗", company="Gamma", city="广州",
                 salary_raw="5-10/天", salary_unit="元/天", description="低薪",
                 skills="Python", industry="互联网", education="本科", experience="1-3年",
                 headcount="1", collected_at="2026-12-04T19:13:28", publish_date="2026-12-04"),
        ]
        df = pd.DataFrame(rows).astype(str)
        df.attrs["data_dir"] = str(Path(tempfile.gettempdir()) / "no_such_clean_test_dir")
        return df

    def test_job_category_passthrough(self):
        """RULE-R09：岗位类别沿用 B 的输入值，C 不重新派生或改写。"""
        df = self._frame()
        df["job_category"] = ["专业技术人员", "专业技术人员", "", "其他从业人员", "其他从业人员"]
        report: dict = {}
        cleaned, _ = clean_jobs(df, report)
        self.assertEqual(
            dict(zip(cleaned["record_id"], cleaned["job_category"])),
            {"id1": "专业技术人员", "id4": "其他从业人员", "id5": "其他从业人员"},
        )

    def test_dedup_missing_key_fallback_time_and_anomaly_retention(self):
        report: dict = {}
        cleaned, anomalies = clean_jobs(self._frame(), report)
        self.assertEqual(len(cleaned), 3)
        self.assertEqual(list(cleaned["record_id"]), ["id1", "id4", "id5"])
        self.assertEqual(cleaned.iloc[0]["city_std"], "北京")
        self.assertEqual(cleaned.iloc[0]["repost_count"], 2)
        self.assertEqual(cleaned.iloc[0]["salary_type"], "daily")
        self.assertEqual(cleaned.iloc[1]["salary_type"], "monthly")
        self.assertEqual(cleaned.iloc[1]["date_basis"], "collected_at")
        self.assertEqual(cleaned.iloc[1]["publish_dt"], "2026-12-04T19:13:28")
        self.assertEqual(cleaned.iloc[2]["salary_anomaly"], "salary_outlier_low")

        self.assertEqual(report["rows"]["total_in"], 5)
        self.assertEqual(report["rows"]["dropped_missing_key"], 1)
        self.assertEqual(report["rows"]["dropped_duplicate"], 1)
        self.assertEqual(report["rows"]["total_out"], 3)
        self.assertEqual(report["dedup"]["removed_rows"], 1)
        self.assertEqual(report["dedup"]["max_repost"], 2)
        self.assertEqual(report["time"]["publish_date_missing_in_raw"], 1)
        self.assertEqual(report["time"]["date_basis_counts"], {"publish_date": 2, "collected_at": 1})
        self.assertEqual(report["time"]["publish_dt_parse_fail"], 0)
        self.assertEqual(report["time"]["collected_at_parse_fail"], 0)
        self.assertEqual(report["rows"]["salary_anomaly_rows"], 1)
        types = [a["type"] for a in anomalies]
        self.assertIn("drop_missing_key_field", types)
        self.assertIn("drop_duplicate_job", types)
        self.assertIn("salary_anomaly_kept", types)


class CleanArtifactTests(unittest.TestCase):
    def test_history_dedupe_by_category_school_year(self):
        """RULE-R16：历史数据按 category+job_or_school+field+year 去重。"""
        path = Path(__file__).resolve().parents[1] / "tests" / "_tmp_history_dedupe.csv"
        try:
            pd.DataFrame([
                {"category": "考研", "job_or_school": "国家线", "field": "哲学", "year": "2025", "type_a": "321"},
                {"category": "考研", "job_or_school": "国家线", "field": "哲学", "year": "2025", "type_a": "321"},
                {"category": "考研", "job_or_school": "国家线", "field": "哲学", "year": "2026", "type_a": "326"},
            ]).to_csv(path, index=False)
            anomalies: list[dict] = []
            out, stats = clean_history(path, anomalies)
            self.assertEqual((stats["in"], stats["out"], stats["removed"]), (3, 2, 1))
            self.assertEqual(len(out), 2)
            self.assertEqual(len(anomalies), 1)
        finally:
            path.unlink(missing_ok=True)

    def test_output_artifact_contract(self):
        """RULE-R17：落盘 CSV 为 UTF-8 BOM、固定列数、无 NaN。"""
        root = Path(__file__).resolve().parents[1]
        data = root / "data" / "clean" / "clean_data.csv"
        if not data.exists():
            self.skipTest("clean_data.csv 尚未生成")
        self.assertTrue(data.read_bytes().startswith(b"\xef\xbb\xbf"))
        df = pd.read_csv(data, dtype=str, keep_default_na=False)
        self.assertEqual(len(df), 3803)
        self.assertEqual(len(df.columns), 59)
        self.assertFalse(df.isna().any().any())


if __name__ == "__main__":
    unittest.main()
