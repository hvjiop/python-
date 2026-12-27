# -*- coding: utf-8 -*-
"""数据源可行性诊断：对中国公共招聘网做 1000 条真实采样，检验各分析指标是否可支撑。"""
import sys, os, re, json, time, collections
sys.stdout.reconfigure(encoding="utf-8")
import requests
from bs4 import BeautifulSoup

requests.packages.urllib3.disable_warnings()
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
      "Accept-Language": "zh-CN,zh;q=0.9"}
B = "http://job.mohrss.gov.cn/cjobs/jobinfolist/listJobinfolist"
s = requests.Session(); s.headers.update(UA)

rows, fails = [], 0
t0 = time.time()
for pno in range(1, 51):
    try:
        r = s.get(B, params={"pageNo": pno}, timeout=30, verify=False)
        r.encoding = "utf-8"
        soup = BeautifulSoup(r.text, "lxml")
        h = soup.find(id="findjoblist")
        if h and h.get("value"):
            rows.extend(json.loads(h["value"]))
        else:
            fails += 1
    except Exception as e:
        fails += 1
    time.sleep(0.25)
elapsed = round(time.time() - t0, 1)

out = []
def log(*a):
    line = " ".join(str(x) for x in a)
    out.append(line)
    print(line)

log("=" * 70)
log(f"采样完成：{len(rows)} 条，失败页 {fails}，耗时 {elapsed}s")
log("=" * 70)

# ---------- 1. 唯一性 ----------
uniq = len({x.get("acb200") for x in rows})
log(f"\n[1] 主键去重：唯一 acb200 = {uniq} / {len(rows)}  → 重复率 {100*(1-uniq/len(rows)):.1f}%")

# ---------- 2. 地区集中度 ----------
prov = collections.Counter(x.get("acb202") for x in rows)
city = collections.Counter(x.get("area_") for x in rows)
log(f"\n[2] 省份分布（共 {len(prov)} 个）：")
for k, v in prov.most_common(8):
    log(f"     {str(k)[:20]:22s} {v:4d}  {100*v/len(rows):5.1f}%")
top3 = sum(v for _, v in prov.most_common(3))
log(f"     前3省集中度 = {100*top3/len(rows):.1f}%  → {'严重聚集，不能当随机样本' if top3/len(rows)>0.6 else '较分散，可近似全国'}")

log(f"\n     城市分布（共 {len(city)} 个）TOP8：")
for k, v in city.most_common(8):
    log(f"     {str(k)[:20]:22s} {v:4d}  {100*v/len(rows):5.1f}%")

# ---------- 3. 时间分布 ----------
month = collections.Counter((x.get("s_aae395") or "")[:7] for x in rows)
day = collections.Counter((x.get("s_aae395") or "")[:10] for x in rows)
log(f"\n[3] 发布月份分布（共 {len(month)} 个月）：")
for k, v in sorted(month.items(), reverse=True)[:10]:
    log(f"     {k:10s} {v:4d}")
log(f"     发布日跨度：{min(day) if day else 'NA'} ~ {max(day) if day else 'NA'}（{len(day)} 个不同日期）")

# ---------- 4. 薪资 ----------
both = [(x["acb241"], x["acb242"]) for x in rows if x.get("acb241") and x.get("acb242")]
mids = sorted((a + b) / 2 for a, b in both)
def pct(q): return mids[int(len(mids) * q)] if mids else 0
log(f"\n[4] 薪资字段：双端齐全 {len(both)}/{len(rows)} = {100*len(both)/len(rows):.1f}%")
if mids:
    log(f"     月薪区间中值分位：P10={pct(.1):.0f} P25={pct(.25):.0f} P50={pct(.5):.0f} P75={pct(.75):.0f} P90={pct(.9):.0f} max={mids[-1]:.0f}")
    weird = sum(1 for a, b in both if b < a or a < 500 or b > 200000)
    log(f"     逻辑异常（下>上 / <500 / >200000）：{weird} 条 = {100*weird/len(both):.1f}%（清洗靶子）")

# ---------- 5. 学历 / 经验 ----------
edu = collections.Counter(str(x.get("acb228")) for x in rows)
exp = collections.Counter(str(x.get("acb239")) for x in rows)
log(f"\n[5] 学历码 acb228：{dict(edu.most_common(6))}")
log(f"     经验码 acb239：{dict(exp.most_common(6))}")
log(f"     → 学历字段若 90%+ 是同一码值，则『学历-薪资相关性』在该源上不可做")

# ---------- 6. 技能词 ----------
SKILLS = ["python", "java", "sql", "excel", "ai", "大模型", "人工智能", "机器学习", "深度学习",
          "数据分析", "算法", "linux", "c++", "javascript", "vue", "react", "docker", "运维",
          "销售", "会计", "护理", "教师", "电工", "焊工"]
desc_len = []
hit = collections.Counter()
for x in rows:
    d = str(x.get("acb22a") or "")
    desc_len.append(len(d))
    txt = " ".join(str(x.get(k) or "") for k in ("aca112", "aca111_", "acb22a")).lower()
    for sk in SKILLS:
        if sk in txt:
            hit[sk] += 1
desc_len.sort()
log(f"\n[6] 职位描述 acb22a：非空 {sum(1 for l in desc_len if l)}/{len(rows)}，长度中位 {desc_len[len(desc_len)//2]} 字符，max {desc_len[-1]}")
log(f"     技能词命中（可直接做词云/趋势）：")
for k, v in hit.most_common(12):
    log(f"       {k:12s} {v:4d}  {100*v/len(rows):5.1f}%")

# ---------- 7. 招聘人数 / 字段完整率 ----------
num = sum(1 for x in rows if (x.get("acb222") or 0) > 0 or (x.get("acb21e") or 0) > 0)
log(f"\n[7] 招聘人数字段有值：{num}/{len(rows)} = {100*num/len(rows):.1f}%")
log(f"     字段总数：{len(rows[0]) if rows else 0} 个（任务书要求 ≥6，实际远超）")

# ---------- 8. 行业分布（可做第二维度） ----------
ind = collections.Counter(str(x.get("aac011")) for x in rows)
log(f"\n[8] 行业码 aac011 TOP8：{dict(ind.most_common(8))}")

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "diagnose_result.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(out))
print("\n[saved] diagnose_result.txt")
