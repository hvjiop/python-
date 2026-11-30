# -*- coding: utf-8 -*-
"""定位 xData / 数据数组的构造处，判断历史国家线能否取到 5 年。"""
import sys, os, re
sys.stdout.reconfigure(encoding="utf-8")
import requests
requests.packages.urllib3.disable_warnings()
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"}
s = requests.Session(); s.headers.update(UA)
out = []
def log(*a):
    l = " ".join(str(x) for x in a); out.append(l); print(l)

r = s.get("https://yz.chsi.com.cn/kyzx/zt/lnfsx.shtml", timeout=25, verify=False); r.encoding = "utf-8"
h = r.text
i = h.find("xData")
log("xData idx:", i)
# 打印脚本区间
start = h.rfind("<script", 0, i)
end = h.find("</script>", i)
seg = h[start:end]
log("script len:", len(seg))
log(seg[:6000])

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "d8.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(out))
print("[saved]")
