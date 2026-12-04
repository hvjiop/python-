# -*- coding: utf-8 -*-
import re
import requests

H = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}
u = "https://www.shixiseng.com/interns?page=1&type=intern"
r = requests.get(u, headers=H, timeout=25)
print("content-type:", r.headers.get("content-type"))
print("encoding:", r.encoding, r.apparent_encoding, "bytes:", len(r.content))
t = r.content.decode("utf-8", "replace")
print("chars:", len(t), "CJK-intern:", t.count("实习"), "nuxt:", t.count("__NUXT__"))
links = re.findall(r'href="([^"]*intern[^"]*)"', t)
print("links:", links[:20])
i = t.find("__NUXT__")
print("NUXT SNIPPET:", t[i:i + 800])
