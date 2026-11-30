# -*- coding: utf-8 -*-
import sys, os, re, json
sys.stdout.reconfigure(encoding="utf-8")
from pyecharts.charts import Page, Grid, Timeline, WordCloud, Map, HeatMap, Bar, Line, Scatter, Boxplot
from pyecharts import options as opts
from pyecharts.globals import ThemeType, CurrentConfig

d = os.path.dirname(os.path.abspath(__file__))
print("Page layouts:", [x for x in dir(Page) if "Layout" in x])
print("CurrentConfig ONLINE_HOST:", getattr(CurrentConfig, "ONLINE_HOST", None))

wc = WordCloud().add("", [("Python", 100), ("大模型", 80), ("AI", 60)], word_size_range=[12, 60], shape="circle")
mp = Map().add("岗位数", [("广东", 100), ("浙江", 80)], "china")
hm = HeatMap().add_xaxis(["周一", "周二"]).add_yaxis("", ["上午", "下午"], [[0, 0, 5], [0, 1, 8], [1, 0, 3], [1, 1, 9]])

p = Page(layout=Page.DraggablePageLayout)
from pyecharts.charts import Page as P2
p.add(wc); p.add(mp); p.add(hm)
out = os.path.join(d, "t2.html")
p.render(out)
html = open(out, encoding="utf-8").read()
print("size", os.path.getsize(out))
print("hosts", sorted(set(re.findall(r'(?:src|href)="(https?://[^/"]+)', html))))
print("has wordcloud ext:", "echarts-wordcloud" in html)
print("has china map json:", "china.js" in html or "map/js" in html)
print("utf8 meta:", "utf-8" in html.lower())

# 检查本地是否有 echarts 静态资源
import pyecharts
pkgdir = os.path.dirname(pyecharts.__file__)
hits = []
for root, dirs, files in os.walk(pkgdir):
    for f in files:
        if f.endswith(".js") and ("echarts" in f or "map" in f):
            hits.append(os.path.join(root, f))
print("bundled js count:", len(hits))
print("bundled sample:", hits[:6])
