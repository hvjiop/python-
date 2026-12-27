#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B-05｜生成给 D 的图表数据交接包（c4/c5/c6）与数据侧说明。

只从 canonical dedup 主表派生，不改写 processed；交接文件是分析聚合视图，不是 raw。
- c4：仅用 2026-12 live 实习僧（industry 仅此源有值），排除 全国/香港，city×industry 长表。
- c5：dedup 3,803 − 全国7 − 香港3 = 3,793；mohrss 用 area_code 前两位映射省级，实习僧用城市→省映射；未加权。
- c6：仅用 2026-12 live 实习僧去重后的 skills，按岗位提及次数聚合（同一岗位同技能去重）。
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from src.pipeline.common import DT_FORMAT, DOCS, PROCESSED, ROOT, read_csv, write_csv, write_json

HANDOFF = ROOT / "data" / "handoff"
CUTOFF = "2025-12-04"

PROVINCE_BY_CODE = {
    "11": "北京", "12": "天津", "13": "河北", "14": "山西", "15": "内蒙古",
    "21": "辽宁", "22": "吉林", "23": "黑龙江", "31": "上海", "32": "江苏",
    "33": "浙江", "34": "安徽", "35": "福建", "36": "江西", "37": "山东",
    "41": "河南", "42": "湖北", "43": "湖南", "44": "广东", "45": "广西",
    "46": "海南", "50": "重庆", "51": "四川", "52": "贵州", "53": "云南",
    "54": "西藏", "61": "陕西", "62": "甘肃", "63": "青海", "64": "宁夏", "65": "新疆",
}
CITY_PROVINCE = {
    "上海": "上海", "北京": "北京", "天津": "天津", "重庆": "重庆",
    "深圳": "广东", "广州": "广东", "东莞": "广东", "佛山": "广东", "珠海": "广东", "中山": "广东",
    "惠州": "广东", "汕头": "广东", "梅州": "广东", "清远": "广东",
    "杭州": "浙江", "宁波": "浙江", "嘉兴": "浙江", "金华": "浙江", "绍兴": "浙江", "湖州": "浙江", "温州": "浙江",
    "成都": "四川", "南京": "江苏", "苏州": "江苏", "无锡": "江苏", "南通": "江苏", "徐州": "江苏",
    "武汉": "湖北", "黄石": "湖北", "荆州": "湖北", "长沙": "湖南", "株洲": "湖南", "衡阳": "湖南",
    "合肥": "安徽", "芜湖": "安徽", "西安": "陕西", "咸阳": "陕西", "济南": "山东", "济宁": "山东",
    "烟台": "山东", "潍坊": "山东", "日照": "山东", "德州": "山东", "青岛": "山东", "郑州": "河南",
    "新乡": "河南", "三门峡": "河南", "厦门": "福建", "福州": "福建", "漳州": "福建", "南昌": "江西",
    "保定": "河北", "石家庄": "河北", "邯郸": "河北", "廊坊": "河北", "大连": "辽宁", "沈阳": "辽宁",
    "哈尔滨": "黑龙江", "大庆": "黑龙江", "昆明": "云南", "长春": "吉林", "白城": "吉林", "南宁": "广西",
    "呼和浩特": "内蒙古", "贵阳": "贵州", "毕节": "贵州", "海口": "海南", "兰州": "甘肃", "大同": "山西",
    "北京市-北京市": "北京", "省-石家庄市": "河北",
}


def pct(n: int, d: int) -> str:
    return f"{n / d * 100:.2f}%" if d else "0.00%"


