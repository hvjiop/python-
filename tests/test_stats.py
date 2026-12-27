"""C-07 statistics tests: aggregate values, chart8 units, reconciliation."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.analysis import stats  # noqa: E402

CLEAN_PATH = ROOT / "data" / "clean" / "clean_data.csv"
AGG_DIR = ROOT / "data" / "clean" / "agg"


class StatsUnitTests(unittest.TestCase):
    def test_chart1_uses_daily_only_and_drops_small_cells(self):
        rows = []
        for i in range(12):
            rows.append({"education_std": "本科", "salary_type": "daily", "salary_mid": str(100 + i)})
        for i in range(5):
            rows.append({"education_std": "大专", "salary_type": "daily", "salary_mid": "100"})
        for i in range(5):
            rows.append({"education_std": "本科", "salary_type": "monthly", "salary_mid": "50000"})
        out = stats.chart1_edu_salary(pd.DataFrame(rows))
        self.assertEqual(len(out), 1)
        self.assertEqual(out.iloc[0]["education"], "本科")
        self.assertEqual(out.iloc[0]["sample_count"], 12)
        self.assertEqual(out.iloc[0]["salary_avg"], 105.5)
        self.assertEqual(out.iloc[0]["salary_median"], 105.5)
        self.assertEqual(out.iloc[0]["salary_avg"], 105.5)  # monthly rows must not leak in

    def test_chart8_units_and_arithmetic(self):
        rows = [
            dict(source="shixiseng_2026W1", salary_type="daily", salary_mid="100",
                 is_ai_related="1", skills_desc="人工智能|Python", city_tier="一线", skill_count_desc="2"),
            dict(source="shixiseng_2026W1", salary_type="monthly", salary_mid="5000",
                 is_ai_related="0", skills_desc="Excel", city_tier="二线", skill_count_desc="0"),
            dict(source="shixiseng_2026-12", salary_type="daily", salary_mid="200",
                 is_ai_related="0", skills_desc="Excel", city_tier="二线", skill_count_desc="1"),
            dict(source="shixiseng_2026-12", salary_type="monthly", salary_mid="6000",
                 is_ai_related="1", skills_desc="人工智能", city_tier="一线", skill_count_desc="0"),
        ]
        out = stats.chart8_two_wave(pd.DataFrame(rows))
        self.assertEqual(len(out), 8)
        self.assertEqual(list(out.columns), [
            "metric", "wave1_value", "wave2_value", "change_abs", "change_rate",
            "change_unit", "unit", "n1", "n2", "note",
        ])
        share_metrics = {"AI 相关岗位占比", "人工智能技能占比", "Python 技能占比", "一线城市岗位占比"}
        by_metric = {row["metric"]: row for _, row in out.iterrows()}
        for metric in share_metrics:
            row = by_metric[metric]
            self.assertEqual(row["change_unit"], "pp", metric)
            self.assertEqual(row["change_abs"], row["change_rate"], metric)
            self.assertIn("相对变化", row["note"], metric)
        for metric in ("岗位数", "日薪均值", "日薪中位数", "平均技能数"):
            row = by_metric[metric]
            self.assertEqual(row["change_unit"], "relative_pct", metric)
        self.assertEqual(by_metric["日薪均值"]["wave1_value"], 100.0)
        self.assertEqual(by_metric["日薪均值"]["wave2_value"], 200.0)
        self.assertEqual(by_metric["日薪均值"]["change_abs"], 100.0)
        self.assertEqual(by_metric["日薪均值"]["change_rate"], 100.0)
        self.assertEqual(by_metric["日薪均值"]["n1"], 1)
        self.assertEqual(by_metric["Python 技能占比"]["change_abs"], -50.0)
        self.assertEqual(by_metric["AI 相关岗位占比"]["change_abs"], 0.0)
        for _, row in out.iterrows():
            self.assertAlmostEqual(row["change_abs"], round(float(row["wave2_value"]) - float(row["wave1_value"]), 2))

    def test_chart5_fill_all_31_provinces_and_headcount_default(self):
        df = pd.DataFrame([
            {"province": "北京", "city": "北京", "record_id": "a", "headcount_num": 5},
            {"province": "北京", "city": "北京", "record_id": "b", "headcount_num": None},
            {"province": "全国", "city": "", "record_id": "c", "headcount_num": 2},
        ])
        out = stats.chart5_province_map(df)
        self.assertEqual(len(out), 31)
        beijing = out[out["province"] == "北京"].iloc[0]
        self.assertEqual(beijing["job_count"], 2)
        self.assertEqual(beijing["headcount_sum"], 6)  # missing headcount counts as 1
        self.assertEqual(out[out["province"] == "上海"].iloc[0]["job_count"], 0)
        self.assertEqual(len(stats.chart5_excluded(df)), 1)


class StatsArtifactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.df = pd.read_csv(CLEAN_PATH, dtype=str, keep_default_na=False)
        cls.hist = pd.read_csv(ROOT / "data" / "clean" / "history_clean.csv", dtype=str, keep_default_na=False)

    def test_saved_chart1_and_chart5_match_recomputed(self):
        for name, func in (("chart1_edu_salary.csv", stats.chart1_edu_salary),
                           ("chart5_province_map.csv", stats.chart5_province_map)):
            saved = pd.read_csv(AGG_DIR / name)
            recomputed = func(self.df)
            self.assertEqual(list(saved.columns), list(recomputed.columns), name)
            pd.testing.assert_frame_equal(saved.reset_index(drop=True), recomputed.reset_index(drop=True),
                                          check_dtype=False, rtol=1e-6, atol=1e-9, obj=name)

    def test_saved_chart8_matches_recomputed_and_units(self):
        saved = pd.read_csv(AGG_DIR / "chart8_two_wave_compare.csv")
        recomputed = stats.chart8_two_wave(self.df)
        self.assertEqual(list(saved.columns), list(recomputed.columns))
        self.assertEqual(len(saved), 8)
        pd.testing.assert_frame_equal(saved.reset_index(drop=True), recomputed.reset_index(drop=True),
                                      check_dtype=False, rtol=1e-6, atol=1e-9)
        share_metrics = {"AI 相关岗位占比", "人工智能技能占比", "Python 技能占比", "一线城市岗位占比"}
        for _, row in saved.iterrows():
            expected = "pp" if row["metric"] in share_metrics else "relative_pct"
            self.assertEqual(row["change_unit"], expected, row["metric"])
            if row["metric"] in share_metrics:
                self.assertEqual(round(float(row["change_abs"]), 4), round(float(row["change_rate"]), 4))
            self.assertAlmostEqual(
                float(row["change_abs"]),
                round(float(row["wave2_value"]) - float(row["wave1_value"]), 2),
                places=2,
            )

    def test_kpi_cards_match_saved_and_clean_data(self):
        saved = pd.read_csv(AGG_DIR / "kpi_cards.csv")
        recomputed = stats.kpi_cards(self.df)
        self.assertEqual(list(saved["metric_name"]), list(recomputed["metric_name"]))
        for (_, got), (_, want) in zip(saved.iterrows(), recomputed.iterrows()):
            self.assertEqual(got["metric_name"], want["metric_name"])
            self.assertEqual(str(got["unit"]), str(want["unit"]))
            self.assertAlmostEqual(float(got["value"]), float(want["value"]), places=2)
        values = dict(zip(recomputed["metric_name"], recomputed["value"]))
        self.assertEqual(int(values["岗位总数"]), 3803)
        self.assertAlmostEqual(float(values["全职平均月薪"]), 5807.23, places=2)
        self.assertAlmostEqual(float(values["实习日薪中位数"]), 175.0, places=2)
        self.assertAlmostEqual(float(values["AI 相关岗位占比"]), 22.43, places=2)

    def test_report_reconciliation_and_storage_checks_pass(self):
        reconcile = json.loads((AGG_DIR / "reconcile_report.json").read_text(encoding="utf-8"))
        self.assertTrue(reconcile["passed"])
        self.assertEqual(reconcile["summary"]["failed"], 0)
        self.assertGreaterEqual(reconcile["summary"]["total"], 50)
        self.assertEqual(reconcile["summary"]["passed"], reconcile["summary"]["total"])
        self.assertEqual(len(reconcile["checks"]), reconcile["summary"]["total"])
        self.assertTrue(all(check["passed"] for check in reconcile["checks"]))

        storage = json.loads((AGG_DIR / "storage_report.json").read_text(encoding="utf-8"))
        self.assertEqual(storage["integrity_check"], "ok")
        self.assertEqual(len(storage["checks_failed"]), 0)
        self.assertGreaterEqual(storage["checks_passed"], 10)
        self.assertTrue(storage["idempotence"]["pass"])
        self.assertEqual(storage["tables"]["clean_jobs"]["rows"], 3803)
        self.assertEqual(storage["tables"]["raw_jobs"]["rows"], 3981)
        self.assertEqual(storage["tables"]["raw_history"]["rows"], 54)


if __name__ == "__main__":
    unittest.main()
