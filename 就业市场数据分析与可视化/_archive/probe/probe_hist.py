# -*- coding: utf-8 -*-
import sys, re, json, time
sys.stdout.reconfigure(encoding="utf-8")
import requests
from bs4 import BeautifulSoup
requests.packages.urllib3.disable_warnings()
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
      "Accept-Language": "zh-CN,zh;q=0.9"}
s = requests.Session(); s.headers.update(UA)

def get(u, **kw):
    r = s.get(u, timeout=25, verify=False, **kw)
    r.encoding = r.apparent_encoding if (r.encoding or "").lower() in ("iso-8859-1", "") else r.encoding
    return r

print("========== A. 研招网 近五年国家线 数据源 ==========")
r = get("https://yz.chsi.com.cn/kyzx/zt/lnfsx.shtml")
txt = r.text
# 找 vue data / json
for pat in [r"window\.__INITIAL_STATE__\s*=\s*(\{.*?\});", r"var\s+(\w+)\s*=\s*(\[\{.*?\}\])", r"data\s*:\s*(\[\{[^\]]*?year[^\]]*?\}\])"]:
    m = re.search(pat, txt, re.S)
    if m:
        print("  matched:", pat[:40], "->", str(m.group(0))[:300].replace("\n", " "))
# 找 axios/api
for u2 in sorted(set(re.findall(r'["\'](/[a-zA-Z0-9_\-/]*(?:api|json|fsx|score)[a-zA-Z0-9_\-/.]*)["\']', txt))):
    print("  api hint:", u2)

print("\n========== B. 人社部 事业单位公开招聘 ==========")
for u2 in ["http://job.mohrss.gov.cn/cjobs/sydw/list", "http://job.mohrss.gov.cn/cjobs/sydwzp/list",
           "http://job.mohrss.gov.cn/cjobs/jobfairinfo/zpdt"]:
    try:
        r2 = get(u2)
        print(f"  {r2.status_code} len={len(r2.content)} {u2}")
    except Exception as e:
        print(f"  FAIL {type(e).__name__} {u2}")
r3 = get("http://job.mohrss.gov.cn/")
for a in BeautifulSoup(r3.text, "lxml").select("a[href]"):
    t = a.get_text(strip=True)
    if "事业单位" in t or "高校毕业生" in t:
        print("  入口:", t[:20], a.get("href"))

print("\n========== C. 中公/华图 国考历年报名数据 ==========")
for u2 in ["http://www.offcn.com/gjgwy/2026/1014/00000.html",
           "https://www.huatu.com/guojia/", "http://www.offcn.com/gjgwy/"]:
    try:
        r2 = get(u2)
        soup = BeautifulSoup(r2.text, "lxml")
        hits = [t.get_text(" ", strip=True)[:80] for t in soup.find_all(["td", "p", "li"])
                if re.search(r"(报名|过审|招录|竞争比)\D{0,6}\d{3,}", t.get_text())]
        print(f"  {r2.status_code} {u2} 命中数据行={len(hits)}")
        for h in hits[:5]:
            print("     *", h)
    except Exception as e:
        print(f"  FAIL {type(e).__name__} {u2}")
