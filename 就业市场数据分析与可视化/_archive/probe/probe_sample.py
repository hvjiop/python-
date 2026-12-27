# -*- coding: utf-8 -*-
import sys, os, re, json, time, collections
sys.stdout.reconfigure(encoding="utf-8")
import requests
from bs4 import BeautifulSoup
requests.packages.urllib3.disable_warnings()

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
      "Accept-Language": "zh-CN,zh;q=0.9"}
s = requests.Session(); s.headers.update(UA)
B = "http://job.mohrss.gov.cn/cjobs/jobinfolist/listJobinfolist"

rows = []
for pno in range(1, 11):
    r = s.get(B, params={"pageNo": pno}, timeout=30, verify=False)
    r.encoding = "utf-8"
    soup = BeautifulSoup(r.text, "lxml")
    h = soup.find(id="findjoblist")
    if h and h.get("value"):
        rows.extend(json.loads(h["value"]))
    time.sleep(0.3)

print("采样条数:", len(rows))

# 1) 发布日期分布
pub = collections.Counter((x.get("s_aae395") or "")[:7] for x in rows)
print("发布时间(月)分布:", dict(sorted(pub.items())))

# 2) 薪资完整性
has_sal = sum(1 for x in rows if x.get("acb241") and x.get("acb242"))
print("薪资双端齐全: %d/%d = %.1f%%" % (has_sal, len(rows), 100*has_sal/len(rows)))
sal_vals = [(x["acb241"], x["acb242"]) for x in rows if x.get("acb241") and x.get("acb242")]
if sal_vals:
    mids = [(a+b)/2 for a, b in sal_vals]
    mids.sort()
    print("月薪中位(区间中值): %d  均值: %d  min=%d max=%d" % (mids[len(mids)//2], sum(mids)/len(mids), mids[0], mids[-1]))

# 3) 城市/省份分布
print("省份TOP8:", collections.Counter(x.get("acb202") for x in rows).most_common(8))
print("城市TOP8:", collections.Counter(x.get("area_") for x in rows).most_common(8))

# 4) 技能词命中率（用正则扫职位名+描述）
desc_key = "acb22a"   # 该字段实为职位描述正文
SKILLS = ["python","java","sql","excel","ai","人工智能","大模型","机器学习","深度学习",
          "数据分析","算法","linux","c++","javascript","vue","react","docker","kubernetes"]
cnt = collections.Counter()
for x in rows:
    txt = " ".join(str(x.get(k) or "") for k in ("aca112", "aca111_", desc_key)).lower()
    for sk in SKILLS:
        if sk.lower() in txt:
            cnt[sk] += 1
print("技能命中条数TOP10:", cnt.most_common(10))
print("描述字段非空率: %.1f%%" % (100*sum(1 for x in rows if (x.get(desc_key) or "").strip())/len(rows)))

# 5) 学历/经验可用性
print("acb228(学历)分布:", collections.Counter(str(x.get("acb228")) for x in rows).most_common(6))
print("acb239(经验)分布:", collections.Counter(str(x.get("acb239")) for x in rows).most_common(6))
print("acb240(?)分布:", collections.Counter(str(x.get("acb240")) for x in rows).most_common(8))
