# -*- coding: utf-8 -*-
"""用正确的行政编码字段(aab301/area)重算省份分布，修正此前用 area_（有 bug）的错误结论。"""
import sys, os, json, collections
sys.stdout.reconfigure(encoding="utf-8")
import pandas as pd

ROOT = r"D:\下载\桌面\大二课程\python大作业1"
df = pd.read_json(os.path.join(ROOT, "data", "raw", "mohrss_2026W1.json"), encoding="utf-8")

# GB/T 2260 省级编码
PROV = {
    "11": "北京", "12": "天津", "13": "河北", "14": "山西", "15": "内蒙古",
    "21": "辽宁", "22": "吉林", "23": "黑龙江", "31": "上海", "32": "江苏",
    "33": "浙江", "34": "安徽", "35": "福建", "36": "江西", "37": "山东",
    "41": "河南", "42": "湖北", "43": "湖南", "44": "广东", "45": "广西",
    "46": "海南", "50": "重庆", "51": "四川", "52": "贵州", "53": "云南",
    "54": "西藏", "61": "陕西", "62": "甘肃", "63": "青海", "64": "宁夏",
    "65": "新疆",
}

print("=" * 72)
print("省份分布对比：错误字段 area_ vs 正确字段 aab301 编码")
print("=" * 72)

print("\n[错误做法] 用 area_ 字段（实测该字段内容与记录不符，含 bug）：")
bad = df["area_"].astype(str).value_counts().head(8)
for k, v in bad.items():
    print(f"   {k:22s} {v:5d}  {100*v/len(df):5.1f}%")

df["prov_code"] = df["aab301"].astype(str).str[:2]
df["province"] = df["prov_code"].map(PROV).fillna("其他/未知")
print("\n[正确做法] 用 aab301 行政编码前 2 位映射省级：")
good = df["province"].value_counts()
for k, v in good.items():
    print(f"   {k:10s} {v:5d}  {100*v/len(df):5.1f}%")

top3 = good.head(3).sum() / len(df)
print(f"\n   覆盖省份数 = {len(good)}")
print(f"   前 3 省集中度 = {100*top3:.1f}%")
print(f"   → 结论：{'仍严重偏斜' if top3 > 0.6 else '偏斜可接受' if top3 > 0.4 else '分布较均衡'}")

# 城市级：aab301 前4位 = 地级市
CITY = {
    "1101": "北京", "3101": "上海", "4401": "广州", "4403": "深圳", "3301": "杭州",
    "3201": "南京", "5101": "成都", "4201": "武汉", "6101": "西安", "5001": "重庆",
    "1201": "天津", "3205": "苏州", "3302": "宁波", "3401": "合肥", "4301": "长沙",
    "4101": "郑州", "3702": "青岛", "3701": "济南", "3501": "福州", "3502": "厦门",
    "2101": "沈阳", "2102": "大连", "2301": "哈尔滨", "5301": "昆明",
    "4210": "荆州", "4211": "黄冈", "4206": "襄阳", "4203": "十堰", "4228": "恩施",
    "4202": "黄石", "4209": "孝感", "4205": "宜昌", "4213": "随州",
}
df["city_code"] = df["aab301"].astype(str).str[:4]
df["city"] = df["city_code"].map(CITY)
print(f"\n[城市] aab301 前 4 位可映射到 {df['city'].notna().sum()} 条")
print("   已识别城市 TOP10：")
for k, v in df["city"].value_counts().head(10).items():
    print(f"      {k:10s} {v:5d}")
unknown = df[df["city"].isna()]
print(f"   未映射城市 {len(unknown)} 条，样例编码: {list(unknown['city_code'].unique()[:10])}")

# 薪资 × 省份 是否真有差异
print("\n[交叉验证] 各省中位月薪（样本 >= 30）：")
lo = pd.to_numeric(df["acb241"], errors="coerce")
hi = pd.to_numeric(df["acb242"], errors="coerce")
df["sal_mid"] = (lo + hi) / 2
g = df[df.sal_mid > 0].groupby("province")["sal_mid"].agg(["count", "median", "mean"]).query("count>=30")
print(g.sort_values("median", ascending=False).round(0).to_string())

df.to_json(os.path.join(ROOT, "data", "clean", "mohrss_with_geo.json"),
           orient="records", force_ascii=False, indent=1)
print(f"\n已写出带正确地理字段的中间文件")