def main() -> None:
    now = datetime.now().strftime(DT_FORMAT)
    HANDOFF.mkdir(parents=True, exist_ok=True)
    _, ded = read_csv(PROCESSED / "jobs_recent_1y_dedup.csv")
    n_all = len(ded)
    assert n_all == 3803

    # ---------------- c4 ----------------
    w2 = [r for r in ded if r["source"] == "shixiseng_2026-12"]
    c4rows = [r for r in w2 if r["city"] not in ("全国", "香港", "中国", "澳门", "台湾")]
    c4excluded = Counter(r["city"] for r in w2 if r not in c4rows)
    c4counter: Counter[tuple[str, str]] = Counter()
    for r in c4rows:
        city = r["city"].strip()
        if city.endswith("市") and len(city) > 2:
            city = city[:-1]
        industry = (r["industry"] or "").strip() or "未标注(空)"
        c4counter[(city, industry)] += 1
    c4 = [{"city": c, "industry": i, "job_count": n, "source_scope": "shixiseng_2026-12_dedup",
           "sample_n": len(c4rows), "share_of_sample_pct": round(n / len(c4rows) * 100, 3)}
          for (c, i), n in sorted(c4counter.items(), key=lambda kv: (-kv[1], kv[0][0], kv[0][1]))]
    write_csv(HANDOFF / "chart4_city_industry_heat.csv",
              ["city", "industry", "job_count", "source_scope", "sample_n", "share_of_sample_pct"], c4)

    # ---------------- c5 ----------------
    c5_excluded = [r for r in ded if r["city"] in ("全国", "香港")]
    province_counter: Counter[str] = Counter()
    headcount_sum: Counter[str] = Counter()
    unknown: list[tuple[str, str]] = []
    for r in ded:
        if r["city"] in ("全国", "香港"):
            continue
        province = None
        if r["source_group"] == "mohrss":
            province = PROVINCE_BY_CODE.get(str(r.get("area_code", ""))[:2])
            if province is None:
                unknown.append((r["record_id"], r["city"]))
                province = "未知"
        else:
            key = r["city"].strip()
            province = CITY_PROVINCE.get(key)
            if province is None:
                unknown.append((r["record_id"], r["city"]))
                province = "未知"
        province_counter[province] += 1
        hc = str(r.get("headcount", "")).strip()
        try:
            headcount_sum[province] += int(float(hc)) if hc else 0
        except ValueError:
            pass
    c5_total = sum(province_counter.values())
    assert c5_total == 3793, c5_total
    c5 = [{"province": prov, "job_count": n, "share_pct": round(n / c5_total * 100, 2),
           "headcount_sum": headcount_sum[prov], "weighted": "false",
           "source_scope": "jobs_recent_1y_dedup_excl_national_hk"}
          for prov, n in sorted(province_counter.items(), key=lambda kv: (-kv[1], kv[0]))]
    write_csv(HANDOFF / "chart5_province_map.csv",
              ["province", "job_count", "share_pct", "headcount_sum", "weighted", "source_scope"], c5)

    # ---------------- c6 ----------------
    skill_counts: Counter[str] = Counter()
    records_with_skills = 0
    for r in w2:
        skills = [s.strip() for s in str(r.get("skills", "")).split("|") if s.strip()]
        if skills:
            records_with_skills += 1
        for s in sorted(set(skills)):
            skill_counts[s] += 1
    total_mentions = sum(skill_counts.values())
    c6 = [{"skill": s, "freq": n, "ratio_pct": round(n / len(w2) * 100, 2), "records_with_skill": n,
           "denominator": len(w2), "scope": "shixiseng_2026-12_dedup"}
          for s, n in sorted(skill_counts.items(), key=lambda kv: (-kv[1], kv[0]))]
    write_csv(HANDOFF / "chart6_skill_frequency.csv",
              ["skill", "freq", "ratio_pct", "records_with_skill", "denominator", "scope"], c6)

    summary = {
        "generated_at": now, "script": "build_handoff.py", "input": "data/processed/jobs_recent_1y_dedup.csv",
        "input_rows": n_all, "cutoff": CUTOFF,
        "c4": {"file": "data/handoff/chart4_city_industry_heat.csv", "rows_in_scope": len(c4rows),
               "excluded_non_city": dict(c4excluded), "distinct_cities": len({x["city"] for x in c4}),
               "distinct_industries": len({x["industry"] for x in c4}), "cells_nonzero": len(c4),
               "total_job_count": sum(x["job_count"] for x in c4),
               "scope": "仅实习僧 2026-12 live dedup 1175 行；industry 仅该源有值"},
        "c5": {"file": "data/handoff/chart5_province_map.csv", "rows_in_scope": c5_total,
               "excluded": len(c5_excluded), "excluded_detail": dict(Counter(r["city"] for r in c5_excluded)),
               "provinces": len(c5), "unknown_assigned": len(unknown), "unknown_examples": unknown[:10],
               "total_job_count": c5_total, "total_headcount_sum": sum(headcount_sum.values()),
               "note": "未加权；headcount_sum 仅 mohrss 招聘人数（未披露为空），不能当总招聘人数。加权须另按 city_total 可用33城。"},
        "c6": {"file": "data/handoff/chart6_skill_frequency.csv", "scope_rows": len(w2),
               "records_with_skills": records_with_skills, "distinct_skills": len(c6),
               "total_mentions": total_mentions, "top10": c6[:10],
               "ratio_definition": "freq / 该 scope 去重岗位总数 1175（分母含 skills 为空岗位）"},
    }
    write_json(HANDOFF / "MANIFEST.json", summary)

    # ---------------- docs/图表数据交接卡.md ----------------
    top_c4 = c4[:8]
    top_c6 = c6[:10]
    lines = [
        "# 图表数据交接卡（B → D：c4 / c5 / c6）", "",
        f"- 生成时间：{now}；生成脚本：`build_handoff.py`；数据主表：`data/processed/jobs_recent_1y_dedup.csv`（3,803 行，canonical）。",
        "- 交接文件：`data/handoff/`；机器可读汇总：`data/handoff/MANIFEST.json`。", "",
        "## c4 城市 × 行业岗位密度热力图", "",
        "| 项 | 交接口径 |", "|---|---|",
        "| 数据文件 | `data/handoff/chart4_city_industry_heat.csv`（长表，非零组合） |",
        "| 列名与单位 | `city`（城市名，已去尾缀市）、`industry`（实习僧行业大类原文）、`job_count`（岗位数，整数）、`sample_n`（样本量 1,171）、`share_of_sample_pct`（占 scope 百分比） |",
        f"| 范围 / 样本量 | 仅 `source=shixiseng_2026-12` 的 dedup 岗位：{len(w2):,} 行；剔除非城市见下，热力图样本 **{len(c4rows):,}** 行，{len({x['city'] for x in c4})} 个城市 × {len({x['industry'] for x in c4})} 个行业，非零格子 {len(c4)} |",
        f"| 过滤 / 剔除规则 | 仅 W2 live（industry 只有此源有值）；剔除城市 `全国` {c4excluded.get('全国',0)} 条、`香港` {c4excluded.get('香港',0)} 条（共 {sum(c4excluded.values())} 条）；observed city×industry 聚合，缺失格子视 0 不补 |",
        "| industry 未知处理 | W2 live `industry` 非空 100%，无空值；值 `不限` 是源站真实类别（保留，不并入未知）。其他源 industry 全空（W1/mohrss），禁止把空值填成“未知”后混入同一热力图 |",
        "| 已知坑 | ① W2 57 个城市值极端集中上海/北京，比例不代表全国；② 仅描述性，不做总体推断；③ 与旧 chart4 若用全源数据，样本量与分布会不同，必须在图注写清新 scope |",
        "| 责任 / 联系人 | 数据口径：B 数据采集工程师；图实现：D 可视化工程师；最终验收：A |",
        "", "Top 组合（job_count）：" + "；".join(f"{x['city']}×{x['industry']}={x['job_count']}" for x in top_c4) + "。", "",
        "## c5 省级岗位分布地图（修正合计与剔除规则）", "",
        "| 项 | 交接口径 |", "|---|---|",
        "| 数据文件 | `data/handoff/chart5_province_map.csv`；字段 `province`, `job_count`, `share_pct`, `headcount_sum`, `weighted`, `source_scope` |",
        "| 样本量 / 合计 | 主表 3,803 − 全国 **7** − 香港 **3** = **3,793** 行；`job_count` 合计必须 **3,793**（旧版 3,793 vs 3,803 的差就是这 10 条） |",
        "| 过滤 / 剔除规则 | `city in ('全国','香港')` 不参与省级地图；地图标注“不含全国岗位 7 条、香港 3 条”；无其他城市被静默删除 |",
        "| 省归属规则 | mohrss 用归档可靠字段 `area_code` 前两位（GB/T 2260）映射省级；实习僧用标准化城市名→省映射（映射表在 `build_handoff.py`）；`全国/香港` 剔除；未映射数 " + str(len(unknown)) + " |",
        "| 权重 / 注释 | `weighted=false`：本表是**未加权**岗位条数，不得写成“估计真实岗位总量”。若要加权，仅 `data/processed/city_total.csv` 的 33/36 城可用，其余 3 城 unavailable；须另出加权版并标注覆盖缺口，不要悄悄混用两套口径 |",
        "| 已知坑 | ① `headcount_sum` 只有 mohrss 有招聘人数（且很多未披露），不能当全体总招聘人数；② 城市值有“武汉市/武汉”等混写与省级残留，本交接已按 province 聚合规避，但城市级图仍需标准化；③ 该表为路线建议，原 D 图表文件不在本仓库，需 D 用本表替换数据并更新图注 |",
        "| 责任 / 联系人 | 数据口径：B；图实现：D；最终确认：A |",
        "", f"Top 省份：{'；'.join(f'{x['province']}={x['job_count']}' for x in c5[:10])}。", "",
        "## c6 技能词云", "",
        "| 项 | 交接口径 |", "|---|---|",
        "| 数据文件 | `data/handoff/chart6_skill_frequency.csv`；字段 `skill`, `freq`(提及岗位数), `ratio_pct`, `records_with_skill`, `denominator`, `scope` |",
        f"| 范围 / 样本量 | 仅 `source=shixiseng_2026-12` 去重 1,175 行；有技能标签岗位 {records_with_skills:,} 行；技能词 {len(c6)} 个；总提及 {total_mentions:,} 次 |",
        "| 过滤 / 剔除规则 | 仅 W2 live；`skills` 按 `|` 拆；同一岗位同一技能只计 1 次（去重）；空 skills 保留在分母，不补值；不混入 W1（抽取方式/覆盖 91.7% vs 79.7% 不同） |",
        "| ratio 定义 | `ratio_pct = freq / 1175 × 100`（分母是该 scope 全部去重岗位，含 skills 为空者）；不是“技能词占全部词比例” |",
        "| 已知坑 | `skills` 是词典弱字段：只反映描述中提及，不代表硬性要求；英文技能用边界正则，中文子串匹配；词典 66 个技能，词外技能未收录。不能解释为市场需求总体 |",
        "| 责任 / 联系人 | 数据口径：B；词云实现：D；最终确认：A |",
        "", "Top 技能：" + "；".join(f"{x['skill']}={x['freq']}（{x['ratio_pct']}%）" for x in top_c6) + "。", "",
        "## 其他图表的数据侧说明（非本卡主范围）", "",
        "- **chart2 月薪 Top10 偏置**：任务书提到的“9/10 湖北”无法从当前仓库复现——本仓库没有 chart2 聚合文件。数据侧事实：mohrss 归档湖北（尤其荆州等）样本占比高；`city` 同时存在“武汉/武汉市”“黄石/黄石市”“襄阳/襄阳市”等写法；薪资有元/月、元/天、K/月三种单位。若做城市月薪榜：先统一城市去“市”后缀、只保留有薪资数字岗位、排除 2 条标记异常，并披露城市样本量；小样本城市均值极不稳定，建议设最小样本量并优先中位数。不得把榜单呈现为全国城市薪资排名。",
        "- **图表合计**：任何图若显示总样本，应为 3,803（去重分析主表）；地图 c5 显示 3,793 时必须就近备注“剔除全国 7、香港 3”。", "",
        "## 验收签字", "",
        "| 角色 | 姓名 | 日期 | 意见 |", "|---|---|---|---|",
        "| B 数据交接人 | 数据采集工程师（整改执行） | " + now[:10] + " | 已交付上述口径与文件 |",
        "| D 接收人 | 待 D 填写 |  | 待 D 复核 c4/c5/c6 口径并签字 |",
        "| A 项目经理 | 待 A 填写 |  | 待 A 确认加权/未加权与最终图表注释口径 |", "",
        "> 本环境无法代替 D/A 作出真实签字；签字栏保持待确认，不伪造姓名或已验收结论。",
    ]
    (DOCS / "图表数据交接卡.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # handoff README
    readme = [
        "# 图表数据交接包（c4/c5/c6）", "",
        f"生成时间：{now}；`build_handoff.py` 从 canonical dedup 派生。不是 raw，不是新的分析结论。",
        f"- `chart4_city_industry_heat.csv`：{len(c4)} 行，scope {len(c4rows)} 行 W2 live，按 job_count 降序。",
        f"- `chart5_province_map.csv`：{c5_total} 行岗位对应 {len(c5)} 个省份聚合；剔除全国7+香港3；未加权。",
        f"- `chart6_skill_frequency.csv`：{len(c6)} 个技能；scope 1,175；{records_with_skills} 行有标签；总提及 {total_mentions}。",
        "- 口径、坑、样本量、签字栏见 `docs/图表数据交接卡.md`；机器可读 `MANIFEST.json`。", "",
    ]
    (HANDOFF / "README.md").write_text("\n".join(readme) + "\n", encoding="utf-8")

    print("c4 rows", len(c4), "scope", len(c4rows), "excluded", dict(c4excluded))
    print("c5 total", c5_total, "provinces", len(c5), "unknown", len(unknown), unknown[:5], "hc_sum", sum(headcount_sum.values()))
    print("c6 skills", len(c6), "records_with", records_with_skills, "mentions", total_mentions)
    print("top6", [(x["skill"], x["freq"]) for x in c6[:8]])


if __name__ == "__main__":
    main()
