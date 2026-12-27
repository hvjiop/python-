# -*- coding: utf-8 -*-
"""深入验证 aac 系列字段语义：拿实际记录交叉比对。"""
import sys, os, json
sys.stdout.reconfigure(encoding="utf-8")
from collections import Counter

ROOT = r"D:\下载\桌面\大二课程\python大作业1"
rows = json.load(open(os.path.join(ROOT, "data", "raw", "mohrss_2026W1.json"), encoding="utf-8"))

# --- aac183 非默认值的记录，看它们的职位名 ---
print("=" * 72)
print("aac183 非 '000000' 的记录（疑似学科专业代码）")
print("=" * 72)
for r in rows:
    if str(r.get("aac183")) not in ("000000", "None"):
        print(f"  aac183={r.get('aac183')}  职位={r.get('aca112')}  类别={r.get('aca111_')}")
        print(f"     单位={r.get('aab004')}")

# --- aac011 行业码 vs 单位类型码 ---
print("\n" + "=" * 72)
print("aac011 行业码：按码值抽样看实际单位")
print("=" * 72)
for code in ["90", "31", "21", "00", "71", "61", "41", "44"]:
    sample = [r for r in rows if str(r.get("aac011")) == code][:2]
    print(f"\n  aac011={code}  ({sum(1 for r in rows if str(r.get('aac011'))==code)} 条)")
    for s in sample:
        print(f"     单位={str(s.get('aab004'))[:30]}  职位={str(s.get('aca112'))[:28]}")
        print(f"       薪资={s.get('acb241')}-{s.get('acb242')}  aac014={s.get('aac014')}  aac015={s.get('aac015')}")

# --- aac014 / aac015 交叉 ---
print("\n" + "=" * 72)
print("aac014 与 aac015 交叉分布")
print("=" * 72)
cross = Counter((str(r.get("aac014")), str(r.get("aac015"))) for r in rows)
for (c14, c15), n in cross.most_common():
    print(f"  aac014={c14}  aac015={c15}  →  {n} 条")

print("\n  aac015 各值对应单位样例:")
for code in ["0", "5"]:
    sample = [r for r in rows if str(r.get("aac015")) == code][:3]
    for s in sample:
        print(f"    aac015={code}: {str(s.get('aab004'))[:34]}")

# --- aac024 / aac038 ---
print("\n" + "=" * 72)
print("aac024 / aac038 全站恒定值的字段")
print("=" * 72)
print(f"  aac024 取值: {set(str(r.get('aac024')) for r in rows)}")
print(f"  aac038 取值: {set(str(r.get('aac038')) for r in rows)}")
print("  → 恒为 '00'，在本数据集内无区分度")

# --- aac010 vs aae006 ---
print("\n" + "=" * 72)
print("aac010 空值的 32 条记录，有什么共性")
print("=" * 72)
none_rows = [r for r in rows if r.get("aac010") is None]
print(f"  共 {len(none_rows)} 条")
if none_rows:
    print(f"  aac014 分布: {dict(Counter(str(r.get('aac014')) for r in none_rows))}")
    print(f"  aac011 分布: {dict(Counter(str(r.get('aac011')) for r in none_rows))}")
    print(f"  样例单位: {[str(r.get('aab004'))[:24] for r in none_rows[:4]]}")

# --- aac036 / aae013 空串比例 ---
print("\n" + "=" * 72)
print("空串字段汇总（分析时必须当缺失处理）")
print("=" * 72)
for k in ["aac010", "aac036", "aae006", "aae013"]:
    empty = sum(1 for r in rows if r.get(k) == "")
    none = sum(1 for r in rows if r.get(k) is None)
    print(f"  {k:10s} 空串 {empty:5d}  None {none:4d}  → 有效 {len(rows)-empty-none:5d} ({100*(len(rows)-empty-none)/len(rows):.1f}%)")
