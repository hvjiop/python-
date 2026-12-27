# -*- coding: utf-8 -*-
"""把 docs/就业市场数据分析报告.md 渲染为带封面/目录/打印样式的 report/*.html。

用法：python tools/build_report.py [--pages 摘要=3,1 选题背景=4]
--pages 可选，用于第二遍写入目录页码（由 tools/export_pdf.py 自动调用）。
"""
import argparse
import html
import re
from pathlib import Path

import mistune

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "docs" / "就业市场数据分析报告.md"
OUT = ROOT / "report" / "就业市场数据分析报告.html"

COVER = """
<section class="cover">
  <div class="cover-eyebrow">Python 数据分析与可视化 · 课程大作业</div>
  <h1 class="cover-title">就业市场数据分析报告</h1>
  <div class="cover-sub">基于 3,803 条招聘岗位的区域薪资、技能需求与双期变化分析</div>
  <div class="cover-rule"></div>
  <table class="cover-meta">
    <tr><td>课程名称</td><td>Python 数据分析与可视化（6 周）</td></tr>
    <tr><td>选题方向</td><td>A：区域就业市场与薪资竞争力分析</td></tr>
    <tr><td>团队角色</td><td>A 项目经理 &amp; 数据架构　·　B 数据采集工程师<br>·　C 数据清洗与分析工程师　·　D 可视化与前端工程师</td></tr>
    <tr><td>数据基线</td><td>clean_data.csv 3,803 行 × 59 列；历史记录 54 条；城市 105 座</td></tr>
    <tr><td>报告版本</td><td>v1.0（对应接口契约 v2.0，2026-12-27）</td></tr>
    <tr><td>配套交付</td><td>离线大屏 HTML · FastAPI 联动看板 · 答辩 PPT · AI 协作日志 · 数字对账表</td></tr>
  </table>
  <div class="cover-highlights">
    <div><b>+28.6%</b><span>硕士较本科实习日薪中位溢价<br>225 vs 175 元/天</span></div>
    <div><b>20.33%</b><span>“人工智能”技能提及率<br>773 次 / 多标签口径</span></div>
    <div><b>+49.68%</b><span>双期岗位数变化（描述性）<br>785 → 1,175 条</span></div>
  </div>
  <div class="cover-foot">
    说明：本报告所有指标均来自 <code>data/clean/clean_data.csv</code> 与 <code>data/clean/agg/</code>，
    口径以 <code>docs/数字对账表.md</code> 为唯一准绳，全文可经 <code>run_all.ps1 -SkipCrawl</code> 离线复现。
  </div>
</section>
"""

