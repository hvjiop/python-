# -*- coding: utf-8 -*-
"""专项：地区字段到底能用到什么程度（决定地图维度可行性）。"""
import sys, json, os, re, collections
sys.stdout.reconfigure(encoding="utf-8")
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def load(n):
    with open(os.path.join(BASE,"data","raw",n), encoding="utf-8") as f:
        return json.load(f)

ms = load("mohrss_stratified.json")
m1 = load("mohrss_2026W1.json")

PROV = ["北京","天津","上海","重庆","河北","山西","辽宁","吉林","黑龙江","江苏","浙江","安徽",
        "福建","江西","山东","河南","湖北","湖南","广东","海南","四川","贵州","云南","陕西",
        "甘肃","青海","台湾","内蒙古","广西","西藏","宁夏","新疆","香港","澳门"]

print("="*72)
print("[A] 用 aab301 区划码前2位推省份（唯一可信方案）")
print("="*72)
def prov_of(code):
    if not code or not str(code).isdigit() or len(str(code)) < 2:
        return None
    p2 = str(code)[:2]
    m = {"11":"北京","12":"天津","13":"河北","14":"山西","15":"内蒙古","21":"辽宁","22":"吉林",
         "23":"黑龙江","31":"上海","32":"江苏","33":"浙江","34":"安徽","35":"福建","36":"江西",
         "37":"山东","41":"河南","42":"湖北","43":"湖南","44":"广东","45":"广西","46":"海南",
         "50":"重庆","51":"四川","52":"贵州","53":"云南","54":"西藏","61":"陕西","62":"甘肃",
         "63":"青海","64":"宁夏","65":"新疆","71":"台湾","81":"香港","82":"澳门"}
    return m.get(p2)

for tag, data in (("W1", m1), ("stratified", ms)):
    ok = 0; bad = 0; dist = collections.Counter()
    for x in data:
        p = prov_of(x.get("aab301"))
        if p: ok += 1; dist[p] += 1
        else: bad += 1
    print(f"\n[{tag}] aab301 可解析省份: {ok}/{len(data)} = {100*ok/len(data):.1f}%, 无法解析 {bad}")
    print(f"       省份分布 TOP10: {dist.most_common(10)}")
    print(f"       覆盖省份数: {len(dist)}")

print()
print("="*72)
print("[B] area_ 字段的真实内容（抽样 30 个不同值）")
print("="*72)
vals = collections.Counter(x.get("area_") for x in ms)
print(f"  area_ 唯一值 = {len(vals)}")
for v, c in list(vals.items())[:30]:
    kind = "省级" if str(v) in PROV or str(v).replace("省","").replace("市","") in PROV else "市级/其他"
    print(f"    [{kind:6s}] {str(v)[:24]:26s} {c}")

print()
print("="*72)
print("[C] stratified 的 _query_city vs area_ 是否一致")
print("="*72)
match = sum(1 for x in ms if x.get("_query_city") and str(x.get("_query_city")) in str(x.get("area_") or ""))
print(f"  _query_city 出现在 area_ 中: {match}/{len(ms)} = {100*match/len(ms):.1f}%")
print("  → 若比例很低，说明按城市筛选参数未真正生效，或 area_ 存的是单位地址所在省")
for x in ms[:6]:
    print(f"    query={x.get('_query_city'):8s} area_={str(x.get('area_'))[:16]:18s} aab301={x.get('aab301')} acb202={str(x.get('acb202'))[:20]}")

print()
print("="*72)
print("[D] 学历字段 acb228 的非常规取值样本")
print("="*72)
for x in m1:
    if str(x.get("acb228")) != "9":
        print(f"    acb228={x.get('acb228')} | 岗位={str(x.get('aca112'))[:20]:22s} | 单位={str(x.get('aab004'))[:22]}")
