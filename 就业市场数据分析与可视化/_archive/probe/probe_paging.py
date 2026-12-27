# -*- coding: utf-8 -*-
import sys, os, re, json, time
sys.stdout.reconfigure(encoding="utf-8")
import requests
from bs4 import BeautifulSoup
requests.packages.urllib3.disable_warnings()
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"}
s = requests.Session(); s.headers.update(UA)
B = "http://job.mohrss.gov.cn/cjobs/jobinfolist/listJobinfolist"

def page(pno, **kw):
    t0 = time.time()
    r = s.get(B, params={"pageNo": pno, **kw}, timeout=30, verify=False)
    r.encoding = "utf-8"
    soup = BeautifulSoup(r.text, "lxml")
    h = soup.find(id="findjoblist")
    d = json.loads(h["value"]) if h and h.get("value") else []
    return d, round(time.time() - t0, 2), r.status_code

# 深翻页
for pno in (100, 1000, 3000, 6000):
    d, el, st = page(pno)
    print(f"pageNo={pno:5d} n={len(d):2d} {el}s st={st} firstId={d[0]['acb200'] if d else None}")

# 采集速率估算：连续 5 页
t0 = time.time(); tot = 0
for pno in range(1, 6):
    d, el, st = page(pno); tot += len(d)
print(f"5 pages total={tot} elapsed={round(time.time()-t0,2)}s  => 1000条约需 {round((1000/tot)*(time.time()-t0),1)}s")
