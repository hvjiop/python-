# -*- coding: utf-8 -*-
import sys, os, re
sys.stdout.reconfigure(encoding="utf-8")
import requests
requests.packages.urllib3.disable_warnings()
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0.0.0 Safari/537.36"}
for u in [
    "https://assets.pyecharts.org/assets/echarts.min.js",
    "https://assets.pyecharts.org/assets/maps/china.js",
    "https://assets.pyecharts.org/assets/v5/echarts.min.js",
    "https://cdn.jsdelivr.net/npm/echarts@5.5.0/dist/echarts.min.js",
    "https://cdn.staticfile.org/echarts/5.5.0/echarts.min.js",
]:
    try:
        r = requests.get(u, headers=UA, timeout=15, verify=False, stream=True)
        ln = r.headers.get("Content-Length")
        print(f"{r.status_code} len={ln} {u}")
    except Exception as e:
        print(f"FAIL {type(e).__name__} {u}")

from pyecharts.charts import Page, Grid, Timeline
print("Page layouts:", [x for x in dir(Page) if "Layout" in x])
print("Grid ok", Grid, "Timeline ok", Timeline)
