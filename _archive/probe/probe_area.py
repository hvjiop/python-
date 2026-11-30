# -*- coding: utf-8 -*-
"""关键验证：AREA 参数能否按城市筛选采集，从而修正 79.6% 湖北的采样偏差。"""
import sys, json, time
sys.stdout.reconfigure(encoding="utf-8")
import requests
from bs4 import BeautifulSoup
requests.packages.urllib3.disable_warnings()
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"}
s = requests.Session(); s.headers.update(UA)
B = "http://job.mohrss.gov.cn/cjobs/jobinfolist/listJobinfolist"

def stat(params):
    r = s.get(B, params=params, timeout=30, verify=False); r.encoding = "utf-8"
    soup = BeautifulSoup(r.text, "lxml")
    tc = soup.find(id="totalcount")
    h = soup.find(id="findjoblist")
    n = 0; sample = []
    if h and h.get("value"):
        d = json.loads(h["value"]); n = len(d)
        sample = [(x.get("area_"), x.get("acb202"), x.get("acb241"), x.get("acb242")) for x in d[:2]]
    return (tc.get("value") if tc else None), n, sample

# 主要城市行政编码（地级市）
CITIES = {
    "北京": "110100", "上海": "310100", "广州": "440100", "深圳": "440300",
    "杭州": "330100", "南京": "320100", "成都": "510100", "武汉": "420100",
    "西安": "610100", "重庆": "500100", "天津": "120100", "苏州": "320500",
    "宁波": "330200", "合肥": "340100", "长沙": "430100", "郑州": "410100",
    "青岛": "370200", "济南": "370100", "福州": "350100", "厦门": "350200",
    "沈阳": "210100", "大连": "210200", "哈尔滨": "230100", "昆明": "530100",
}
print("=" * 74)
print(f"{'城市':6s} {'编码':8s} {'岗位总数':>10s} {'本页':>4s}  样例(地区/区县/薪资)")
print("=" * 74)
total = 0
for name, code in CITIES.items():
    try:
        tc, n, smp = stat({"pageNo": 1, "AREA": code})
        tc_int = int(tc) if tc and tc.isdigit() else 0
        total += tc_int
        s0 = str(smp[0]) if smp else ""
        print(f"{name:6s} {code:8s} {tc_int:>10d} {n:>4d}  {s0[:56]}")
    except Exception as e:
        print(f"{name:6s} {code:8s} FAIL {type(e).__name__}")
    time.sleep(0.4)

print("=" * 74)
print(f"24 城合计岗位数 = {total}（全站 125863）")
