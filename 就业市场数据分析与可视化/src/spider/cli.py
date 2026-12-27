#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B-04｜采集 CLI：联网采集（委托既有 root spider.py）+ 离线 fixture 全链路解析。

离线 fixture 模式（本任务验收重点）：
  python -m src.spider --fixtures-dir tests/fixtures --source all
  python -m src.spider --fixtures-dir tests/fixtures --source kaoyan --limit 5 --out .tmp/demo
  python -m src.spider --fixtures-dir tests/fixtures --dry-run

输出（默认 report/offline_fixture_run/）：
  shixiseng_list.json / shixiseng_detail.json / mohrss.json / kaoyan.json
  run.log / parse_events.jsonl / MANIFEST.json / NOTICE.md

fixture 产物只用于证明解析器与离线链路可复现，provenance=fixture_only_not_production，
不得混入 data/raw 的真实采集资产。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from .parsers import (
    ParseError, extract_shixiseng_uuids, kaoyan_total_vector, parse_kaoyan_lines,
    parse_mohrss_page, parse_salary, parse_shixiseng_detail, parse_shixiseng_list,
)

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / "report" / "offline_fixture_run"
FILES = {
    "shixiseng_list": "shixiseng_list_nuxt.html",
    "shixiseng_detail": "shixiseng_detail_excerpt.html",
    "mohrss": "mohrss_page1_excerpt.html",
    "kaoyan": "kaoyan_lnfsx_excerpt.js",
}


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class FixtureRunError(RuntimeError):
    pass


