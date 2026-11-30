# -*- coding: utf-8 -*-
"""审计实习僧数据：学历/薪资/技能三个维度到底能不能做。"""
import sys, os, json, re, collections
sys.stdout.reconfigure(encoding="utf-8")
import pandas as pd
import jieba

ROOT = r"D:\下载\桌面\大二课程\python大作业1"
rows = json.load(open(os.path.join(ROOT, "data", "raw", "shixiseng_2026W1.json"), encoding="utf-8"))
df = pd.DataFrame(rows)
print("=" * 72)
print(f"实习僧落盘 {len(df)} 条 × {len(df.columns)} 字段")

# ---------- 1. 学历分布（主源做不了的维度） ----------
print("\n[1] 学历分布 —— 主源此字段全废，这里是否真有区分度？")
edu = df["education"].value_counts()
for k, v in edu.items():
    print(f"   {str(k):10s} {v:4d}  {100*v/len(df):5.1f}%")
print(f"   → 唯一取值 {len(edu)} 个，{'✅ 有区分度，可做学历×薪资' if len(edu) >= 3 else '❌ 维度不足'}")

# ---------- 2. 薪资：日薪正则提取 ----------
print("\n[2] 薪资日薪解析（salary_raw 原文格式多样）")
print("   原文样例:", [str(x) for x in df["salary_raw"].head(8)])

def parse_day_salary(s):
    """把 '200/天' / '120-150/天' / '薪资面议' 解析成 (lo, hi)，失败返回 (None, None)"""
    if not s:
        return None, None
    s = str(s).replace(" ", "")
    m = re.search(r"(\d+)\s*-\s*(\d+)", s)
    if m:
        return float(m.group(1)), float(m.group(2))
    m = re.search(r"(\d+)", s)
    if m:
        v = float(m.group(1))
        return v, v
    return None, None

parsed = df["salary_raw"].apply(parse_day_salary)
df["day_lo"] = [p[0] for p in parsed]
df["day_hi"] = [p[1] for p in parsed]
df["day_mid"] = (df["day_lo"] + df["day_hi"]) / 2
ok = df["day_mid"].notna()
print(f"   解析成功 {ok.sum()}/{len(df)} = {100*ok.mean():.1f}%")
print(f"   失败样例: {[str(x) for x in df.loc[~ok, 'salary_raw'].unique()[:6]]}")
if ok.sum():
    v = df.loc[ok, "day_mid"]
    print(f"   分位: P10={v.quantile(.1):.0f} P25={v.quantile(.25):.0f} "
          f"P50={v.median():.0f} P75={v.quantile(.75):.0f} P90={v.quantile(.9):.0f}")
    print(f"   范围 {v.min():.0f} ~ {v.max():.0f} 元/天")
    print(f"   异常(>1000或<30): {((v > 1000) | (v < 30)).sum()} 条")

# ---------- 3. 学历 × 薪资 相关性（核心需求） ----------
print("\n[3] 学历 × 薪资 —— 这是主源完全做不了的核心需求")
sub = df[df["day_mid"].notna() & df["education"].notna()]
g = sub.groupby("education")["day_mid"].agg(["count", "median", "mean"])
g = g[g["count"] >= 10].sort_values("median", ascending=False)
print(g.round(1).to_string())
if len(g) >= 2:
    r = sub["education"].astype(str).map({k: i for i, k in enumerate(g.index[::-1])})
    corr = r.corr(sub["day_mid"])
    print(f"   → 学历序数 × 日薪 相关系数 = {corr:.3f}")

# ---------- 4. 技能词（jieba 分词 + 领域词典） ----------
print("\n[4] 技能词提取 —— 主源描述中位仅 6 字符，这里正文长度如何？")
df["desc_len"] = df["description"].astype(str).str.len()
print(f"   描述长度: 中位 {df.desc_len.median():.0f} 字符, 均值 {df.desc_len.mean():.0f}, "
      f"max {df.desc_len.max()}")

SKILL_WORDS = ["python", "java", "sql", "excel", "linux", "c++", "javascript", "vue", "react",
               "docker", "mysql", "算法", "数据分析", "机器学习", "深度学习", "人工智能", "大模型",
               "测试", "自动化", "接口", "性能", "运维", "前端", "后端", "产品", "运营", "设计",
               "figma", "photoshop", "ppt", "财务", "市场", "策划", "沟通", "英语"]
txt_all = " ".join(df["description"].astype(str).str.lower())
hits = {}
for w in SKILL_WORDS:
    c = df["description"].astype(str).str.lower().str.contains(re.escape(w), na=False).sum()
    if c > 0:
        hits[w] = int(c)
print(f"   技能词命中条数（前 15）：")
for k, v in sorted(hits.items(), key=lambda x: -x[1])[:15]:
    print(f"      {k:14s} {v:4d}  {100*v/len(df):5.1f}%")
print(f"   → 有效技能词 {len([v for v in hits.values() if v >= 10])} 个（>=10 条）")

# jieba 分词验证
print("\n   jieba 分词 TOP20（去停用词后）：")
STOP = set("的 了 和 与 等 在 有 对 或 及 能够 具备 熟悉 了解 优先 要求 岗位 职责 工作 负责 参与 "
           "任职 资格 相关 专业 以上 学历 公司 团队 能力 以及 通过 进行 完成 提升 支持 熟练 掌握 "
           "本科 硕士 在读 至少 每周 天 个月 实习 经验 良好 较强 优秀 加分 项 一 二 三 四 五".split())
words = collections.Counter()
for t in df["description"].astype(str):
    for w in jieba.cut(t):
        w = w.strip()
        if len(w) >= 2 and w.lower() not in STOP and not w.isdigit():
            words[w] += 1
for w, c in words.most_common(20):
    print(f"      {w:10s} {c}")

# ---------- 5. 城市分布 ----------
print("\n[5] 城市分布（实习岗市场）")
for k, v in df["city"].value_counts().head(12).items():
    print(f"   {str(k):10s} {v:4d}  {100*v/len(df):5.1f}%")
print(f"   覆盖城市数 {df['city'].nunique()}")

# ---------- 6. 经验/投入强度代理 ----------
print("\n[6] 投入强度代理变量（主源经验字段全废，这里可用）")
print("   week_days:", dict(df["week_days"].value_counts().head(6)))
print("   intern_period:", dict(df["intern_period"].value_counts().head(6)))
