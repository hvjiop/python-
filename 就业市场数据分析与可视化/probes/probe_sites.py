# -*- coding: utf-8 -*-
import requests
H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"}
urls = [
    "https://www.scs.gov.cn/",
    "http://www.scs.gov.cn/",
    "https://www.offcn.com/",
    "https://www.huatu.com/",
    "https://yz.chsi.com.cn/",
    "https://www.chsi.com.cn/",
    "https://raw.githubusercontent.com/",
    "https://gitee.com/",
    "https://www.zhihu.com/",
    "https://www.eol.cn/",
]
for u in urls:
    try:
        r = requests.get(u, headers=H, timeout=20, allow_redirects=True)
        print(f"{u} => {r.status_code} {len(r.content)} {r.url} ct={r.headers.get('content-type','')[:40]}")
    except Exception as e:
        print(f"{u} => ERR {type(e).__name__}: {str(e)[:100]}")
