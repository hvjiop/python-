# -*- coding: utf-8 -*-
"""A-02 / A-08 复现与一致性回归测试（unittest，离线可运行）。

运行：python -m unittest discover -s tests -v
"""
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402


class DataArtifactTests(unittest.TestCase):
    def test_clean_data_shape_and_uniqueness(self):
        c = pd.read_csv(ROOT / "data/clean/clean_data.csv", dtype=str, keep_default_na=False)
        self.assertEqual(len(c), 3803)
        self.assertEqual(len(c.columns), 59)
        self.assertEqual(c["record_id"].nunique(), 3803)

    def test_kpi_cards_consistent(self):
        kpi = pd.read_csv(ROOT / "data/clean/agg/kpi_cards.csv", dtype=str, keep_default_na=False)
        self.assertEqual(int(float(kpi.loc[kpi["metric_name"] == "岗位总数", "value"].iloc[0])), 3803)
        c = pd.read_csv(ROOT / "data/clean/clean_data.csv", dtype=str, keep_default_na=False)
        daily = int((c["salary_type"] == "daily").sum())
        monthly = int((c["salary_type"] == "monthly").sum())
        self.assertEqual(daily, 1768)
        self.assertEqual(monthly, 1843)

    def test_agg_files_complete(self):
        names = {
            "chart1_edu_salary.csv", "chart2_city_salary_box.csv", "chart3_exp_salary.csv",
            "chart4_city_industry_heat.csv", "chart5_province_map.csv", "chart6_skill_wordcloud.csv",
            "chart7_kaoyan_line.csv", "chart8_two_wave_compare.csv", "chart9_source_trend.csv",
            "kpi_cards.csv",
        }
        agg = ROOT / "data/clean/agg"
        for n in names:
            p = agg / n
            self.assertTrue(p.exists(), f"缺少聚合文件 {n}")
            self.assertGreater(len(pd.read_csv(p, dtype=str, keep_default_na=False)), 0, n)

    def test_chart8_units_do_not_mix(self):
        a8 = pd.read_csv(ROOT / "data/clean/agg/chart8_two_wave_compare.csv", dtype=str, keep_default_na=False)
        for col in ["metric", "wave1_value", "wave2_value", "change_abs", "change_rate", "change_unit"]:
            self.assertIn(col, a8.columns)
        self.assertTrue(set(a8["change_unit"]) <= {"relative_pct", "pp"})
        pp = a8[a8["change_unit"] == "pp"]
        self.assertGreater(len(pp), 0)
        for _, r in pp.iterrows():
            self.assertAlmostEqual(float(r["change_rate"]), float(r["change_abs"]), delta=0.011)

    def test_chart5_and_clean_reconcile(self):
        c = pd.read_csv(ROOT / "data/clean/clean_data.csv", dtype=str, keep_default_na=False)
        a5 = pd.read_csv(ROOT / "data/clean/agg/chart5_province_map.csv", dtype=str, keep_default_na=False)
        excluded = c.loc[c["province"].isin(["全国", "香港", "澳门", "台湾"]), "record_id"].nunique()
        self.assertEqual(int(a5["job_count"].astype(int).sum()) + int(excluded), len(c))
        self.assertEqual(int(a5["job_count"].astype(int).sum()), 3793)

    def test_verification_scripts_pass(self):
        import subprocess
        for script in ["src/analysis/verify_contract.py", "verify_data_integrity.py"]:
            r = subprocess.run([sys.executable, script], cwd=ROOT,
                               capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, f"{script} 失败:\n{r.stdout[-1500:]}\n{r.stderr[-500:]}")


class DashboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html_path = ROOT / "report/就业市场分析大屏.html"
        cls.html = cls.html_path.read_text(encoding="utf-8")

    def test_static_dashboard_structure(self):
        self.assertGreater(self.html_path.stat().st_size, 500_000)
        for cid in ["chart1_edu_salary", "chart2_city_salary_box", "chart3_exp_salary",
                    "chart4_city_industry_heat", "chart5_province_map", "chart6_skill_wordcloud",
                    "chart7_kaoyan_line", "chart8_two_wave"]:
            self.assertIn(cid, self.html)
        self.assertEqual(self.html.count('class="kpi-card"'), 4)
        self.assertNotIn("__TOTAL_JOBS__", self.html)
        self.assertIn("3,803", self.html)
        self.assertNotIn("3,981", self.html)

    def test_template_has_no_hardcoded_business_numbers(self):
        tpl = (ROOT / "src/dashboard/template.html").read_text(encoding="utf-8")
        self.assertNotIn("3,981", tpl)
        self.assertNotIn("105", tpl)

    @staticmethod
    def _make_client():
        try:
            from fastapi.testclient import TestClient
        except Exception as exc:  # httpx/httpx2 等测试客户端依赖未安装时跳过
            raise unittest.SkipTest(f"TestClient 不可用: {exc}")
        from src.dashboard.app import app
        return TestClient(app)

    def test_api_endpoints(self):
        client = self._make_client()
        for url in ["/", "/api/health", "/api/kpi", "/api/filters", "/api/filter"]:
            r = client.get(url)
            self.assertEqual(r.status_code, 200, url)
        r = client.get("/api/charts")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["count"], 9)
        r = client.get("/api/charts/chart8_two_wave")
        self.assertEqual(r.status_code, 200)
        fj = client.get("/api/filter").json()
        full = [x for x in fj["salary_trend"]["rows"] if x["label"] == "全职"][0]
        self.assertEqual(full["n"], 1843)

    def test_websocket_first_frame(self):
        client = self._make_client()
        with client.websocket_connect("/ws/realtime") as ws:
            msg = ws.receive_json()
        for key in ["ts", "total_jobs", "ai_share", "avg_skills", "city_top"]:
            self.assertIn(key, msg)


if __name__ == "__main__":
    unittest.main(verbosity=2)
