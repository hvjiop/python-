# -*- coding: utf-8 -*-
"""验证：实习僧能否补足『学历分布 + 技能标签』，以及多关键词切片能否凑够 1000 条。"""
import sys, os, re, json, time, collections
sys.stdout.reconfigure(encoding="utf-8")
import requests
requests.packages.urllib3.disable_warnings()
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
      "Accept-Language": "zh-CN,zh;q=0.9"}
s = requests.Session(); s.headers.update(UA)
out = []
def log(*a):
    line = " ".join(str(x) for x in a); out.append(line); print(line)

KWS = ["python", "数据分析", "算法", "前端", "后端", "产品经理", "运营", "测试", "设计", "财务"]
all_uuid, all_deg, all_city = set(), collections.Counter(), collections.Counter()
sal_pairs = []
t0 = time.time()
for kw in KWS:
    for page in (1, 2, 3):
        u = f"https://www.shixiseng.com/interns?keyword={kw}&page={page}"
        try:
            r = s.get(u, timeout=25, verify=False); r.encoding = "utf-8"
            m = re.search(r'window\.__NUXT__=(.*?);?\s*</script>', r.text, re.S)
            p = m.group(1) if m else ""
            uu = re.findall(r'uuid:"(inn_[a-z0-9]+)"', p)
            deg = re.findall(r'degree:("?[^,}"]*"?|\w+)', p)
            new = [x for x in uu if x not in all_uuid]
            all_uuid.update(uu)
            log(f"  kw={kw:8s} p{page} uuid={len(uu):2d} 新增={len(new):2d} 累计={len(all_uuid)}")
            if not uu:
                break
        except Exception as e:
            log(f"  kw={kw} p{page} FAIL {type(e).__name__}")
        time.sleep(0.5)
log(f"\n合计唯一实习 uuid = {len(all_uuid)}，耗时 {round(time.time()-t0,1)}s")

# 详情页字段完整率抽样
log("\n--- 详情页字段抽样（10 条）---")
sample = list(all_uuid)[:10]
ok_fields = collections.Counter()
for uid in sample:
    try:
        r = s.get(f"https://www.shixiseng.com/intern/{uid}", timeout=25, verify=False); r.encoding = "utf-8"
        from bs4 import BeautifulSoup
        sp = BeautifulSoup(r.text, "lxml")
        row = {}
        for cls in ("job_money", "job_position", "job_academic", "job_week", "job_time", "com-name", "job_detail"):
            el = sp.select_one("." + cls)
            row[cls] = el.get_text(" ", strip=True)[:40] if el else None
            if el: ok_fields[cls] += 1
        log(f"  {uid}: 薪资={row['job_money']} 城市={row['job_position']} 学历={row['job_academic']} 周期={row['job_week']}/{row['job_time']}")
    except Exception as e:
        log(f"  {uid} FAIL {type(e).__name__}")
    time.sleep(0.4)
log(f"\n详情页字段命中率（/10）：{dict(ok_fields)}")

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "diagnose2_result.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(out))
print("[saved]")
