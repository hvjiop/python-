# -*- coding: utf-8 -*-
import re
import time
import requests

H = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}
seen = {}
for page in [1, 2, 3, 10, 20, 30, 50, 60, 80, 100]:
    try:
        r = requests.get(f"https://www.shixiseng.com/interns?page={page}&type=intern", headers=H, timeout=25)
        t = r.content.decode("utf-8", "replace")
        ids = re.findall(r"/intern/(inn_[a-z0-9]+)", t)
        uniq = list(dict.fromkeys(ids))
        print(f"page={page} status={r.status_code} bytes={len(r.content)} ids={len(ids)} uniq={len(uniq)} first={uniq[:2]}")
        for i in uniq:
            seen[i] = page
    except Exception as e:
        print(f"page={page} ERR {e!r}")
    time.sleep(1.0)
print("total unique sampled:", len(seen))
