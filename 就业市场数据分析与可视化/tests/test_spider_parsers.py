"""B-04 离线 parser 回归测试：只读 tests/fixtures，不联网。"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from src.spider.parsers import (
    ParseError, extract_shixiseng_uuids, kaoyan_total_vector, parse_kaoyan_lines,
    parse_mohrss_page, parse_mohrss_pages, parse_salary, parse_shixiseng_detail,
    parse_shixiseng_list, parse_shixiseng_list_and_uuids,
)

FIX = Path(__file__).resolve().parent / "fixtures"
ROOT = FIX.parents[1]


def _read(name: str) -> str:
    return (FIX / name).read_text(encoding="utf-8")


# ---------------- 实习僧列表 ----------------
def test_shixiseng_list_nuxt_parses_20_jobs():
    html = _read("shixiseng_list_nuxt.html")
    jobs = parse_shixiseng_list(html)
    assert len(jobs) == 20
    first = jobs[0]
    assert first["job_id"].startswith("inn_")
    assert first["job_title_raw"] and first["company"] and first["city"]
    assert first["source_url"].endswith(first["job_id"])
    assert set(first) >= {"job_id", "job_title_raw", "company", "city", "education", "industry", "salary_raw", "source_url"}


def test_shixiseng_uuid_regex_matches_nuxt_result():
    html = _read("shixiseng_list_nuxt.html")
    parsed = parse_shixiseng_list_and_uuids(html)
    jobs, uuids = parsed["jobs"], parsed["uuids"]
    assert len(uuids) == 20 == len(set(uuids))
    assert uuids == [j["job_id"] for j in jobs]
    assert all(u.startswith("inn_") for u in uuids)


def test_shixiseng_bad_page_returns_empty_not_crash():
    assert parse_shixiseng_list("<html>no payload</html>") == []
    assert extract_shixiseng_uuids("") == []


# ---------------- 实习僧详情 ----------------
def test_shixiseng_detail_selectors():
    html = _read("shixiseng_detail_excerpt.html")
    base = {"job_id": "inn_kfieyyrrvtpd", "source_url": "https://www.shixiseng.com/intern/inn_kfieyyrrvtpd"}
    row = parse_shixiseng_detail(html, base)
    assert row["job_title"] == "全球优才寒假实践生—人工智能组"
    assert row["company"] == "珠海·横琴2027年全球知名高校优秀青年"
    assert row["salary_raw"] == "薪资面议"
    assert row["city"] == "珠海"
    assert row["education"] == "硕士"
    assert row["days_per_week"] == "5天／周"
    assert row["duration"] == "实习1个月"
    assert row["publish_date"].startswith("2026-12-")
    assert len(row["description"]) > 100
    assert row["salary_min"] is None and row["salary_max"] is None
    assert row["job_id"] == "inn_kfieyyrrvtpd"


def test_shixiseng_detail_missing_fields_fallback_to_base():
    base = {"job_id": "inn_test", "job_title_raw": "列表标题", "company": "列表公司", "city": "北京",
            "education": "本科", "industry": "互联网", "publish_date": "", "salary_raw": "100-200/天",
            "salary_min": 100, "salary_max": 200, "salary_unit": "元/天", "skills": "",
            "source_url": "https://www.shixiseng.com/intern/inn_test"}
    row = parse_shixiseng_detail("<html><body>坏详情页</body></html>", base)
    assert row["job_title"] == "列表标题"
    assert row["company"] == "列表公司"
    assert row["salary_min"] == 100 and row["salary_max"] == 200
    assert row["description"] == ""


def test_shixiseng_detail_requires_job_id():
    with pytest.raises(ParseError):
        parse_shixiseng_detail("<html></html>", {})


# ---------------- 公共招聘网 ----------------
def test_mohrss_extracts_json_and_pagination():
    page = parse_mohrss_page(_read("mohrss_page1_excerpt.html"))
    assert page["page_size"] == len(page["records"]) == 2
    assert page["totalcount"] == 122172
    assert page["totalpages"] == 6109
    first = page["records"][0]
    for key in ["acb200", "aab004", "aca112", "aca111_", "acb241", "acb242", "aab301", "aac011", "acb222", "acb22a"]:
        assert key in first
    assert str(first["acb200"]) == "79742941"
    assert first["aab004"] and first["aca112"]


def test_mohrss_bad_page_raises_clear_error():
    with pytest.raises(ParseError, match="findjoblist"):
        parse_mohrss_page("<html><body>no holder</body></html>")
    with pytest.raises(ParseError, match="JSON"):
        parse_mohrss_page('<input id="findjoblist" value="[not-json">')


def test_mohrss_batch_parse_and_bad_page_index():
    html = _read("mohrss_page1_excerpt.html")
    assert len(parse_mohrss_pages([html, html])) == 4
    with pytest.raises(ParseError, match="第 2 页"):
        parse_mohrss_pages([html, "<html>bad</html>"])


# ---------------- 考学年份对齐 ----------------
def test_kaoyan_philosophy_vector_2022_to_2026():
    rows = parse_kaoyan_lines(_read("kaoyan_lnfsx_excerpt.js"))
    assert len({r["subject"] for r in rows}) == 14
    philosophy = sorted([r for r in rows if r["subject"] == "哲学"], key=lambda r: r["year"])
    assert [r["year"] for r in philosophy] == [2022, 2023, 2024, 2025, 2026]
    assert kaoyan_total_vector(rows) == [314, 323, 333, 321, 326]
    assert [r["total_b"] for r in philosophy] == [304, 313, 323, 311, 316]


def test_kaoyan_dkx_aligned_by_year_not_index():
    rows = parse_kaoyan_lines(_read("kaoyan_lnfsx_excerpt.js"))
    philosophy = sorted([r for r in rows if r["subject"] == "哲学"], key=lambda r: r["year"])
    by_year = {r["year"]: r for r in philosophy}
    # dkx 在源数据中是 2026 降序；按 year 映射后 2022 的单科线必须是 45/68/42/63
    assert by_year[2022]["typeaone"] == "45"
    assert by_year[2022]["typeatwo"] == "68"
    assert by_year[2026]["typeaone"] == "41"
    assert by_year[2026]["typeatwo"] == "62"
    assert by_year[2026]["typebone"] == "38"
    assert by_year[2026]["typebtwo"] == "57"
    assert by_year[2022]["typebone"] == "42" and by_year[2022]["typebtwo"] == "63"
    # 索引错配时容易把 2026 的 41/62 配到 2022，或用 2025 的 36/54；这里明确 2025 才是 36/54
    assert by_year[2025]["typeaone"] == "39" and by_year[2025]["typebone"] == "36" and by_year[2025]["typebtwo"] == "54"


def test_kaoyan_variable_year_subject_cross_discipline():
    rows = parse_kaoyan_lines(_read("kaoyan_lnfsx_excerpt.js"))
    cross = sorted([r for r in rows if r["subject"] == "交叉学科"], key=lambda r: r["year"])
    assert [r["year"] for r in cross] == [2023, 2024, 2025, 2026]
    assert len(cross) == 4


def test_kaoyan_bad_page_raises():
    with pytest.raises(ParseError, match="yearList"):
        parse_kaoyan_lines("<html>nothing</html>")
    with pytest.raises(ParseError, match="tyhxList"):
        parse_kaoyan_lines("var yearList = [{year: '2026'}]; var tyhxList = [broken;")


# ---------------- 薪资解析 ----------------
@pytest.mark.parametrize("text,expected", [
    ("150-200/天", (150, 200, "元/天")),
    ("200/天", (200, 200, "元/天")),
    ("5-8K", (5, 8, "K/月")),
    ("5000-8000元/月", (5000, 8000, "元/月")),
])
def test_salary_three_units(text, expected):
    assert parse_salary(text) == expected


@pytest.mark.parametrize("text", ["薪资面议", "", "不是薪资", "***"])
def test_salary_invalid_or_negotiable(text):
    lo, hi, unit = parse_salary(text)
    assert lo is None and hi is None


def test_salary_numeric_anomaly_can_be_seen_by_parser():
    # 解析器只解析原文，不擅自修正异常；异常由 qc.py 保留标记
    assert parse_salary("100-0/天") == (100, 0, "元/天")
    assert parse_salary("5-10/天") == (5, 10, "元/天")


# ---------------- 离线 CLI ----------------
def test_offline_cli_fixture_run_writes_manifest_and_logs(tmp_path):
    out = tmp_path / "offline"
    proc = subprocess.run([sys.executable, "-m", "src.spider", "--fixtures-dir", str(FIX),
                           "--source", "all", "--out", str(out)],
                          cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert proc.returncode == 0, proc.stderr
    summary = json.loads(proc.stdout.strip().splitlines()[-1])
    assert summary["counts"] == {"shixiseng_list": 20, "shixiseng_detail": 1, "mohrss": 2, "kaoyan": 69}
    assert summary["expected_issues"] == []
    manifest = json.loads((out / "MANIFEST.json").read_text(encoding="utf-8"))
    assert manifest["provenance"] == "fixture_only_not_production"
    assert manifest["expected_match"] is True
    assert manifest["counts"]["kaoyan"] == 69
    assert manifest["config_version"] == "b-opt-2026-12-27-v1.0"
    assert (out / "run.log").stat().st_size > 0
    assert len((out / "parse_events.jsonl").read_text(encoding="utf-8").splitlines()) == 4
    assert json.loads((out / "kaoyan.json").read_text(encoding="utf-8"))[0]["subject"] == "哲学"
    for f in manifest["files"]:
        assert (out / f["file"]).stat().st_size == f["bytes"]


def test_offline_cli_limit_and_dry_run_no_write(tmp_path):
    out = tmp_path / "limited"
    proc = subprocess.run([sys.executable, "-m", "src.spider", "--fixtures-dir", str(FIX),
                           "--source", "mohrss", "--limit", "1", "--out", str(out)],
                          cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert proc.returncode == 0, proc.stderr
    summary = json.loads(proc.stdout.strip().splitlines()[-1])
    assert summary["counts"]["mohrss"] == 1
    assert len(json.loads((out / "mohrss.json").read_text(encoding="utf-8"))["records"]) == 1
    dry_out = tmp_path / "should_not_exist"
    proc = subprocess.run([sys.executable, "-m", "src.spider", "--fixtures-dir", str(FIX),
                           "--dry-run", "--out", str(dry_out)],
                          cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert proc.returncode == 0, proc.stderr
    assert not dry_out.exists()


def test_offline_cli_corrupted_input_returns_nonzero(tmp_path):
    bad = tmp_path / "fixtures_bad"
    bad.mkdir()
    (bad / "mohrss_page1_excerpt.html").write_text("<html><body>broken</body></html>", encoding="utf-8")
    out = tmp_path / "out"
    proc = subprocess.run([sys.executable, "-m", "src.spider", "--fixtures-dir", str(bad),
                           "--source", "mohrss", "--out", str(out)],
                          cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert proc.returncode != 0
    assert "ERROR" in proc.stderr and "findjoblist" in proc.stderr
    assert not (out / "MANIFEST.json").exists()
