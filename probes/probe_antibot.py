# -*- coding: utf-8 -*-
import requests
import time

H = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}
urls = [
    "https://www.shixiseng.com/robots.txt",
    "https://www.lagou.com/robots.txt",
    "https://www.lagou.com/wn/jobs?kd=Python&city=%E5%8C%97%E4%BA%AC",
    "https://www.v2ex.com/go/jobs",
    "https://www.v2ex.com/api/topics/show.json?node_name=jobs",
    "https://github.com/topics/jobs",
]
for u in urls:
    t0 = time.time()
    try:
        r = requests.get(u, headers=H, timeout=20, allow_redirects=True)
        text = r.content.decode("utf-8", "replace")
        marks = {k: (k in text) for k in ("aliyun_waf", "renderData", "验证", "登录", "__NUXT__", "job_list")}
        print(f"{u}\n  status={r.status_code} bytes={len(r.content)} time={time.time()-t0:.2f}s url={r.url}\n  markers={marks}\n  head={text[:180]!r}")
    except Exception as e:
        print(f"{u}\n  ERR {type(e).__name__}: {str(e)[:180]} time={time.time()-t0:.2f}s")
    time.sleep(1.0)
