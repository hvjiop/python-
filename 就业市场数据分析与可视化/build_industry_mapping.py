#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B-05｜行业映射：实习僧 industry 文本→国民经济行业门类（粗映射，供报告解释）；mohrss industry_code 列出可映射/不可映射原因。"""
from __future__ import annotations

from collections import Counter
from datetime import datetime
from pathlib import Path

from src.pipeline.common import DOCS, DT_FORMAT, PROCESSED, ROOT, read_csv, write_csv

# 源站行业大类原文 -> 国民经济行业分类（GB/T 4754-2017）门类，粗粒度、一对多时注明
SHIXI_MAP = {
    "互联网/游戏/软件": ("I 信息传输、软件和信息技术服务业", "较可靠"),
    "汽车/机械/制造": ("C 制造业", "较可靠"),
    "广告/传媒/公关/展览": ("L 租赁和商务服务业（广告/会展）；部分属 R 文化、体育和娱乐业", "跨门类粗映射"),
    "教育/培训": ("P 教育", "较可靠"),
    "金融/经济/投资/财会": ("J 金融业（财务/会计服务也可能属 L）", "粗映射"),
    "企业服务/咨询": ("L 租赁和商务服务业", "较可靠"),
    "快消/百货/批发/零售": ("F 批发和零售业", "较可靠"),
    "电子/通信/硬件": ("C 制造业（硬件制造）；通信服务部分属 I", "跨门类粗映射"),
    "医疗/健康/制药/生物": ("C 制造业（医药/生物制造）；医疗服务属 Q 卫生和社会工作", "跨门类粗映射"),
    "房产/家居/物业/建筑": ("K 房地产业（物业/家居零售）；建筑施工属 E 建筑业", "跨门类粗映射"),
    "化工/能源/环保": ("C 制造业（化工）；能源供应属 D；环保属 N", "跨门类粗映射"),
    "不限": ("不映射：源站“不限/未指定”，不是行业门类", "特殊类，不用于行业结构"),
    "交通/贸易/物流": ("G 交通运输、仓储和邮政业；贸易部分属 F", "跨门类粗映射"),
    "餐饮/酒店/旅游/娱乐": ("H 住宿和餐饮业；娱乐部分属 R 文化、体育和娱乐业", "跨门类粗映射"),
    "公共事业/NGO/政府": ("S 公共管理、社会保障和社会组织；公共设施部分属 N", "跨门类粗映射"),
    "农林牧渔/其他": ("A 农、林、牧、渔业（其他为兜底）", "粗映射"),
    "制药/生物工程": ("C 制造业（医药制造）", "较可靠"),
}
# mohrss aac011 数值码：来源归档无官方码表，仅 _archive/early-docs/字段字典.md 的经验推断，低置信，不用于强结论
MOHRSS_MAP = {
    "90": ("其他/未分类（经验推断）", "低置信/特殊类，不用于行业结构"),
    "00": ("未填报", "缺失特殊类"),
    "31": ("C 制造业（经验推断）", "低置信"),
    "21": ("F 批发和零售业（经验推断）", "低置信"),
    "71": ("O 居民服务、修理和其他服务业（经验推断）", "低置信"),
    "61": ("H 住宿和餐饮业（经验推断）", "低置信"),
    "41": ("E 建筑业（经验推断）", "低置信"),
    "44": ("G 交通运输、仓储和邮政业（经验推断）", "低置信"),
    "14": ("无法可靠映射", "无官方码表；仅 26 行；不猜测"),
    "47": ("无法可靠映射", "无官方码表；仅 24 行；不猜测"),
    "81": ("无法可靠映射", "无官方码表；仅 6 行；不猜测"),
    "11": ("无法可靠映射", "无官方码表；仅 1 行；不猜测"),
}


def pct(n: int, d: int) -> str:
    return f"{n/d*100:.2f}%" if d else "0.00%"


