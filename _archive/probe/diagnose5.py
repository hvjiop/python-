# -*- coding: utf-8 -*-
"""国家线公告正文是否含可解析数值（图片还是文字）？"""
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

u = "https://yz.chsi.com.cn/kyzx/kydt/202403/20240312/2293269479.html"
r = s.get(u, timeout=25, verify=False); r.encoding = "utf-8"
sp = BeautifulSoup(r.text, "lxml")
# 正文容器
for cid in ("article", "content", "vsb_content", "article-content"):
    el = sp.find(id=cid) or sp.find(class_=cid)
    if el:
        log(f"容器 {cid} 长度 {len(el.get_text())}")
        log(el.get_text(" ", strip=True)[:800])
        log("--- 图片 ---")
        for img in el.find_all("img"):
            log("  img:", img.get("src"))
        break
else:
    log("未找到正文容器，尝试全页关键词")
    txt = sp.get_text(" ", strip=True)
    i = txt.find("哲学")
    log(txt[max(0, i-200):i+900] if i > 0 else txt[:800])
    log("--- 全页图片 ---")
    for img in sp.find_all("img")[:12]:
        log("  img:", img.get("src"))
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "d5.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(out))
print("[saved]")
