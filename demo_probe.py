#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""最小可抓取性 Demo（任务 1）：抓 1 页列表 + 2 条详情，打印字段并落盘样例。"""
from __future__ import annotations

import csv
from pathlib import Path

import spider

ROOT = Path(__file__).resolve().parent
H = {"User-Agent": spider.UA, "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"}


def main() -> None:
    client = spider.HttpClient(delay_min=1.2, delay_max=1.6, retries=2)
    print("[1/3] 抓取列表页 https://www.shixiseng.com/interns?page=1&type=intern")
    resp = client.get("https://www.shixiseng.com/interns?page=1&type=intern",
                      referer="https://www.shixiseng.com/", purpose="demo_list")
    if resp is None:
        raise SystemExit("列表页抓取失败")
    jobs = spider.parse_list_page(resp.content.decode("utf-8", "replace"))
    print(f"    SSR 解析到 {len(jobs)} 条岗位；首条 uuid={jobs[0]['job_id']}")

    rows = []
    for base in jobs[:10]:
        print(f"[2/3] 抓取详情 {base['source_url']}")
        detail = client.get(base["source_url"], referer="https://www.shixiseng.com/interns", purpose="demo_detail")
        if detail is None:
            continue
        row = spider.parse_detail_page(detail.content.decode("utf-8", "replace"), base)
        rows.append(row)
        print(f"    {row.get('job_title')} | {row.get('company')} | {row.get('salary_raw')} | "
              f"{row.get('education')} | {row.get('city')} | {row.get('publish_date')}")

    out = ROOT / "data" / "demo_sample.csv"
    with out.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=spider.JOB_FIELDS, extrasaction="ignore")
        w.writeheader()
        for row in rows:
            w.writerow(row)
    print(f"[3/3] 样例写入 {out}（{len(rows)} 条）")


if __name__ == "__main__":
    main()