def main() -> None:
    now = datetime.now().strftime(DT_FORMAT)
    _, ded = read_csv(PROCESSED / "jobs_recent_1y_dedup.csv")
    w2 = [r for r in ded if r["source"] == "shixiseng_2026-12"]
    moh = [r for r in ded if r["source_group"] == "mohrss"]
    ind_counts = Counter((r["industry"] or "").strip() for r in w2)
    assert "" not in ind_counts
    missing_ind = [r for r in ded if not (r["industry"] or "").strip()]

    mapping_rows = []
    for val, cnt in ind_counts.most_common():
        target, conf = SHIXI_MAP.get(val, ("未映射（未列入静态映射表）", "未映射"))
        mapping_rows.append({
            "source": "shixiseng.industry", "raw_code_or_label": val, "rows_dedup": cnt,
            "national_category_zh": target, "confidence": conf,
            "note": "粗映射用于报告解释；热力图 c4 直接使用源站行业标签，不依赖此粗映射",
        })
    write_csv(ROOT / "data" / "handoff" / "industry_mapping.csv", list(mapping_rows[0].keys()), mapping_rows)

    code_counts = Counter((r.get("industry_code") or "").strip() for r in moh)
    moh_rows = []
    for code, cnt in code_counts.most_common():
        target, conf = MOHRSS_MAP.get(code, ("未映射（未列入）", "未映射"))
        moh_rows.append({
            "source": "mohrss.industry_code", "raw_code_or_label": code, "rows_dedup": cnt,
            "national_category_zh": target, "confidence": conf,
            "note": "仅归档字段字典的经验推断；不得据此做行业结构强结论",
        })
    # 写一个合并长表，覆盖两个源出现过的全部 industry/industry_code 类别
    allrows = mapping_rows + moh_rows
    write_csv(ROOT / "data" / "handoff" / "industry_mapping.csv", list(allrows[0].keys()), allrows)

    jobcats = Counter((r.get("job_category") or "").strip() for r in moh if (r.get("job_category") or "").strip())
    lines = [
        "# 行业映射（B-05 补齐，实物口径）", "",
        f"- 生成时间：{now}；脚本：`build_industry_mapping.py`；机读长表：`data/handoff/industry_mapping.csv`。",
        "- 结论先说：**实习僧 `industry` 是可直接用的源站行业大类文本（仅 2026-12 live 有值）；公共招聘网 `industry_code` 缺官方码表，只能低置信粗解释；`job_category` 是岗位类别不是行业。**", "",
        "## 1. 数据中实际存在哪些行业字段", "",
        "| 字段 | 来源 | dedup 非空 | dedup 缺失率 | 结论 |", "|---|---|---|---|---|",
        f"| `industry`（源站行业大类文本） | 仅 shixiseng_2026-12 | {sum(1 for r in ded if r['industry'])}/{len(ded)} = {pct(sum(1 for r in ded if r['industry']),len(ded))} | {pct(len(ded)-sum(1 for r in ded if r['industry']),len(ded))} | W2 1,175 行 100% 有值；W1 785 与 mohrss1,843 全为空（0%），不得猜填 |",
        f"| `industry_code`（mohrss aac011 码） | mohrss 1,843 | {sum(1 for r in ded if r['industry_code'])}/{len(ded)} | 其余源无此字段 | 12 个码值，缺官方映射；archive early doc 只是经验推断 |",
        f"| `job_category`（岗位类别原文） | mohrss 1,833（非空） | {sum(1 for r in ded if r['job_category'])}/{len(ded)} | {pct(len(ded)-sum(1 for r in ded if r['job_category']),len(ded))} | 134 个中文岗位类别（如“专业技术人员”），是职业/岗位分类，不是行业；不做行业代理 |", "",
        "## 2. 实习僧 `industry` 全部出现类别 → 国标门类粗映射（17/17 覆盖）", "",
        "| 源站行业大类 | dedup 行数 | 映射的国民经济行业门类（粗） | 置信/边界 |", "|---|---:|---|---|",
    ]
    for val, cnt in ind_counts.most_common():
        target, conf = SHIXI_MAP[val]
        lines.append(f"| {val} | {cnt} | {target} | {conf} |")
    lines += [
        "", f"- 覆盖检查：源数据出现 {len(ind_counts)} 个不同 `industry` 值，已全部列入；其中可用粗映射 {len(ind_counts)-1} 类，`不限` 1 类显式作为特殊类不映射。无静默未映射类别。",
        "- 映射粒度局限：源站一个标签往往横跨多个国标门类（如“医疗/健康/制药/生物”）；上表是报告解释用的**粗映射**，不能用于严格行业统计/因果。城市行业热力图 c4 直接使用源站原文 `industry`（17 类），不混用本粗映射。", "",
        "## 3. 公共招聘网 `industry_code` 全部出现码值（12/12 有处置）", "",
        "| 码值 | dedup 行业行数 | 处置/经验推断 | 置信与原因 |", "|---|---:|---|---|",
    ]
    for code, cnt in code_counts.most_common():
        target, conf = MOHRSS_MAP[code]
        lines.append(f"| `{code}` | {cnt} | {target} | {conf} |")
    lines += [
        "", f"- 覆盖检查：出现 {len(code_counts)} 个不同码值，全部列入本表（可粗解释/特殊/无法可靠映射三类），不存在遗漏类别。",
        "- 原因：`_archive/early-docs/字段字典.md` 指出 aac011 有 12 个值并给出部分“推断含义”，但仓库无官方 aac011 码表；`00` 是未填报，`90` 是其他/未分类；`14/47/81/11` 连经验推断都缺。不能把推断包装成官方国标映射，故统一标低置信或无法映射。",
        "- 使用建议：行业维度只用 shixiseng W2 live 的 `industry`（n=1,175），报告注明“实习僧本次采集的平台行业大类”；不要把 mohrss `industry_code` 与 shixiseng `industry` 合并成一个行业字段。", "",
        "## 4. job_category（岗位类别，不是行业）", "",
        f"- mohrss `job_category` 有 {len(jobcats)} 个不同中文类别，非空 {sum(jobcats.values())} 行，缺 10 行；它来自源站岗位分类（常见如：{ '、'.join(f'{k}({v})' for k,v in jobcats.most_common(8)) }）。",
        "- 处置：保留原文供 mohrss 岗位结构描述，不做 industry 代理、不映射成国标行业。若报告需要岗位类别，可由 C/D 另行定义职业大类归并规则并公布，不在本次行业映射中猜测。", "",
        "## 5. 缺失口径", "",
        f"- dedup 总缺失 `industry` {len(missing_ind)} / {len(ded)} = {pct(len(missing_ind),len(ded))}；全部来自 W1 归档实习僧与 mohrss 归档（源未提供字段）。",
        "- 不补值、不以岗位名称猜行业。缺失率在 `docs/数据质量报告.md`、`docs/跨源一致性.md` 与 `data/processed/qc_report.json` 同步。", "",
    ]
    (DOCS / "行业映射.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("industry values", len(ind_counts), "mohrss codes", len(code_counts), "mapped rows", len(allrows), "jobcats", len(jobcats))


if __name__ == "__main__":
    main()
