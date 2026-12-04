# -*- coding: utf-8 -*-
import io
import tarfile
from pathlib import Path

import requests

H = {"User-Agent": "Mozilla/5.0"}
url = "https://registry.npmjs.org/@ha7ch/kaogong-pro/-/kaogong-pro-0.9.3.tgz"
r = requests.get(url, headers=H, timeout=180)
print("status", r.status_code, "bytes", len(r.content))
out = Path("kaogong-pro.tgz")
out.write_bytes(r.content)
print("saved", out.stat().st_size)

with tarfile.open(fileobj=io.BytesIO(r.content), mode="r:gz") as tf:
    members = tf.getmembers()
    print("members", len(members))
    for m in members[:80]:
        print(m.size, m.name)
