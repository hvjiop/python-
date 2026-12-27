# -*- coding: utf-8 -*-
"""提取 lnfsx 页面 echarts 趋势图内嵌的多年数据。"""
import sys, os, re, json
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
# 找 xAxis data / series data
for kw in ["xAxis", "series", "legend"]:
    idx = h.find(kw)
    log(f"kw={kw} idx={idx}")
for m in re.finditer(r"xAxis\s*:\s*\{[^}]{0,400}\}", h):
    log("xAxis:", m.group(0)[:300].replace("\n", " "))
for m in re.finditer(r"name\s*:\s*'([^']{2,20})'", h):
    pass
# 抓所有年份数字序列
yrs = re.findall(r"'(20\d{2})'", h)
log("引号年份:", sorted(set(yrs)))
# 找 data: [ ... ] 里长度 5 的数组
for m in re.finditer(r"data\s*:\s*\[([\d\.,\s]{10,200})\]", h):
    arr = [x.strip() for x in m.group(1).split(",") if x.strip()]
    if len(arr) >= 4:
        log(f"data数组(len={len(arr)}):", arr[:12])
# 直接看 trending 相关 script 全文（较短的）
for sc in BeautifulSoup(h, "lxml").find_all("script"):
    t = sc.get_text()
    if "echarts" in t.lower() and 200 < len(t) < 12000:
        log("\n--- echarts script (len=%d) ---" % len(t))
        log(t[:2500].replace("\n", " "))

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "d7.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(out))
print("[saved]")
