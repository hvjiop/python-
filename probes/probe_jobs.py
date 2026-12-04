# -*- coding: utf-8 -*-
import html as htmlmod
import re
import requests

exec(open("probe_nuxt.py", encoding="utf-8").read().split("if __name__")[0])

H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"}


def clean(s):
    if not isinstance(s, str):
        return s
    s = htmlmod.unescape(s)
    return "".join(ch for ch in s if not (0xE000 <= ord(ch) <= 0xF8FF))


html = requests.get("https://www.shixiseng.com/interns?page=1&type=intern", headers=H, timeout=25).content.decode("utf-8", "replace")
jobs, env = parse_page(html)
for j in jobs:
    print("|".join(str(clean(j.get(k))) for k in ["name", "cname", "city", "degree", "industry", "skill", "refresh", "maxsalary", "minsalary", "day", "month_num", "scale"]))
