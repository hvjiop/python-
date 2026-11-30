# -*- coding: utf-8 -*-
"""lnfsx 专题页究竟能解析出几个年度的总分？"""
import sys, os, re
sys.stdout.reconfigure(encoding="utf-8")
import requests
from bs4 import BeautifulSoup
requests.packages.urllib3.disable_warnings()
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"}
s = requests.Session(); s.headers.update(UA)
out = []
def log(*a):
    l = " ".join(str(x) for x in a); out.append(l); print(l)

r = s.get("https://yz.chsi.com.cn/kyzx/zt/lnfsx.shtml", timeout=25, verify=False); r.encoding = "utf-8"
h = r.text
log("总分渗透量:", re.findall(r"总分（(20\d{2})年）", h))
sp = BeautifulSoup(h, "lxml")
for i, t in enumerate(sp.find_all("table")):
    txt = t.get_text(" ", strip=True)
    if "总分" in txt or "学科门类" in txt:
        log(f"\n--- table{i} ---")
        for tr in t.find_all("tr"):
            cells = [c.get_text(" ", strip=True)[:16] for c in tr.find_all(["td", "th"])]
            if cells and any(cells):
                log("   ", cells[:9])

# 是否有 echarts series 数据（趋势图）
for sc in sp.find_all("script"):
    t = sc.get_text()
    if "series" in t and len(t) < 9000:
        log("\n--- script with series ---")
        log(t[:1500].replace("\n", " "))

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "d6.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(out))
print("[saved]")
