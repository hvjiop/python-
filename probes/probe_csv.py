# -*- coding: utf-8 -*-
import base64
import json
import requests

H = {"User-Agent": "Mozilla/5.0"}
files = [
    ("Dear-jia/ai-for-unidata", "backend/src/main/resources/national-lines.csv"),
    ("Dear-jia/ai-for-unidata", "backend/src/main/resources/school-score-lines.csv"),
    ("Dear-jia/ai-for-unidata", "backend/src/main/resources/school-score-sources.csv"),
    ("danking211367/kaoyan-site", "data/scores.json"),
]
for repo, path in files:
    r = requests.get(f"https://api.github.com/repos/{repo}/contents/{path}", headers=H, timeout=30)
    print("=" * 100)
    print(repo, path, r.status_code)
    if r.status_code != 200:
        print(r.text[:300])
        continue
    data = r.json()
    content = base64.b64decode(data["content"]).decode("utf-8", "replace")
    print("size", len(content))
    print(content[:3000])
