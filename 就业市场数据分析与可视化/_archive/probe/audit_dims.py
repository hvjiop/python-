# -*- coding: utf-8 -*-
"""核算：以真实落盘数据为准，六个维度各有多少可用样本。"""
import sys, json, os, re, collections
sys.stdout.reconfigure(encoding="utf-8")
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def load(n):
    with open(os.path.join(BASE,"data","raw",n), encoding="utf-8") as f:
        return json.load(f)

m1 = load("mohrss_2026W1.json")
ms = load("mohrss_stratified.json")
sx = load("shixiseng_2026W1.json")

PROV2 = {"11":"北京","12":"天津","13":"河北","14":"山西","15":"内蒙古","21":"辽宁","22":"吉林",
 "23":"黑龙江","31":"上海","32":"江苏","33":"浙江","34":"安徽","35":"福建","36":"江西",
 "37":"山东","41":"河南","42":"湖北","43":"湖南","44":"广东","45":"广西","46":"海南",
 "50":"重庆","51":"四川","52":"贵州","53":"云南","54":"西藏","61":"陕西","62":"甘肃",
 "63":"青海","64":"宁夏","65":"新疆","71":"台湾","81":"香港","82":"澳门"}
def prov(code):
    return PROV2.get(str(code or "")[:2])

print("="*74)
print("维度样本可用量核算（以真实落盘数据为准）")
print("="*74)

# 维度1 学历×薪资 → D2
print("\n[维度1] 学历 × 薪资（D2 实习僧）")
edu_sal = collections.defaultdict(list)
for x in sx:
    m = re.match(r"(\d+)(?:\s*-\s*(\d+))?\s*/\s*天", str(x.get("salary_raw") or ""))
    if m:
        lo = int(m.group(1)); hi = int(m.group(2) or m.group(1))
        edu_sal[x.get("education")].append((lo+hi)/2)
for edu, vals in sorted(edu_sal.items(), key=lambda kv: -len(kv[1])):
    vals.sort()
    print(f"   {str(edu):6s} n={len(vals):4d}  中位={vals[len(vals)//2]:6.1f}  均值={sum(vals)/len(vals):6.1f}")
print(f"   → 可做：是（硕士 vs 本科样本量 {len(edu_sal.get('硕士',[]))} vs {len(edu_sal.get('本科',[]))}）")

# 维度2 城市薪资 → D1 + D2
print("\n[维度2] 城市 × 薪资")
print("   D1(月薪) 城市维度: area_ 不可用于城市，必须用 aab301 前4位")
c1 = collections.Counter(str(x.get("aab301"))[:4] for x in m1)
print(f"      按 aab301 前4位的城市码数 = {len(c1)}，TOP5 = {c1.most_common(5)}")
# 用 stratified 看城市覆盖
c2 = collections.Counter(prov(x.get("aab301")) for x in ms)
covered = {k: v for k, v in c2.items() if v >= 30}
print(f"   D1-stratified 省份覆盖 {len(c2)} 个，样本≥30 的省份 {len(covered)} 个")
print(f"   D2(日薪) 城市 TOP8: {collections.Counter(x.get('city') for x in sx).most_common(8)}")

# 维度3 技能词云 → D2
print("\n[维度3] 技能词云（D2 描述正文）")
dl = [len(str(x.get('description') or '')) for x in sx]
print(f"   描述长度：中位 {sorted(dl)[len(dl)//2]}，≥50字符 {sum(1 for d in dl if d>=50)}/{len(dl)}")
STOP = set("岗位职责 任职要求 熟悉 优先 具备 能力 工作 负责 相关 经验 要求 掌握 了解 熟练 使用 参与 完成 进行 能够 良好 具有 团队 沟通 学习 一定 公司 项目 以上 学历 本科 硕士 不限 专业 计算机 每周 至少 实习 招聘".split())
SK = ["python","java","sql","excel","ai","大模型","人工智能","机器学习","深度学习","数据分析",
      "算法","linux","c++","javascript","vue","react","docker","git","mysql","ppt"]
hit = collections.Counter()
for x in sx:
    t = str(x.get("description") or "").lower()
    for k in SK:
        if k in t: hit[k] += 1
print(f"   技能命中 TOP12: {hit.most_common(12)}")
print(f"   → 可做：是（Python 命中 {hit['python']} 条 = {100*hit['python']/len(sx):.1f}%）")

# 维度4/5 → D1+D1stratified
print("\n[维度4/5] 城市×行业 / 区域地图")
print(f"   W1: 省份数 {len(set(prov(x.get('aab301')) for x in m1))}，湖北占 {100*sum(1 for x in m1 if prov(x.get('aab301'))=='湖北')/len(m1):.1f}%")
print(f"   stratified: 省份数 {len(set(prov(x.get('aab301')) for x in ms))}，最大单省 {c2.most_common(1)}")
print(f"   → 结论：地图/热力图必须用 stratified，用 W1 会画成『湖北一省独红』")
print(f"   行业码 TOP8: {collections.Counter(str(x.get('aac011')) for x in m1).most_common(8)}")

# 维度7 考研
print("\n[维度7] 考研国家线")
p = os.path.join(BASE, "data", "raw", "kaoyan_line.json")
print(f"   kaoyan_line.json 是否存在: {os.path.exists(p)}")

# 维度8 国考
print("\n[维度8] 国考招录人数：需人工整理，当前无落盘文件")
