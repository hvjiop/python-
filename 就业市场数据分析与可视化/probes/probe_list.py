# -*- coding: utf-8 -*-
import re
import requests
from bs4 import BeautifulSoup

H = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

# --- list page structure ---
r = requests.get("https://www.shixiseng.com/interns?page=1&type=intern", headers=H, timeout=25)
t = r.content.decode("utf-8", "replace")
soup = BeautifulSoup(t, "html.parser")
print("TITLE:", soup.title.get_text(strip=True) if soup.title else None)
# find all anchors to intern detail and print parent classes
anchors = soup.select('a[href*="/intern/inn_"]')
print("anchors:", len(anchors))
for a in anchors[:3]:
    print("----")
    print("CLASS:", a.get("class"), "HREF:", a.get("href"))
    print("TEXT:", a.get_text(" | ", strip=True)[:300])
    p = a
    for _ in range(3):
        p = p.parent
        if p is None:
            break
        print("PARENT:", p.name, p.get("class"))
    print("CARD HTML:", str(a.parent.parent)[:1500])
