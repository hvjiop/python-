# -*- coding: utf-8 -*-
import re
import requests
from bs4 import BeautifulSoup

H = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}
u = "https://www.shixiseng.com/intern/inn_kfieyyrrvtpd?pcm=pc_SearchList"
r = requests.get(u, headers=H, timeout=25)
print("STATUS", r.status_code, len(r.content), r.url)
t = r.content.decode("utf-8", "replace")
print("LEN", len(t), "login?", "登录" in t, "verify?", "验证" in t)
soup = BeautifulSoup(t, "html.parser")
print("TITLE:", soup.title.get_text(strip=True) if soup.title else None)
for s in soup(["script", "style"]):
    if s.string and len(s.string) > 200:
        pass
# print visible text first 2500 chars
text = soup.get_text("\n", strip=True)
print(text[:3000])
print("---- JSON-LD ----")
for sc in soup.find_all("script", type="application/ld+json"):
    print(sc.string[:1000])
