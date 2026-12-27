# -*- coding: utf-8 -*-
"""核对已落盘真实数据的实际数字，确保文档与事实一致。"""
import sys, json, os, collections
sys.stdout.reconfigure(encoding="utf-8")

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)

for name in ["mohrss_2026W1.json", "mohrss_stratified.json", "shixiseng_2026W1.json"]:
    p = os.path.join(BASE, "data", "raw", name)
    if not os.path.exists(p):
        print(f"[缺失] {name}")
        continue
    d = load(p)
    if isinstance(d, dict):
        print(f"\n=== {name} === 顶层 keys: {list(d.keys())[:10]}")
        for k, v in d.items():
            if isinstance(v, list):
                print(f"   {k}: list len={len(v)}")
                if v and isinstance(v[0], dict):
                    print(f"      字段数={len(v[0])}, 前5字段={list(v[0].keys())[:5]}")
            else:
                print(f"   {k}: {str(v)[:80]}")
        d = d.get("records") or d.get("data") or []
    if isinstance(d, list):
        print(f"\n=== {name} === 记录数={len(d)}")
        if d and isinstance(d[0], dict):
            print(f"   字段数={len(d[0])}")
            print(f"   字段名={sorted(d[0].keys())}")
