# -*- coding: utf-8 -*-
import requests
from bs4 import BeautifulSoup

H = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}
r = requests.get("https://www.shixiseng.com/interns?page=1&type=intern", headers=H, timeout=25)
soup = BeautifulSoup(r.content.decode("utf-8", "replace"), "html.parser")
card = soup.select_one("div.intern-detail")
print(card.prettify()[:6000])
