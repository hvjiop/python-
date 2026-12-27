# -*- coding: utf-8 -*-
import json
import requests

H = {"User-Agent": "Mozilla/5.0"}
repos = ["danking211367/kaoyan-site", "Dear-jia/ai-for-unidata", "EvanYao826/china-university-admission"]
for repo in repos:
    print("=" * 100)
    print(repo)
    r = requests.get(f"https://api.github.com/repos/{repo}/git/trees/main?recursive=1", headers=H, timeout=30)
    print("status", r.status_code)
    if r.status_code != 200:
        print(r.text[:300])
        continue
    data = r.json()
    for item in data.get("tree", []):
        p = item["path"]
        if any(p.lower().endswith(ext) for ext in (".csv", ".json", ".sqlite", ".db", ".xlsx", ".md")):
            print(item["type"], item.get("size"), p)
