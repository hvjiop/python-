# -*- coding: utf-8 -*-
import base64
import sqlite3
from pathlib import Path

import requests

H = {"User-Agent": "Mozilla/5.0"}
repo = "EvanYao826/china-university-admission"
path = "data/test.db"
r = requests.get(f"https://api.github.com/repos/{repo}/contents/{path}", headers=H, timeout=60)
print("status", r.status_code, len(r.content))
data = r.json()
out = Path("probe_test.db")
out.write_bytes(base64.b64decode(data["content"]))
print("saved", out.stat().st_size)

con = sqlite3.connect(out)
cur = con.cursor()
print(cur.execute("SELECT name, sql FROM sqlite_master WHERE type='table'").fetchall())
for (t,) in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
    n = cur.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
    print("TABLE", t, "rows", n)
    for row in cur.execute(f"SELECT * FROM {t} LIMIT 3").fetchall():
        print(row)
con.close()
