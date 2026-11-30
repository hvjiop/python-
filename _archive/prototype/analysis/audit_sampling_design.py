# -*- coding: utf-8 -*-
"""核查分层采样的方法学陷阱：等额配额 vs 真实总体。

关键问题：
  分层采集是"每城固定 2 页 = 40 条"，属于【等额配额抽样】。
  这会导致样本里每个城市条数相近，若直接拿样本画"城市岗位热力图"，
  会显示"各城市岗位数差不多"——这是抽样设计造成的假象，不是真实分布。
  真实分布必须用 site 返回的 totalcount（在册岗位总数）。
"""
import sys, os, json, collections
sys.stdout.reconfigure(encoding="utf-8")
import pandas as pd

ROOT = r"D:\下载\桌面\大二课程\python大作业1"
tp = os.path.join(ROOT, "data", "raw", "mohrss_stratified.json.city_total.json")
total = json.load(open(tp, encoding="utf-8"))

rows = json.load(open(os.path.join(ROOT, "data", "raw", "mohrss_stratified.json"), encoding="utf-8"))
df = pd.DataFrame(rows)

print("=" * 78)
print("一、真实总体（site 返回 totalcount）vs 样本条数")
print("=" * 78)
print(f"{'城市':10s} {'在册岗位数':>10s} {'本次样本':>8s} {'采样率':>8s}")
print("-" * 78)
samp = df["_query_city"].value_counts()
for city, t in sorted(total.items(), key=lambda x: -x[1]):
    s = samp.get(city, 0)
    rate = f"{100*s/t:.2f}%" if t else "—"
    print(f"{city:10s} {t:>10d} {s:>8d} {rate:>8s}")

print("-" * 78)
print(f"合计在册 {sum(total.values())} 个岗位（33 城），本次采样 {len(df)} 条")
print(f"整体采样率 {100*len(df)/sum(total.values()):.2f}%")

print("\n" + "=" * 78)
print("二、两种口径的『城市岗位量』对比（这决定热力图怎么做）")
print("=" * 78)
comp = pd.DataFrame({
    "真实在册数": pd.Series(total),
    "样本条数": samp,
}).fillna(0)
comp["样本占比%"] = (comp["样本条数"] / len(df) * 100).round(1)
comp["真实占比%"] = (comp["真实在册数"] / comp["真实在册数"].sum() * 100).round(1)
comp = comp.sort_values("真实在册数", ascending=False)
print(comp.head(15).to_string())
print("\n→ 若用样本条数画热力图：TOP5 城市占比 "
      f"{comp.nlargest(5,'样本条数')['样本占比%'].sum():.0f}%")
print(f"→ 若用真实在册数画热力图：TOP5 城市占比 "
      f"{comp.nlargest(5,'真实在册数')['真实占比%'].sum():.0f}%")
print("   → 两者差异 = 抽样设计造成的偏差，报告中必须用真实在册数")

print("\n" + "=" * 78)
print("三、结论")
print("=" * 78)
print("""
  等额配额抽样（每城40条）的正确用法：
    ✅ 薪资分布、学历/经验相关性、技能词频 —— 需要"每类都够样本量"
    ❌ 城市岗位热力图 —— 会被配额拉平，必须换成 totalcount 真实数

  因此本项目需要产出两份城市数据：
    city_total.json  → 真实在册岗位数 → 热力图 / 地图
    clean_data.csv   → 抽样明细       → 薪资 / 相关性 / 词云
""")
