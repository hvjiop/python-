# -*- coding: utf-8 -*-
"""对比三种采集策略的样本质量，用真实数字确定最终采样方案。"""
import sys, os, json, collections
sys.stdout.reconfigure(encoding="utf-8")
import pandas as pd

ROOT = r"D:\下载\桌面\大二课程\python大作业1"
PROV = {"11":"北京","12":"天津","13":"河北","14":"山西","15":"内蒙古","21":"辽宁","22":"吉林",
        "23":"黑龙江","31":"上海","32":"江苏","33":"浙江","34":"安徽","35":"福建","36":"江西",
        "37":"山东","41":"河南","42":"湖北","43":"湖南","44":"广东","45":"广西","46":"海南",
        "50":"重庆","51":"四川","52":"贵州","53":"云南","54":"西藏","61":"陕西","62":"甘肃",
        "63":"青海","64":"宁夏","65":"新疆"}

def load(name):
    p = os.path.join(ROOT, "data", "raw", name)
    if not os.path.exists(p):
        return None
    return pd.DataFrame(json.load(open(p, encoding="utf-8")))

def prep(df):
    df = df.copy()
    df["prov"] = df["aab301"].astype(str).str[:2].map(PROV).fillna("其他")
    lo = pd.to_numeric(df["acb241"], errors="coerce")
    hi = pd.to_numeric(df["acb242"], errors="coerce")
    df["sal_mid"] = (lo + hi) / 2
    df["valid_sal"] = (lo > 0) & (hi > 0) & (hi >= lo)
    return df

cases = [
    ("A. 默认翻页 60 页", "mohrss_2026W1.json"),
    ("B. 33城分层×2页", "mohrss_stratified.json"),
]
print("=" * 78)
print(f"{'策略':20s} {'条数':>6s} {'省份':>5s} {'城市':>5s} {'前3省占比':>10s} {'薪资中位':>9s}")
print("=" * 78)
for label, fn in cases:
    df = load(fn)
    if df is None:
        print(f"{label:20s} 文件不存在")
        continue
    df = prep(df)
    prov_cnt = df["prov"].value_counts()
    top3 = prov_cnt.head(3).sum() / len(df) * 100
    city_cnt = df["aab301"].astype(str).str[:4].nunique()
    med = df.loc[df.valid_sal, "sal_mid"].median()
    print(f"{label:20s} {len(df):>6d} {len(prov_cnt):>5d} {city_cnt:>5d} {top3:>9.1f}% {med:>9.0f}")

print("\n" + "=" * 78)
print("B 方案（分层）的省份分布明细：")
dfb = prep(load("mohrss_stratified.json"))
for k, v in dfb["prov"].value_counts().items():
    print(f"   {k:8s} {v:4d}  {'█' * int(v / 3)}")

print("\nB 方案薪资分布：")
vb = dfb[dfb.valid_sal]
print(f"   有效 {len(vb)}/{len(dfb)} = {100*len(vb)/len(dfb):.1f}%")
print(f"   P25={vb.sal_mid.quantile(.25):.0f} P50={vb.sal_mid.median():.0f} "
      f"P75={vb.sal_mid.quantile(.75):.0f} 均值={vb.sal_mid.mean():.0f}")
print(f"   偏度={vb.sal_mid.skew():.2f}")

print("\nB 方案各城市中位薪资（样本>=15）：")
g = vb.groupby(vb["aab301"].astype(str).str[:4]).agg(
    n=("sal_mid", "size"), med=("sal_mid", "median"))
CITY = {"1101":"北京","3101":"上海","4401":"广州","4403":"深圳","3301":"杭州","3201":"南京",
        "5101":"成都","4201":"武汉","6101":"西安","5001":"重庆","1201":"天津","3205":"苏州",
        "3302":"宁波","3401":"合肥","4301":"长沙","4101":"郑州","3702":"青岛","3701":"济南",
        "3501":"福州","3502":"厦门","2101":"沈阳","2102":"大连","2301":"哈尔滨","5301":"昆明",
        "2201":"长春","1301":"石家庄","1401":"太原","3601":"南昌","5201":"贵阳","4501":"南宁",
        "6201":"兰州","6501":"乌鲁木齐","1501":"呼和浩特","6401":"银川","6301":"西宁","4601":"海口"}
g["city"] = [CITY.get(i, i) for i in g.index]
g = g[g.n >= 15].sort_values("med", ascending=False)
print(g[["city", "n", "med"]].to_string(index=False))