CSS = """
* { box-sizing: border-box; }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body {
  margin: 0; color: #1f2937; background: #fff;
  font-family: "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", "SimSun", sans-serif;
  font-size: 10.5pt; line-height: 1.85;
}
.cover {
  height: 385mm; padding: 38mm 24mm 20mm; position: relative;
  background: linear-gradient(160deg, #0b1f33 0%, #12304a 58%, #0e5a6b 100%);
  color: #f4f7fb; page-break-after: always;
}
.cover-eyebrow { font-size: 11pt; letter-spacing: 2px; color: #7dd3fc; margin-bottom: 18mm; }
.cover-title { font-size: 34pt; font-weight: 800; margin: 0 0 5mm; letter-spacing: 1px; color: #fff; }
.cover-sub { font-size: 14pt; color: #cfe8f5; line-height: 1.7; }
.cover-rule { width: 32mm; height: 3px; background: #22d3ee; margin: 12mm 0 11mm; }
.cover-meta { border-collapse: collapse; width: 100%; font-size: 10pt; table-layout: auto; }
.cover-meta td { padding: 3.2mm 2mm; border-bottom: 1px solid rgba(255,255,255,.16); vertical-align: top; background: transparent !important; color: #f4f7fb; border-left: none; border-right: none; border-top: none; }
.cover-meta tr:nth-child(even) td { background: transparent !important; }
.cover-meta td:first-child { width: 26mm; color: #7dd3fc; white-space: nowrap; }
.cover-highlights { display: grid; grid-template-columns: repeat(3, 1fr); gap: 4mm; margin-top: 22mm; }
.cover-highlights > div { border: 1px solid rgba(125,211,252,.35); background: rgba(255,255,255,.06); border-radius: 4px; padding: 4mm 4mm 3.5mm; }
.cover-highlights b { display: block; font-size: 19pt; color: #22d3ee; margin-bottom: 2mm; letter-spacing: .5px; }
.cover-highlights span { display: block; font-size: 8.5pt; color: #d7ecf7; line-height: 1.65; }
.cover-foot { position: absolute; left: 24mm; right: 24mm; bottom: 18mm; font-size: 9pt; color: #cfe8f5; line-height: 1.8; }
.cover code { color: #a5f3fc; background: rgba(255,255,255,.08); padding: 0 3px; border-radius: 3px; }
.toc { padding: 12mm 16mm 8mm; page-break-after: always; }
.toc h2 { border: none; margin: 0 0 6mm; padding: 0; font-size: 18pt; color: #0b1f33; page-break-before: avoid; }
.toc ol { list-style: none; padding: 0; margin: 0; }
.toc li { display: flex; align-items: baseline; margin: 3.2mm 0; font-size: 11pt; border-bottom: 1px dotted #cbd5e1; padding-bottom: 1.6mm; }
.toc li .t { color: #1e293b; }
.toc li .p { margin-left: auto; color: #0e7490; font-weight: 700; }
.content { padding: 0; }
.content > h1:first-child { display: none; }
h2 {
  font-size: 16pt; color: #0b1f33; margin: 0 0 5mm; padding: 2mm 0 2.5mm;
  border-bottom: 2px solid #0e7490; page-break-before: always; page-break-after: avoid;
}
h3 { font-size: 12.5pt; color: #0e7490; margin: 6mm 0 2.5mm; page-break-after: avoid; }
p { margin: 2.2mm 0; text-align: justify; }
strong { color: #0b1f33; }
a { color: #0e7490; text-decoration: none; }
ul, ol { margin: 2mm 0 2.5mm; padding-left: 7mm; }
li { margin: 1.1mm 0; }
code { background: #eef2f6; color: #0f172a; padding: 0.4mm 1.2mm; border-radius: 2px; font-family: Consolas, "Courier New", monospace; font-size: 9.3pt; word-break: break-all; }
pre { background: #0f172a; color: #e2e8f0; padding: 3.5mm 4mm; border-radius: 3px; font-size: 9pt; line-height: 1.6; white-space: pre-wrap; page-break-inside: avoid; }
pre code { background: transparent; color: inherit; padding: 0; }
table { width: 100%; border-collapse: collapse; margin: 3mm 0 4mm; font-size: 9pt; page-break-inside: avoid; table-layout: fixed; }
th, td { border: 1px solid #cbd5e1; padding: 1.7mm 2mm; vertical-align: top; text-align: left; word-break: break-word; overflow-wrap: anywhere; }
th { background: #eef6fa; color: #0b1f33; font-weight: 700; }
tr:nth-child(even) td { background: #f8fafc; }
figure { margin: 4mm 0 3mm; text-align: center; page-break-inside: avoid; }
figure img { max-width: 100%; border: 1px solid #d7e1ea; border-radius: 3px; }
figure.chart img { width: 78%; }
figure + p em, p em { color: #64748b; font-size: 9pt; }
hr { border: none; border-top: 1px solid #e2e8f0; margin: 6mm 0; }
blockquote { margin: 3mm 0; padding: 2.5mm 4mm; border-left: 3px solid #0e7490; background: #f0f9ff; color: #334155; }
"""

TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<title>就业市场数据分析报告</title>
<style>__CSS__</style>
</head>
<body>
__COVER__
<section class="toc">
  <h2>目　录</h2>
  <ol>__TOC__</ol>
</section>
<main class="content">
__BODY__
</main>
</body>
</html>
"""


def render_body():
    md_text = SRC.read_text(encoding="utf-8")
    # 封面已单独排版：正文从“摘要”开始，去掉标题与封面元信息，避免重复页
    cut = md_text.find("## 摘要")
    if cut > 0:
        md_text = md_text[cut:]
    md_text = md_text.replace("../report/screenshots/", "screenshots/")
    md = mistune.create_markdown(escape=False, plugins=["table", "url"])
    return md(md_text)


def extract_toc(body_html):
    items = []
    for m in re.finditer(r"<h2[^>]*>(.*?)</h2>", body_html, re.S):
        raw = re.sub(r"<[^>]+>", "", m.group(1))
        title = html.unescape(raw).strip()
        if title:
            items.append(title)
    return items


def build(pages=None):
    pages = pages or {}
    body = render_body()
    toc_items = extract_toc(body)
    toc_html = []
    for t in toc_items:
        p = pages.get(t)
        p_txt = f"{p}" if p else ""
        toc_html.append(f'<li><span class="t">{html.escape(t)}</span><span class="p">{p_txt}</span></li>')
    out = (TEMPLATE.replace("__CSS__", CSS)
           .replace("__COVER__", COVER)
           .replace("__TOC__", "\n".join(toc_html))
           .replace("__BODY__", body))
    OUT.write_text(out, encoding="utf-8")
    return OUT, toc_items


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", default="")
    args = ap.parse_args()
    pages = {}
    if args.pages:
        for pair in args.pages.split("|"):
            if "=" in pair:
                k, v = pair.rsplit("=", 1)
                pages[k.strip()] = v.strip()
    out, items = build(pages)
    print(f"HTML={out} size={out.stat().st_size} toc_items={len(items)}")
    for t in items:
        print("  TOC:", t)


if __name__ == "__main__":
    main()
