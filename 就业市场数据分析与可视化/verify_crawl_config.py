#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B-01/B-04｜crawl_config.json 与运行时代码读取值逐项对照（不联网）。"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from src.pipeline.common import DT_FORMAT, RAW, REPORTS, ROOT, load_config, sha256_file


def main() -> None:
    cfg = load_config()
    checks = []

    def ck(name: str, ok: bool, expected, actual) -> None:
        checks.append({"name": name, "ok": bool(ok), "expected": expected, "actual": actual})

    import spider
    from src.spider import cli as cli_mod
    ck("spider.RUNTIME_CONFIG == crawl_config.json", spider.RUNTIME_CONFIG == cfg, "loaded", "loaded")
    req = cfg["request"]
    ck("spider.UA == request.user_agent", spider.UA == req["user_agent"], req["user_agent"][:60], spider.UA[:60])
    client = spider.HttpClient()
    ck("HttpClient.delay_min == request.interval_sec.min", client.delay_min == req["interval_sec"]["min"], req["interval_sec"]["min"], client.delay_min)
    ck("HttpClient.delay_max == request.interval_sec.max", client.delay_max == req["interval_sec"]["max"], req["interval_sec"]["max"], client.delay_max)
    ck("HttpClient.timeout == request.timeout_sec", client.timeout == req["timeout_sec"], req["timeout_sec"], client.timeout)
    ck("HttpClient.retries == request.retries", client.retries == req["retries"], req["retries"], client.retries)
    ck("HttpClient session UA uses config", client.session.headers.get("User-Agent") == req["user_agent"], "config UA", "session UA")
    ck("concurrency=1 / single_threaded", req["concurrency"] == 1 and req["single_threaded"] is True, "1/true", f"{req['concurrency']}/{req['single_threaded']}")
    ck("proxy disabled", req["proxy_enabled"] is False, "false", str(req["proxy_enabled"]).lower())
    # root argparse 默认值：只 build/parse，不调用 main（不会触发真实联网）
    defaults = {x.dest: x.default for x in spider.build_arg_parser()._actions}
    ck("cli --target default == sources.shixiseng.target_records", defaults.get("target") == cfg["sources"]["shixiseng"]["target_records"], cfg["sources"]["shixiseng"]["target_records"], defaults.get("target"))
    ck("cli --pages default == sources.shixiseng.max_pages", defaults.get("pages") == cfg["sources"]["shixiseng"]["max_pages"], cfg["sources"]["shixiseng"]["max_pages"], defaults.get("pages"))
    ck("cli --delay-min default == interval.min", defaults.get("delay_min") == req["interval_sec"]["min"], req["interval_sec"]["min"], defaults.get("delay_min"))
    ck("cli --delay-max default == interval.max", defaults.get("delay_max") == req["interval_sec"]["max"], req["interval_sec"]["max"], defaults.get("delay_max"))
    ck("cli --timeout default == timeout_sec", defaults.get("timeout") == req["timeout_sec"], req["timeout_sec"], defaults.get("timeout"))
    ck("cli --retries default == retries", defaults.get("retries") == req["retries"], req["retries"], defaults.get("retries"))
    ck("config_version present", bool(cfg.get("config_version")), "nonempty", cfg.get("config_version"))
    master = json.loads((RAW / "MANIFEST.json").read_text(encoding="utf-8"))
    actual_sha = sha256_file(ROOT / "crawl_config.json")
    ck("master manifest config_sha256 == actual crawl_config.json", master.get("config_sha256") == actual_sha, actual_sha[:16], master.get("config_sha256", "")[:16])
    bad_manifest = []
    for entry in master["raw_files"]:
        m = json.loads((ROOT / entry["manifest"]).read_text(encoding="utf-8"))
        if m.get("config_sha256") != actual_sha:
            bad_manifest.append(entry["file"])
    ck("all raw file manifests config_sha256 == actual", not bad_manifest, "all equal", bad_manifest or "all equal")
    ck("config version consistent across manifests", all(json.loads((ROOT / e["manifest"]).read_text(encoding="utf-8")).get("config_version") == cfg["config_version"] for e in master["raw_files"]), cfg["config_version"], "same")
    parser = cli_mod.build_parser()
    args = parser.parse_args(["--fixtures-dir", "tests/fixtures", "--source", "all"])
    ck("src.spider.cli --config default exists", Path(args.config).exists(), str(ROOT / "crawl_config.json"), args.config)

    fatal = [c for c in checks if not c["ok"]]
    out = {
        "generated_at": datetime.now().strftime(DT_FORMAT), "script": "verify_crawl_config.py",
        "config_version": cfg["config_version"], "config_sha256": actual_sha,
        "status": "PASS" if not fatal else "FAIL", "config_consistent": not fatal,
        "checks_total": len(checks), "failed": len(fatal), "checks": checks,
    }
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "config_consistency.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"status={out['status']} checks={len(checks)} failed={len(fatal)} config_version={cfg['config_version']}")
    for c in checks:
        print(("PASS " if c["ok"] else "FAIL ") + c["name"] + f" :: {c['actual']}")
    if fatal:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
