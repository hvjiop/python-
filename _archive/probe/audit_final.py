# -*- coding: utf-8 -*-
"""以落盘真实数据为准，核对文档中每个关键数字。"""
import sys, json, os, re, collections
sys.stdout.reconfigure(encoding="utf-8")
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def load(n):
    with open(os.path.join(BASE,"data","raw",n), encoding="utf-8") as f:
        return json.load(f)

m1 = load("mohrss_2026W1.json")
ms = load("mohrss_stratified.json")
sx = load("shixiseng_2026W1.json")

print("="*72)
print("D1 mohrss_2026W1.json  记录数 =", len(m1))
print("="*72)
print("[主键唯一] acb200 唯一数 =", len({x.get("acb200") for x in m1}))
print("[发布日期] 不同日期 =", len({(x.get("s_aae395") or "")[:10] for x in m1}))
print("           分布 TOP5:", collections.Counter((x.get("s_aae395") or "")[:10] for x in m1).most_common(5))
print("[学历 acb228] 取值分布:", collections.Counter(str(x.get("acb228")) for x in m1).most_common())
print("[经验 acb239] 取值分布:", collections.Counter(str(x.get("acb239")) for x in m1).most_common())
print("[城市 area_] 数量 =", len({x.get("area_") for x in m1}), "  TOP8:", collections.Counter(x.get("area_") for x in m1).most_common(8))
print("[省份 acb202] 唯一数 =", len({x.get("acb202") for x in m1}))

both = [(x["acb241"], x["acb242"]) for x in m1 if x.get("acb241") and x.get("acb242")]
mids = sorted((a+b)/2 for a,b in both)
def q(p): return int(mids[int(len(mids)*p)])
print(f"[薪资] 双端齐全 {len(both)}/{len(m1)} = {100*len(both)/len(m1):.1f}%")
print(f"       P10={q(.1)} P25={q(.25)} P50={q(.5)} P75={q(.75)} P90={q(.9)} max={int(mids[-1])}")
desc = [len(str(x.get("acb22a") or "")) for x in m1]
desc.sort()
print(f"[描述 acb22a] 中位长度 = {desc[len(desc)//2]}, max = {desc[-1]}, 非空率 = {100*sum(1 for d in desc if d)/len(desc):.1f}%")
print("[招聘人数 acb222] 有值率 = %.1f%%" % (100*sum(1 for x in m1 if (x.get('acb222') or 0)>0)/len(m1)))

print()
print("="*72)
print("D1-stratified mohrss_stratified.json  记录数 =", len(ms))
print("="*72)
print("[主键唯一] =", len({x.get("acb200") for x in ms}))
print("[切片城市] _query_city 分布:", collections.Counter(x.get("_query_city") for x in ms).most_common(12))
print("[城市数] area_ =", len({x.get("area_") for x in ms}))
print("[城市TOP10] =", collections.Counter(x.get("area_") for x in ms).most_common(10))
print("[省份数] =", len({x.get("acb202") for x in ms}))
print("[学历 acb228] =", collections.Counter(str(x.get("acb228")) for x in ms).most_common())
both2 = [(x["acb241"], x["acb242"]) for x in ms if x.get("acb241") and x.get("acb242")]
m2 = sorted((a+b)/2 for a,b in both2)
if m2:
    print(f"[薪资] n={len(m2)} P25={int(m2[len(m2)//4])} P50={int(m2[len(m2)//2])} P75={int(m2[len(m2)*3//4])}")

print()
print("="*72)
print("D2 shixiseng_2026W1.json  记录数 =", len(sx))
print("="*72)
print("[字段] ", sorted(sx[0].keys()))
print("[uuid 唯一] =", len({x.get("uuid") for x in sx}))
print("[学历 education] 分布:", collections.Counter(x.get("education") for x in sx).most_common())
print("[城市 city] 数量 =", len({x.get("city") for x in sx}), " TOP10:", collections.Counter(x.get("city") for x in sx).most_common(10))
dl = sorted(len(str(x.get("description") or "")) for x in sx)
print(f"[描述长度] 中位 = {dl[len(dl)//2]}, max = {dl[-1]}, >=50字符占比 = {100*sum(1 for d in dl if d>=50)/len(dl):.1f}%")
print("[薪资原值样例] ", [x.get("salary_raw") for x in sx[:8]])
print("[salary_raw 非空率] = %.1f%%" % (100*sum(1 for x in sx if x.get('salary_raw'))/len(sx)))
