# -*- coding: utf-8 -*-
"""确认研招网国家线能拿到几年、以及逐年公告页是否含完整表格。"""
import sys, os, re, json
sys.stdout.reconfigure(encoding="utf-8")
import requests
from bs4 import BeautifulSoup
requests.packages.urllib3.disable_warnings()
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
      "Accept-Language": "zh-CN,zh;q=0.9"}
s = requests.Session(); s.headers.update(UA)
out = []
def log(*a):
    l = " ".join(str(x) for x in a); out.append(l); print(l)

r = s.get("https://yz.chsi.com.cn/kyzx/zt/lnfsx.shtml", timeout=25, verify=False); r.encoding = "utf-8"
h = r.text
m = re.search(r"var\s+yearList\s*=\s*(\[.*?\]);", h, re.S)
log("yearList 原文：")
log(m.group(1)[:1200] if m else "NOT FOUND")

# 逐年抓公告，看表格
urls = re.findall(r"url:\s*'([^']+)'", m.group(1)) if m else []
log(f"\n共 {len(urls)} 个年度公告 URL")
for u in urls:
    try:
        rr = s.get(u, timeout=25, verify=False); rr.encoding = "utf-8"
        sp = BeautifulSoup(rr.text, "lxml")
        tbl = sp.find_all("table")
        rows = 0
        for t in tbl:
            rows += len(t.find_all("tr"))
        # 提取学科门类数值
        txt = sp.get_text(" ")
        has = re.search(r"哲学.{0,200}", txt)
        log(f"  {u.split('/')[-1][:28]:30s} st={rr.status_code} tables={len(tbl)} rows={rows} len={len(rr.text)}")
        if has and rows > 5:
            log(f"     样例：{has.group(0)[:150]}")
    except Exception as e:
        log(f"  FAIL {type(e).__name__} {u[:60]}")

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "d4.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(out))
print("[saved]")
