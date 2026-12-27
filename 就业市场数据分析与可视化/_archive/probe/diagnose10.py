# -*- coding: utf-8 -*-
"""验证 34 所自划线院校分数线页是否可解析（= 用户要的『考研院校分数线趋势』）。"""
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

urls = [
    ("北京大学", "https://yz.chsi.com.cn/kyzx/fsfsx34/202403/20240313/2293269553.html"),
    ("北京大学25", "https://yz.chsi.com.cn/kyzx/fsfsx34/202503/20250312/2293356009.html"),
]
for name, u in urls:
    try:
        r = s.get(u, timeout=25, verify=False); r.encoding = "utf-8"
        sp = BeautifulSoup(r.text, "lxml")
        tbs = sp.find_all("table")
        log(f"\n[{name}] st={r.status_code} len={len(r.text)} tables={len(tbs)}")
        for i, t in enumerate(tbs[:3]):
            trs = t.find_all("tr")
            log(f"   table{i} rows={len(trs)}")
            for tr in trs[:5]:
                cells = [c.get_text(" ", strip=True)[:20] for c in tr.find_all(["td", "th"])]
                if cells: log("      ", cells[:7])
        txt = sp.get_text(" ", strip=True)
        i2 = txt.find("哲学")
        if i2 > 0 and not tbs:
            log("   文本片段:", txt[max(0, i2-100):i2+300])
    except Exception as e:
        log(f"[{name}] FAIL {type(e).__name__}")

# 国考历年数据
log("\n" + "=" * 66)
log("国考历年 招录/报名 数据页")
for u in ["https://www.huatu.com/guojia/kaoshi/", "http://www.offcn.com/gjgwy/kaoshi/",
          "https://www.huatu.com/zt/gkbmrs/", "http://www.offcn.com/zt/gjgwybmrs/"]:
    try:
        r = s.get(u, timeout=20, verify=False); r.encoding = "utf-8"
        sp = BeautifulSoup(r.text, "lxml")
        rows = []
        for t in sp.find_all("table"):
            for tr in t.find_all("tr"):
                cells = [c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]
                if len(cells) >= 3 and re.search(r"20\d{2}", " ".join(cells)):
                    rows.append(cells[:6])
        log(f"   {r.status_code} {u} 表格数据行={len(rows)}")
        for rr in rows[:6]: log("      ", rr)
    except Exception as e:
        log(f"   FAIL {type(e).__name__} {u}")

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "d10.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(out))
print("[saved]")
