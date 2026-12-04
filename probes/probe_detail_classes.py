# -*- coding: utf-8 -*-
import re
import requests
from bs4 import BeautifulSoup

H = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}
r = requests.get("https://www.shixiseng.com/intern/inn_kfieyyrrvtpd?pcm=pc_SearchList", headers=H, timeout=25)
soup = BeautifulSoup(r.content.decode("utf-8", "replace"), "html.parser")
# print tags with class and short text, only within main content
for tag in soup.find_all(["div", "span", "p", "h1", "h2", "h3", "a", "li"]):
    cls = " ".join(tag.get("class", []))
    txt = tag.get_text(" ", strip=True)
    if txt and len(txt) < 120 and cls:
        print(f"{tag.name:4s} | {cls:55s} | {txt}")
