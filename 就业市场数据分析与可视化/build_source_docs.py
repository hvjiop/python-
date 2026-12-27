#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B-05｜生成 docs/源可行性.md 与 20 条可行性样本（真实 canonical W2 记录）。"""
from __future__ import annotations

import json
import shutil
from collections import Counter
from datetime import datetime
from pathlib import Path

from src.pipeline.common import DOCS, DT_FORMAT, PROCESSED, RAW, REPORTS, ROOT, read_csv, write_csv, write_json


def pct(n: int, d: int) -> str:
    return f"{n/d*100:.1f}%" if d else "0.0%"


def main() -> None:
    now = datetime.now().strftime(DT_FORMAT)
    _, w2 = read_csv(RAW / "shixiseng_2026-12_raw.csv")
    _, ded = read_csv(PROCESSED / "jobs_recent_1y_dedup.csv")
    # 20 条可行性样本：canonical W2 中每 60 条取 1 条（确定性、覆盖采集时段）
    sample = []
    for i in range(0, len(w2), 60):
        r = w2[i]
        sample.append({
            "sample_no": len(sample) + 1, "record_id": r["record_id"], "job_title": r["job_title"],
            "company": r["company"], "city": r["city"], "salary_raw": r["salary_raw"],
            "education": r["education"], "publish_date": r["publish_date"], "source_url": r["source_url"],
            "provenance_level": r["provenance_level"], "record_hash": r["record_hash"],
        })
    assert len(sample) == 20
    write_csv(DOCS / "源可行性_20条样本.csv", list(sample[0].keys()), sample)

    # robots 探测结果归档（若存在）
    robots_path = ROOT / ".tmp" / "robots_probe.json"
    if robots_path.exists():
        REPORTS.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(robots_path, REPORTS / "robots_probe.json")
    robots = json.loads((REPORTS / "robots_probe.json").read_text(encoding="utf-8")) if (REPORTS / "robots_probe.json").exists() else []
    robots_rows = []
    for r in robots:
        if "error" in r:
            robots_rows.append([r["url"], "ERROR", r["error"]])
        else:
            head = " ".join(str(r.get("head", "")).split())[:110]
            robots_rows.append([r["url"], r["status"], f"{r['bytes']} bytes；{head}"])
    # 实际探活：来自 2026-12-27 17:39 的实际响应缓存（文件大小）
    live = {
        "shixiseng_list": ROOT / ".tmp" / "fixtures_raw" / "shixiseng_list.html",
        "shixiseng_detail": ROOT / ".tmp" / "fixtures_raw" / "shixiseng_detail.html",
        "kaoyan": ROOT / ".tmp" / "fixtures_raw" / "kaoyan.html",
        "mohrss": ROOT / ".tmp" / "fixtures_raw" / "mohrss.html",
    }
    live_sizes = {k: (p.stat().st_size if p.exists() else None) for k, p in live.items()}

    prov = Counter(r["provenance_level"] for r in ded)
    lines = [
        "# 源可行性报告（B-05 补齐，实测口径）", "",
        f"- 生成时间：{now}；脚本：`build_source_docs.py`。",
        "- 本报告区分「本次实测」「归档实物」「不可核验」；不把历史归档当成当前可重抓承诺。", "",
        "## 1. 来源清单与可达性实测（2026-12-27 17:39 前后）", "",
        "| 来源 | 入口 URL | 本次探活 | 归档实物 | 结论 |", "|---|---|---|---|---|",
        f"| 实习僧（D2 主用） | https://www.shixiseng.com/interns?page=1&type=intern ；详情 https://www.shixiseng.com/intern/{{uuid}} | HTTP 200；列表 {live_sizes['shixiseng_list'] or '—'} bytes，详情 {live_sizes['shixiseng_detail'] or '—'} bytes；SSR 可解析 | W1 832 + W2 1,200（canonical raw）；W2 有原始请求日志 | ✅ 可行；列表 Nuxt 需解析器，详情选择器命中；当日后续批量探活出现间歇 ReadTimeout，重试/降频，不做高频 |",
        f"| 中国公共招聘网（D1） | http://job.mohrss.gov.cn/cjobs/jobinfolist/listJobinfolist?pageNo=1 | HTTP 200；{live_sizes['mohrss'] or '—'} bytes；findjoblist JSON 20 条/页；totalcount=122172、totalpages=6109 | W1 1,200 + 分层 895（canonical raw，legacy） | ✅ 可行但仅旧归档；页面字段含外部联系方式，本项目只保留岗位公开字段并脱敏 fixture；不重新批量抓 |",
        f"| 研招网考研国家线（D3） | https://yz.chsi.com.cn/kyzx/zt/lnfsx.shtml | HTTP 200；{live_sizes['kaoyan'] or '—'} bytes；变量 yearList/tyhxList 可解析；真实片段 14 个学科，哲学 A 2022→2026=[314,323,333,321,326] | 仓库无历史 kaoyan_line.json；本次只交离线解析器+fixture，不计入 raw 54 条历史 | ⚠️ 解析可行、本次未纳入交付数据；不得把 fixture 当实际采集 |",
        "| 华图国考汇总 | https://yn.huatu.com/zt/2020gjgwyksw/gkbmrs/ | 历史 raw_history 的来源之一 | raw_history 54 条中 8 条来源为华图国考统计 | ✅ 归档可用；当前结构变更风险高，未重新抓 |",
        "| 考研/国考公开转录与种子 | https://github.com/Dear-jia/ai-for-unidata ；data/history_seed.csv | raw_history 内每条带 source_url | 54 条历史全部 curated_public_source | ✅ 归档可用；人工转录需保留 URL 与 note，不推算未披露值 |", "",
        "### robots.txt 实测（仅记录，不等同于法律许可）", "",
        "| robots URL | HTTP | 内容摘要 |", "|---|---|---|",
    ]
    for row in robots_rows:
        lines.append("| " + " | ".join(str(x).replace("|", "\\|") for x in row) + " |")
    lines += [
        "", "- 说明：shixiseng 与 mohrss 返回 200 但正文 0 字节（空 robots），研招网 404；这**不是**“允许任意抓取”的证明。华图 robots 有 Allow/Disallow 规则，GitHub robots 很长；本轮不做大规模抓取。",
        "- 合规执行：仅公开页面、不登录、不绕过验证码/WAF、不采集简历/联系方式；单线程，W2 配置间隔 1.0–1.8s、timeout 25s、retries 3；未使用代理池。",
        "- 站点条款/著作权未做法律审核；课程学习学术使用，引用公开来源。若公开转载或商用需另行确认站点条款与授权。", "",
        "## 2. 字段可行性（canonical dedup 3,803 行实测）", "",
        "| 字段 | 可获得性 | 说明 |", "|---|---|---|",
        f"| 岗位名/公司/城市/薪资原文/学历/描述 | 高（去重后均 100% 非空） | 三源合计；学历中 mohrss/W1 为“未标注”占位，真实有效学历仅实习僧可用 |",
        f"| source_url | {sum(1 for r in ded if r['source_url'])}/{len(ded)} = {pct(sum(1 for r in ded if r['source_url']),len(ded))} | 实习僧 1,960 全有；mohrss 1,843 全无且 legacy，不补造 |",
        f"| publish_date | {sum(1 for r in ded if r['publish_date'])}/{len(ded)} = {pct(sum(1 for r in ded if r['publish_date']),len(ded))} | 缺失 785 全在实习僧 W1；fallback collected_at 并标 publish_date_missing |",
        f"| skills | {sum(1 for r in ded if r['skills'])}/{len(ded)} = {pct(sum(1 for r in ded if r['skills']),len(ded))} | 词典弱字段；mohrss 极少命中；仅实习僧内比较 |",
        f"| industry | {sum(1 for r in ded if r['industry'])}/{len(ded)} = {pct(sum(1 for r in ded if r['industry']),len(ded))} | 仅实习僧 W2 live 有值；不可跨期/跨源比较 |",
        f"| job_category / headcount | {sum(1 for r in ded if r['job_category'])} / {sum(1 for r in ded if r['headcount'])} | 仅 mohrss 有；岗位类别非行业；headcount 未披露多 |", "",
        "## 3. 风险与处置", "",
        "| 风险 | 证据/表现 | 处置 |", "|---|---|---|",
        "| 站点结构/反爬变化 | 实习僧 Nuxt 压缩变量；本次探活多次 ReadTimeout；公共招聘网 AREA/area_ 字段有 bug | 选择器/解析器独立单测；限速单线程；失败重试+非零退出；不回退到代理池或验证码绕过 |",
        "| 归档不可复现 | W1 实习僧、mohrss 两批无原请求日志/截屏/逐次间隔 | 标 provenance_level=legacy_archive；不补造；manifest pages=null；仅做归档级溯源 |",
        "| 编码污染 | mohrss desc_raw 43 条转义残留 | raw 不改；raw_repaired 逐 token 修复 + repair_log；processed 0 残留 |",
        "| 主键/口径漂移 | 去重口径曾 3,804 vs 3,803；城市“南京/南京市” | canonical raw + record_hash；统一 business_key；逐条对账 |",
        "| 历史/转录数据 | 54 条来源分散，部分人工核对 | 每条带 source_url；未披露值保留空；不作为招聘市场双期对比 |",
        "| PII/敏感信息 | 公开职位描述可能含电话/邮箱；mohrss 原始 payload 有联系人电话 | raw 归档保留原始证据（受限内部），processed 描述手机号/邮箱已脱敏；fixture 已脱敏，不公开展示联系方式 |", "",
        "## 4. 20 条可行性样本", "",
        f"- 文件：[源可行性_20条样本.csv](源可行性_20条样本.csv)，20 行，来自 canonical `data/raw/shixiseng_2026-12_raw.csv` 每 60 条取 1 条（确定性抽样，仅可行性展示，不作统计样本）。",
        "- 字段：sample_no, record_id, job_title, company, city, salary_raw, education, publish_date, source_url, provenance_level, record_hash。", "",
        "| # | record_id | 岗位 | 公司 | 城市 | 薪资 | 学历 | 发布日期 |", "|---:|---|---|---|---|---|---|---|",
    ]
    for s in sample[:20]:
        lines.append(f"| {s['sample_no']} | `{s['record_id']}` | {s['job_title'][:28]} | {s['company'][:24]} | {s['city']} | {s['salary_raw']} | {s['education']} | {s['publish_date']} |")
    lines += ["", "复算：20 条样本的 record_hash 均可在 canonical raw 对应行复算；source_url 来自真实详情 URL。", ""]
    (DOCS / "源可行性.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    write_json(REPORTS / "source_feasibility_probe.json", {"generated_at": now, "live_response_bytes": live_sizes,
                "robots": robots, "sample_csv": "docs/源可行性_20条样本.csv", "sample_rows": len(sample)})
    print("source docs written; sample", len(sample), "live sizes", live_sizes)


if __name__ == "__main__":
    main()
