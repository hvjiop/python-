# -*- coding: utf-8 -*-
"""历史维度可行性专项：考研/考公的时间序列究竟能不能爬到。"""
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

# ---- 1. 研招网国家线专题：挖 vue 数据 / 接口 ----
log("=" * 66)
log("[1] 研招网近五年国家线 lnfsx.shtml")
r = s.get("https://yz.chsi.com.cn/kyzx/zt/lnfsx.shtml", timeout=25, verify=False)
r.encoding = "utf-8"
h = r.text
log(f"    status={r.status_code} len={len(h)}")
# 年份列表
years = sorted(set(re.findall(r'"year"\s*:\s*"?(\d{4})"?', h)) | set(re.findall(r"(\d{4})年", h)))
log(f"    页面出现的年份：{years}")
# js 变量
for pat in [r"var\s+(\w+)\s*=\s*(\[\s*\{[^;]{50,4000}?\}\s*\])",
            r"(\w+)\s*:\s*(\[\s*\{[^;]{50,2000}?\}\s*\])"]:
    for m in re.finditer(pat, h, re.S):
        seg = m.group(0)
        if "year" in seg and len(seg) < 6000:
            log(f"    疑似数据变量 {m.group(1)}: {seg[:260].replace(chr(10),' ')}")
            break
# 有没有 api
apis = sorted(set(re.findall(r'["\'](/[a-zA-Z0-9_\-/\.]*(?:api|fsx|score|lnfs)[a-zA-Z0-9_\-/\.]*)["\']', h)))
log(f"    api 线索：{apis[:6]}")

# ---- 2. 研招网 国家线新闻列表（逐年公告） ----
log("\n" + "=" * 66)
log("[2] 研招网 分数线资讯列表 /kyzx/kydt/ 与 /kyzx/zcdh/ 中的国家线公告")
for u in ["https://yz.chsi.com.cn/kyzx/kydt/", "https://yz.chsi.com.cn/kyzx/jybzc/"]:
    try:
        rr = s.get(u, timeout=25, verify=False); rr.encoding = "utf-8"
        sp = BeautifulSoup(rr.text, "lxml")
        hits = [(a.get_text(strip=True)[:44], a.get("href")) for a in sp.select("a[href]")
                if re.search(r"(国家线|分数线|复试基本要求)", a.get_text())]
        log(f"    {u} -> {rr.status_code} 命中 {len(hits)}")
        for t, hh in hits[:6]:
            log(f"       {t}  {hh}")
    except Exception as e:
        log(f"    FAIL {type(e).__name__} {u}")

# ---- 3. 中国教育在线考研：国家线汇总（多年度） ----
log("\n" + "=" * 66)
log("[3] 中国教育在线 考研国家线专题")
for u in ["https://kaoyan.eol.cn/html/ky/2024gjx/", "https://kaoyan.eol.cn/nnews/",
          "https://www.eol.cn/e_ky/zt/2023fsx/"]:
    try:
        rr = s.get(u, timeout=20, verify=False); rr.encoding = "utf-8"
        log(f"    {rr.status_code} len={len(rr.text):7d} {u}")
    except Exception as e:
        log(f"    FAIL {type(e).__name__} {u}")

# ---- 4. 国考历年数据：招录人数 / 报名人数 ----
log("\n" + "=" * 66)
log("[4] 国考历年数据（招录/报名/竞争比）")
for u in ["https://www.huatu.com/guojia/", "http://www.offcn.com/gjgwy/",
          "http://www.scs.gov.cn/"]:
    try:
        rr = s.get(u, timeout=20, verify=False); rr.encoding = "utf-8"
        sp = BeautifulSoup(rr.text, "lxml")
        txt = sp.get_text(" ", strip=True)
        pats = re.findall(r"(20\d{2})\s*年?国考[^。；]{0,40}?(\d[\d,\.]{2,})\s*(?:人|万)", txt)
        log(f"    {rr.status_code} {u}")
        if pats:
            for p in pats[:8]:
                log(f"       年份/数值: {p}")
    except Exception as e:
        log(f"    FAIL {type(e).__name__} {u}")

# ---- 5. Wayback（历史快照）复测 ----
log("\n" + "=" * 66)
log("[5] Wayback Machine 复测（决定能否拿招聘网站历史快照）")
for u in ["https://web.archive.org/", "http://web.archive.org/cdx/search/cdx?url=zhipin.com&output=json&limit=3"]:
    try:
        rr = s.get(u, timeout=12, verify=False)
        log(f"    {rr.status_code} len={len(rr.content)} {u}")
    except Exception as e:
        log(f"    FAIL {type(e).__name__}: {str(e)[:70]}")

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "diagnose3_result.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(out))
print("[saved]")
