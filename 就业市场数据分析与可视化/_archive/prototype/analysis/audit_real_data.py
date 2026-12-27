# -*- coding: utf-8 -*-
"""用真实落盘数据复核各分析维度可行性（不猜，全部算出来）。"""
import sys, os, json, re, collections
sys.stdout.reconfigure(encoding="utf-8")
import pandas as pd

ROOT = r"D:\下载\桌面\大二课程\python大作业1"
p = os.path.join(ROOT, "data", "raw", "mohrss_2026W1.json")
rows = json.load(open(p, encoding="utf-8"))
df = pd.DataFrame(rows)
print("=" * 70)
print(f"主源落盘 {len(df)} 条 × {len(df.columns)} 字段")

# --- 薪资可分析性 ---
df["sal_lo"] = pd.to_numeric(df["acb241"], errors="coerce")
df["sal_hi"] = pd.to_numeric(df["acb242"], errors="coerce")
df["sal_mid"] = (df["sal_lo"] + df["sal_hi"]) / 2
valid = df["sal_mid"].notna()
print(f"\n[薪资] 有效 {valid.sum()}/{len(df)} = {100*valid.mean():.1f}%")
print(f"  分位: P10={df.sal_mid.quantile(.1):.0f} P25={df.sal_mid.quantile(.25):.0f} "
      f"P50={df.sal_mid.median():.0f} P75={df.sal_mid.quantile(.75):.0f} P90={df.sal_mid.quantile(.9):.0f}")
print(f"  偏度={df.sal_mid.skew():.2f}  → {'右偏，需对数或分箱' if df.sal_mid.skew() > 1 else '接近对称'}")
out_lo = (df.sal_lo < 1000).sum(); out_hi = (df.sal_hi > 100000).sum(); inv = (df.sal_hi < df.sal_lo).sum()
print(f"  异常：下限<1000 {out_lo} 条 / 上限>10万 {out_hi} 条 / 上下限倒挂 {inv} 条")

# --- 城市 ---
print(f"\n[城市] acb202 唯一值 {df.acb202.nunique()} 个 → 明显是地址串")
print("  样例:", [str(x)[:24] for x in df.acb202.dropna().unique()[:3]])
print(f"  area_ (区县) 唯一值 {df.area_.nunique()} 个 → 可用但粒度是区县")
print("  area_ TOP6:", collections.Counter(df.area_.dropna()).most_common(6))
# 行政编码前2位=省
prov = df["area"].astype(str).str[:2].value_counts()
print(f"  area 编码前2位(省)分布：{len(prov)} 个省级单元")
print("  TOP6:", dict(prov.head(6)))

# --- 学历/经验（再确认一次）---
print(f"\n[学历] acb228 取值分布: {dict(df.acb228.astype(str).value_counts())}")
print(f"[经验] acb239 取值分布: {dict(df.acb239.astype(str).value_counts())}")

# --- 技能词（再确认）---
df["txt"] = (df["aca112"].astype(str) + " " + df["aca111_"].astype(str) + " " + df["acb22a"].astype(str))
df["txt_len"] = df["acb22a"].astype(str).str.len()
print(f"\n[技能词] acb22a 长度: 中位 {df.txt_len.median():.0f}, 均值 {df.txt_len.mean():.0f}, "
      f"长度>30的占比 {100*(df.txt_len>30).mean():.1f}%")
SKILLS = ["python", "java", "sql", "excel", "ai", "人工智能", "大模型", "机器学习",
          "数据分析", "算法", "linux", "c++", "javascript", "vue", "docker"]
hits = {s: df.txt.str.lower().str.contains(re.escape(s), na=False).sum() for s in SKILLS}
print("  命中条数:", {k: int(v) for k, v in sorted(hits.items(), key=lambda x: -x[1]) if v > 0})
print(f"  → 全零或个位数的技能词：{[k for k,v in hits.items() if v < 5]}")

# --- 行业 / 单位类型 ---
print(f"\n[行业] aac011 分布: {dict(df.aac011.astype(str).value_counts().head(8))}")
print(f"[单位类型] aac014 唯一值: {df.aac014.nunique()} 个，取值 {list(df.aac014.astype(str).unique()[:5])}")

# --- 招聘人数 ---
n1 = pd.to_numeric(df["acb222"], errors="coerce").fillna(0)
n2 = pd.to_numeric(df["acb21e"], errors="coerce").fillna(0)
print(f"\n[招聘人数] acb222>0: {(n1>0).sum()} 条, acb21e>0: {(n2>0).sum()} 条, 两者都0: {((n1==0)&(n2==0)).sum()} 条")

# --- 时间 ---
print(f"\n[时间] s_aae395(发布) 唯一日期数 {df.s_aae395.nunique()}，"
      f"TOP3 日期占比 {100*df.s_aae395.value_counts(normalize=True).head(3).sum():.1f}%")

# --- 交叉：城市 × 薪资 是否有区分度 ---
print(f"\n[交叉] 按 area_ 分组的中位薪资（样本>=20 的城市）：")
g = df[df.sal_mid.notna()].groupby("area_")["sal_mid"].agg(["count", "median"]).query("count>=20")
print(g.sort_values("median", ascending=False).to_string())
