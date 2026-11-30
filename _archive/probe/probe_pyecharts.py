# -*- coding: utf-8 -*-
import os, re, sys, io
sys.stdout.reconfigure(encoding="utf-8")

from pyecharts.charts import Page, Grid, Tab, Timeline, Bar, WordCloud, Map, HeatMap, Boxplot
from pyecharts import options as opts
print("import OK: Page/Grid/Tab/Timeline/Bar/WordCloud/Map/HeatMap/Boxplot")
for n in ("DataZoomOpts", "VisualMapOpts", "ToolboxOpts", "TooltipOpts", "TitleOpts", "AxisOpts"):
    print("  opts.%-16s %s" % (n, hasattr(opts, n)))

d = os.path.join(os.path.dirname(os.path.abspath(__file__)))
out = os.path.join(d, "t.html")

b = (Bar().add_xaxis(["甲", "乙"]).add_yaxis("人数", [1, 2])
     .set_global_opts(title_opts=opts.TitleOpts(title="中文测试")))
cloud = None
try:
    cloud = (WordCloud().add("", [("Python", 10), ("AI", 8)], word_size_range=[12, 40]))
except Exception as e:
    print("wordcloud build err", e)

p = Page(layout=Page.SimplePageLayout)
p.add(b)
if cloud:
    p.add(cloud)
p.render(out)
print("render ok size=", os.path.getsize(out))
html = open(out, encoding="utf-8").read()
print("charset utf-8:", 'charset="utf-8"' in html.lower() or "charset=utf-8" in html.lower())
print("remote hosts:", sorted(set(re.findall(r'src="(https?://[^/"]+)', html))))
print("echarts js refs:", html.count("echarts.min.js"))
