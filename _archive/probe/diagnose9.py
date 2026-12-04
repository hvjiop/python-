# -*- coding: utf-8 -*-
"""抓 tyhxList / ddhxList 数据结构，确认 5 年趋势是否齐备。"""
import sys, os, re, json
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
for var in ("yearList", "tyhxList", "ddhxList", "zgzcList", "zhxList", "descList"):
    m = re.search(r"var\s+%s\s*=\s*(\[.*?\]);" % var, h, re.S)
    if not m:
        # 可能跨脚本，用非贪婪到 ;\s*\n
        m = re.search(r"var\s+%s\s*=\s*(\[[\s\S]*?\])\s*;" % var, h)
    log(f"\n===== {var} =====")
    if m:
        body = m.group(1)
        log(f"  len={len(body)}")
        log("  head:", body[:900].replace("\n", " ").replace("  ", " "))
    else:
        log("  NOT FOUND")

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "d9.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(out))
print("[saved]")
