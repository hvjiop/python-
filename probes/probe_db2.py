# -*- coding: utf-8 -*-
import base64
import json
import sqlite3
from pathlib import Path

import requests

H = {"User-Agent": "Mozilla/5.0"}
repo = "EvanYao826/china-university-admission"
tree = requests.get(f"https://api.github.com/repos/{repo}/git/trees/main?recursive=1", headers=H, timeout=30).json()
sha = next(x["sha"] for x in tree["tree"] if x["path"] == "data/test.db")
print("sha", sha)
r = requests.get(f"https://api.github.com/repos/{repo}/git/blobs/{sha}", headers=H, timeout=90)
print("status", r.status_code, len(r.content))
data = r.json()
out = Path("probe_test.db")
out.write_bytes(base64.b64decode(data["content"]))
print("saved", out.stat().st_size)

con = sqlite3.connect(out)
cur = con.cursor()
for (t, sql) in cur.execute("SELECT name, sql FROM sqlite_master WHERE type='table'").fetchall():
    n = cur.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
    print("TABLE", t, "rows", n)
    print("SCHEMA", sql[:500])
    for row in cur.execute(f"SELECT * FROM {t} LIMIT 3").fetchall():
        print(row)
con.close()