def _run_fixtures(args: argparse.Namespace) -> dict[str, Any]:
    fdir = Path(args.fixtures_dir).resolve()
    if not fdir.is_dir():
        raise FixtureRunError(f"fixtures 目录不存在: {fdir}")
    sources = ["shixiseng", "mohrss", "kaoyan"] if args.source == "all" else [args.source]
    if "history" in sources:
        raise FixtureRunError("fixtures 中无 history 真实响应，history 请使用 root spider.py --source history 联网模式")
    limit = args.limit
    if limit is not None and limit < 0:
        raise FixtureRunError("--limit 必须 >= 0")
    data: dict[str, Any] = {}
    events: list[dict[str, Any]] = []
    expected_issues: list[str] = []
    expected = {}
    exp_path = fdir / "EXPECTED.json"
    if exp_path.exists():
        expected = json.loads(exp_path.read_text(encoding="utf-8"))

    def read_fixture(name: str) -> str:
        p = fdir / FILES[name]
        if not p.is_file():
            raise FixtureRunError(f"缺 fixture 文件: {p}")
        text = p.read_text(encoding="utf-8")
        if not text.strip():
            raise FixtureRunError(f"fixture 为空: {p}")
        return text

    def event(stage: str, count: int, t0: float, **extra: Any) -> None:
        events.append({"ts": _now(), "stage": stage, "records": count,
                       "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2), **extra})

    if "shixiseng" in sources:
        t0 = time.perf_counter()
        html = read_fixture("shixiseng_list")
        jobs = parse_shixiseng_list(html)
        uuids = extract_shixiseng_uuids(html)
        if not jobs:
            raise FixtureRunError("实习僧列表 fixture 未解析出岗位")
        if limit is not None:
            jobs = jobs[:limit]
        data["shixiseng_list"] = jobs
        event("shixiseng_list", len(jobs), t0, nuxt_uuids=len(uuids), regex_uuids=len(uuids))
        exp_n = expected.get("shixiseng_list")
        if exp_n is not None and limit is None and len(jobs) != exp_n:
            expected_issues.append(f"shixiseng_list expected {exp_n}, got {len(jobs)}")
        t0 = time.perf_counter()
        detail_html = read_fixture("shixiseng_detail")
        # fixture 的详情 URL 对应既有真实公开详情页；用稳定 base 只补 job_id/URL，其余取详情真实节点
        detail_base = {"job_id": "inn_kfieyyrrvtpd", "job_title_raw": "", "company": "", "city": "",
                       "education": "", "industry": "", "publish_date": "", "salary_raw": "",
                       "salary_min": None, "salary_max": None, "salary_unit": "", "skills": "",
                       "source_url": "https://www.shixiseng.com/intern/inn_kfieyyrrvtpd", "skills_base": ""}
        detail = parse_shixiseng_detail(detail_html, detail_base)
        if limit is not None and limit == 0:
            detail_rows: list[dict[str, Any]] = []
        else:
            detail_rows = [detail]
        data["shixiseng_detail"] = detail_rows
        event("shixiseng_detail", len(detail_rows), t0, title=detail.get("job_title", "")[:40])
        exp_n = expected.get("shixiseng_detail")
        if exp_n is not None and limit is None and len(detail_rows) != exp_n:
            expected_issues.append(f"shixiseng_detail expected {exp_n}, got {len(detail_rows)}")

    if "mohrss" in sources:
        t0 = time.perf_counter()
        page = parse_mohrss_page(read_fixture("mohrss"))
        recs = page["records"]
        if limit is not None:
            recs = recs[:limit]
        data["mohrss"] = {"records": recs, "totalcount": page["totalcount"],
                          "totalpages": page["totalpages"], "page_size": page["page_size"]}
        event("mohrss", len(recs), t0, totalcount=page["totalcount"], totalpages=page["totalpages"])
        exp_n = expected.get("mohrss")
        if exp_n is not None and limit is None and len(recs) != exp_n:
            expected_issues.append(f"mohrss expected {exp_n}, got {len(recs)}")

    if "kaoyan" in sources:
        t0 = time.perf_counter()
        rows = parse_kaoyan_lines(read_fixture("kaoyan"))
        if limit is not None:
            rows = rows[:limit]
        data["kaoyan"] = rows
        vec = kaoyan_total_vector(rows, "哲学", "total_a")
        event("kaoyan", len(rows), t0, philosophy_total_a=vec)
        exp_n = expected.get("kaoyan")
        if exp_n is not None and limit is None and len(rows) != exp_n:
            expected_issues.append(f"kaoyan expected {exp_n}, got {len(rows)}")
        if limit is None and vec != [314, 323, 333, 321, 326]:
            expected_issues.append(f"哲学 A 类向量错误: {vec}")

    # 薪资纯函数在离线链路也跑一轮（不依赖 fixture 文本）
    salary_cases = [parse_salary("150-200/天"), parse_salary("5-8K"), parse_salary("5000-8000元/月"),
                    parse_salary("薪资面议"), parse_salary("不是薪资")]
    counts = {
        "shixiseng_list": len(data.get("shixiseng_list", [])),
        "shixiseng_detail": len(data.get("shixiseng_detail", [])),
        "mohrss": len(data.get("mohrss", {}).get("records", [])),
        "kaoyan": len(data.get("kaoyan", [])),
    }
    return {"data": data, "events": events, "counts": counts, "expected": expected,
            "expected_issues": expected_issues, "salary_cases": salary_cases, "fdir": fdir}


def _write_fixture_output(args: argparse.Namespace, result: dict[str, Any]) -> Path:
    out = Path(args.out).resolve() if args.out else DEFAULT_OUT
    if out == ROOT / "data" / "raw" or ROOT / "data" / "raw" in out.parents:
        raise FixtureRunError("fixture 产物不得写入 data/raw（真实采集资产目录）")
    out.mkdir(parents=True, exist_ok=True)
    data = result["data"]
    files_meta: list[dict[str, Any]] = []
    names = {"shixiseng_list": "shixiseng_list.json", "shixiseng_detail": "shixiseng_detail.json",
             "mohrss": "mohrss.json", "kaoyan": "kaoyan.json"}
    for k, obj in data.items():
        p = out / names[k]
        p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if isinstance(obj, dict) and "records" in obj:
            n = len(obj["records"])
        else:
            n = len(obj)
        files_meta.append({"file": names[k], "bytes": p.stat().st_size, "sha256": _sha256(p), "records": n})
    (out / "parse_events.jsonl").write_text(
        "\n".join(json.dumps(e, ensure_ascii=False) for e in result["events"]) + "\n", encoding="utf-8")
    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    log_lines = [f"{_now()} INFO offline fixture run start fixtures={result['fdir']} config={cfg['config_version']}"]
    for e in result["events"]:
        log_lines.append(f"{e['ts']} INFO stage={e['stage']} records={e['records']} elapsed_ms={e['elapsed_ms']}")
    log_lines.append(f"{_now()} INFO offline fixture run done counts={result['counts']} expected_issues={result['expected_issues']}")
    (out / "run.log").write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    manifest = {
        "manifest_schema_version": "fixture_run_manifest_v1",
        "mode": "offline_fixture", "provenance": "fixture_only_not_production",
        "generated_at": _now(), "generated_by": "src/spider/cli.py",
        "config_version": cfg["config_version"], "config_sha256": _sha256(Path(args.config)),
        "fixtures_dir": str(result["fdir"].relative_to(ROOT)) if result["fdir"].is_relative_to(ROOT) else str(result["fdir"]),
        "limited": args.limit, "counts": result["counts"], "expected": result["expected"],
        "expected_issues": result["expected_issues"], "expected_match": not result["expected_issues"],
        "files": files_meta,
        "salary_cases": [list(x) for x in result["salary_cases"]],
        "notice": "离线 fixture 解析演示，不是真实采集交付；不得计入 raw 记录数/来源分布。",
    }
    (out / "MANIFEST.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "NOTICE.md").write_text(
        "# 离线 fixture 运行产物（非真实采集数据）\n\n"
        "本目录仅用于验证解析器与离线 CLI 可复现，provenance=fixture_only_not_production。\n"
        "其中的记录来自真实响应裁剪/脱敏片段，不代表完整采集批次，不进入 data/raw 或任何统计。\n",
        encoding="utf-8")
    return out


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m src.spider", description="B 角色统一采集入口（联网委托 root spider.py；离线走真实 fixture）")
    p.add_argument("--source", choices=["all", "shixiseng", "mohrss", "history", "kaoyan"], default="all")
    p.add_argument("--config", default=str(ROOT / "crawl_config.json"), help="crawl_config.json 路径")
    p.add_argument("--out", default="", help="离线输出目录（默认 report/offline_fixture_run）")
    p.add_argument("--limit", type=int, default=None, help="离线模式每个源最多输出条数")
    p.add_argument("--fixtures-dir", default="", help="本地真实响应 fixture 目录（离线模式）")
    p.add_argument("--dry-run", action="store_true", help="只解析/汇总，不写输出文件、不联网")
    # 联网模式透传给 root spider.py 的常用参数
    p.add_argument("--target", type=int, default=None)
    p.add_argument("--pages", type=int, default=None)
    p.add_argument("--resume", action="store_true")
    p.add_argument("--keep", action="store_true")
    p.add_argument("--delay-min", type=float, default=None)
    p.add_argument("--delay-max", type=float, default=None)
    p.add_argument("--timeout", type=int, default=None)
    p.add_argument("--retries", type=int, default=None)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    cfg_path = Path(args.config)
    if not cfg_path.exists():
        print(f"ERROR config not found: {cfg_path}", file=sys.stderr)
        return 2
    try:
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"ERROR config invalid JSON: {exc}", file=sys.stderr)
        return 2
    if args.fixtures_dir:
        try:
            result = _run_fixtures(args)
        except (FixtureRunError, ParseError, KeyError, TypeError, ValueError) as exc:
            print(f"ERROR 离线 fixture 解析失败: {type(exc).__name__}: {exc}", file=sys.stderr)
            return 2
        summary = {"mode": "offline_fixture", "counts": result["counts"], "expected": result["expected"],
                   "expected_issues": result["expected_issues"], "philosophy_total_a": kaoyan_total_vector(
                       result["data"].get("kaoyan", []), "哲学", "total_a") if result["data"].get("kaoyan") else None,
                   "dry_run": args.dry_run}
        if args.dry_run:
            print(json.dumps(summary, ensure_ascii=False))
            return 0 if not result["expected_issues"] else 3
        try:
            out = _write_fixture_output(args, result)
        except (FixtureRunError, OSError) as exc:
            print(f"ERROR 写离线输出失败: {exc}", file=sys.stderr)
            return 2
        summary["output"] = str(out)
        print(json.dumps(summary, ensure_ascii=False))
        return 0 if not result["expected_issues"] else 3

    # 联网模式：现网采集仍委托经过实测的 root spider.py（唯一联网实现）
    if args.source in ("mohrss", "kaoyan"):
        print(f"ERROR 联网模式暂未启用 source={args.source}；本次整改只交付其离线解析器/真实 fixture；"
              "W2 可复跑采集请用 --source shixiseng / history / all", file=sys.stderr)
        return 2
    if args.dry_run:
        print(json.dumps({"mode": "live_dry_run", "note": "不联网，仅打印生效参数",
                          "config_version": cfg["config_version"], "source": args.source,
                          "request": cfg["request"], "shixiseng": cfg["sources"]["shixiseng"]["batches"]}, ensure_ascii=False))
        return 0
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    import spider as legacy  # noqa: WPS433
    legacy_argv: list[str] = []
    if args.source == "all":
        legacy_argv += ["--source", "all"]
    elif args.source == "shixiseng":
        legacy_argv += ["--source", "shixiseng"]
    else:
        legacy_argv += ["--source", "history"]
    for flag, val in [("--target", args.target), ("--pages", args.pages), ("--delay-min", args.delay_min),
                      ("--delay-max", args.delay_max), ("--timeout", args.timeout), ("--retries", args.retries)]:
        if val is not None:
            legacy_argv += [flag, str(val)]
    if args.resume:
        legacy_argv.append("--resume")
    if args.keep:
        legacy_argv.append("--keep")
    legacy.main(legacy_argv)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
