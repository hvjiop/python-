# -*- coding: utf-8 -*-
"""统计所有 aacXXX / aabXXX / aaeXXX 字段的实际值分布，反推字段语义。"""
import sys, os, json
sys.stdout.reconfigure(encoding="utf-8")
from collections import Counter

ROOT = r"D:\下载\桌面\大二课程\python大作业1"
rows = json.load(open(os.path.join(ROOT, "data", "raw", "mohrss_2026W1.json"), encoding="utf-8"))
print(f"样本 {len(rows)} 条，字段 {len(rows[0])} 个\n")

# 按前缀分组
groups = {}
for k in rows[0].keys():
    prefix = k[:3]
    groups.setdefault(prefix, []).append(k)

for pre in sorted(groups):
    print(f"=== {pre} 前缀（{len(groups[pre])} 个字段）===")
    print("   " + ", ".join(groups[pre]))
print()

def probe(key, topn=8):
    vals = Counter(str(r.get(key)) for r in rows)
    uniq = len(vals)
    print(f"\n--- {key} ---  唯一值 {uniq} 个")
    for v, c in vals.most_common(topn):
        s = v[:70].replace("\n", " ")
        print(f"    {c:5d}  {100*c/len(rows):5.1f}%  {s}")
    if uniq > topn:
        rest = len(rows) - sum(c for _, c in vals.most_common(topn))
        print(f"    [{uniq-topn} 个其他取值，共 {rest} 条]")

# aac 系列全部展开
for k in groups.get("aac", []):
    probe(k)

print("\n\n" + "=" * 70)
print("对照：aab / aae 系列")
print("=" * 70)
for k in ["aab001", "aab004", "aab091", "aab301", "aab302"]:
    probe(k, 5)
for k in ["aae004", "aae005", "aae006", "aae013", "aae395"]:
    probe(k, 5)
