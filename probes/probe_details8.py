# -*- coding: utf-8 -*-
import html as htmlmod
import random
import re
import time

import requests
from bs4 import BeautifulSoup

exec(open("probe_nuxt.py", encoding="utf-8").read().split("if __name__")[0])

H = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}


def clean(s):
    if not isinstance(s, str):
        return s
    s = htmlmod.unescape(s)
    return "".join(ch for ch in s if not (0xE000 <= ord(ch) <= 0xF8FF)).strip()


def txt(node):
    return clean(node.get_text(" ", strip=True)) if node else ""


html = requests.get("https://www.shixiseng.com/interns?page=1&type=intern", headers=H, timeout=25).content.decode("utf-8", "replace")
jobs, _ = parse_page(html)
for job in jobs[:8]:
    u = f"https://www.shixiseng.com/intern/{job['uuid']}"
    t0 = time.time()
    r = requests.get(u, headers=H, timeout=25)
    soup = BeautifulSoup(r.content.decode("utf-8", "replace"), "html.parser")
    name = txt(soup.select_one(".new_job_name"))
    money = txt(soup.select_one(".job_money"))
    pos = txt(soup.select_one(".job_position"))
    acad = txt(soup.select_one(".job_academic"))
    date = txt(soup.select_one(".job_date .cutom_font")) or txt(soup.select_one(".job_date"))
    week = txt(soup.select_one(".job_week"))
    duration = txt(soup.select_one(".job_time"))
    company = txt(soup.select_one(".com-name"))
    descs = [txt(x) for x in soup.select(".con-job")]
    desc = max(descs, key=len) if descs else ""
    print("=" * 100)
    print(f"{r.status_code} {len(r.content)} {time.time()-t0:.2f}s | list={clean(job['name'])}")
    print(f"name={name!r} company={company!r} salary={money!r} city={pos!r} edu={acad!r}")
    print(f"date={date!r} week={week!r} dur={duration!r} industry={clean(job['industry'])!r}")
    print(f"desc={desc[:250]!r}")
    time.sleep(random.uniform(1.0, 1.6))
