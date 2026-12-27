# -*- coding: utf-8 -*-
"""专项核查两个致命问题：
   A. AREA 筛选返回的记录为什么地区对不上？（是工作地 vs 单位地址两个字段？）
   B. 薪资 acb242=0 的情况有多少？（会影响均值与相关性）
"""
import sys, os, json, collections
sys.stdout.reconfigure(encoding="utf-8")
import requests
from bs4 import BeautifulSoup
import pandas as pd
requests.packages.urllib3.disable_warnings()

ROOT = r"D:\下载\桌面\大二课程\python大作业1"

# ---------- B. 薪资 0 上限 ----------
df = pd.read_json(os.path.join(ROOT, "data", "raw", "mohrss_2026W1.json"), encoding="utf-8")
lo = pd.to_numeric(df["acb241"], errors="coerce")
hi = pd.to_numeric(df["acb242"], errors="coerce")
print("=" * 70)
print("[B] 薪资字段深度核查（主源 1200 条真实数据）")
print(f"  acb241 为 0 或空: {(lo.fillna(0) == 0).sum()} 条")
print(f"  acb242 为 0 或空: {(hi.fillna(0) == 0).sum()} 条")
print(f"  两者都 0: {((lo.fillna(0)==0)&(hi.fillna(0)==0)).sum()} 条")
print(f"  acb242 > 0 但 acb241 == 0: {((hi.fillna(0)>0)&(lo.fillna(0)==0)).sum()} 条")
print(f"  acb241 > 0 但 acb242 == 0: {((lo.fillna(0)>0)&(hi.fillna(0)==0)).sum()} 条")

valid = (lo.fillna(0) > 0) & (hi.fillna(0) > 0)
print(f"\n  → 双端均 >0（真正可用）: {valid.sum()}/{len(df)} = {100*valid.mean():.1f}%")
if valid.sum():
    mid = (lo[valid] + hi[valid]) / 2
    print(f"     清洗后中位月薪 = {mid.median():.0f}，均值 = {mid.mean():.0f}")
    bad = (hi[valid] < lo[valid]).sum()
    print(f"     上下限倒挂: {bad} 条")
    wide = ((hi[valid] / lo[valid]) > 10).sum()
    print(f"     上限/下限 > 10 倍（跨度异常）: {wide} 条")

# 未清洗 vs 清洗后 对比
mid_all = (lo.fillna(0) + hi.fillna(0)) / 2
print(f"\n  未清洗（含0）中位 = {mid_all.median():.0f}  ← 会被 0 拉低")
print(f"  清洗（双端>0）中位 = {(lo[valid]+hi[valid]).div(2).median():.0f}  ← 真实水平")
print(f"  → 差异 = {mid_all.median() - (lo[valid]+hi[valid]).div(2).median():.0f} 元/月，"
      f"这就是任务书要的『清洗理由』")

# ---------- A. AREA 语义 ----------
print("\n" + "=" * 70)
print("[A] AREA 筛选语义核查：返回记录的地区字段")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"}
s = requests.Session(); s.headers.update(UA)
B = "http://job.mohrss.gov.cn/cjobs/jobinfolist/listJobinfolist"

for name, code in [("北京", "110100"), ("西安", "610100")]:
    r = s.get(B, params={"pageNo": 1, "AREA": code}, timeout=30, verify=False)
    r.encoding = "utf-8"
    soup = BeautifulSoup(r.text, "lxml")
    d = json.loads(soup.find(id="findjoblist")["value"])
    print(f"\n  --- AREA={code} ({name}) 返回 {len(d)} 条 ---")
    c1 = collections.Counter(str(x.get("area")) for x in d)
    c2 = collections.Counter(str(x.get("aab301")) for x in d)
    c3 = collections.Counter(str(x.get("area_")) for x in d)
    print(f"    area 字段分布:    {dict(c1)}")
    print(f"    aab301 字段分布:  {dict(c2)}")
    print(f"    area_ 字段分布:   {dict(c3)}")
    x = d[0]
    print(f"    样例: aab301={x.get('aab301')} aab302={x.get('aab302')} area={x.get('area')} "
          f"area_={x.get('area_')} acb202={str(x.get('acb202'))[:30]}")
