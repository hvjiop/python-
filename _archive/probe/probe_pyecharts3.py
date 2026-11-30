# -*- coding: utf-8 -*-
import sys, os, re
sys.stdout.reconfigure(encoding="utf-8")
import pyecharts.charts as C
print("composite_charts module:", C.composite_charts)
import pyecharts.charts.composite_charts as CC
print("CC exports:", [x for x in dir(CC) if not x.startswith("_")])
print("has Tab:", hasattr(CC, "Tab"), "has Page:", hasattr(CC, "Page"), "has Grid:", hasattr(CC, "Grid"))

from pyecharts.charts import Page, Grid, Timeline, Bar
from pyecharts import options as opts
d = os.path.dirname(os.path.abspath(__file__))
out = os.path.join(d, "t.html")
b = Bar().add_xaxis(["甲", "乙"]).add_yaxis("人数", [1, 2]).set_global_opts(title_opts=opts.TitleOpts(title="中文测试"))
p = Page(layout=Page.SimplePageLayout)
p.add(b)
p.render(out)
print("size", os.path.getsize(out))
html = open(out, encoding="utf-8").read()
print("m1", "charset" in html.lower())
print("hosts", sorted(set(re.findall(r'src="(https?://[^/"]+)', html))))
print("echarts refs", html.count("echarts.min.js"))
