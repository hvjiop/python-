# -*- coding: utf-8 -*-
"""确认 pyecharts 1.2.1 的交互组件与大屏能力边界（影响技术选型）。"""
import sys, os, re
sys.stdout.reconfigure(encoding="utf-8")
import pyecharts
from pyecharts import options as opts
from pyecharts.charts import Page, Grid, Timeline, Bar, Map, WordCloud, HeatMap, Boxplot, Scatter, Line, Pie

print("pyecharts", pyecharts.__version__)
for n in ("DataZoomOpts", "VisualMapOpts", "ToolboxOpts", "TooltipOpts", "TitleOpts",
          "AxisOpts", "LegendOpts", "GridOpts", "InitOpts", "LabelOpts", "ItemStyleOpts"):
    print(f"  opts.{n:18s} {hasattr(opts, n)}")
print("Page.Layout:", [x for x in dir(Page) if "Layout" in x])
print("Map has add_coordinate_json:", hasattr(Map, "add_coordinate_json"))
print("Timeline methods:", [x for x in dir(Timeline) if not x.startswith("_") and x in ("add", "add_schema", "render", "render_notebook")])
print("Grid.add signature ok:", hasattr(Grid, "add"))

d = os.path.dirname(os.path.abspath(__file__))
# 实测 Timeline + Map + WordCloud 渲染
tl = Timeline()
for y in ("2024", "2025"):
    b = Bar().add_xaxis(["A", "B"]).add_yaxis("数量", [1, 2]).set_global_opts(
        title_opts=opts.TitleOpts(title=f"{y}年"),
        datazoom_opts=opts.DataZoomOpts(),
        toolbox_opts=opts.ToolboxOpts(),
        tooltip_opts=opts.TooltipOpts(trigger="axis"))
    tl.add(b, y)
out = os.path.join(d, "t3.html")
tl.render(out)
html = open(out, encoding="utf-8").read()
print("timeline render size:", os.path.getsize(out))
print("cdn hosts:", sorted(set(re.findall(r'(?:src|href)="(https?://[^/"]+)', html))))
