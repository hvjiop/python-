# -*- coding: utf-8 -*-
import re
import requests
from bs4 import BeautifulSoup

H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"}
for u in ["https://www.huatu.com/z/gkbmrs/", "https://yn.huatu.com/zt/2020gjgwyksw/gkbmrs/"]:
    try:
        r = requests.get(u, headers=H, timeout=25)
        r.encoding = r.apparent_encoding
        print("=" * 100)
        print(u, r.status_code, len(r.text), r.encoding)
        soup = BeautifulSoup(r.text, "html.parser")
        print("TITLE", soup.title.get_text(strip=True) if soup.title else None)
        for ti, table in enumerate(soup.find_all("table")[:4]):
            print(f"--- table {ti} ---")
            for tr in table.find_all("tr")[:15]:
                cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                print(" | ".join(cells))
    except Exception as e:
        print("ERR", u, repr(e))
