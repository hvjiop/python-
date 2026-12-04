# -*- coding: utf-8 -*-
import sys
sys.stdout.reconfigure(encoding="utf-8")
import pyecharts, os
print("pyecharts", pyecharts.__version__, os.path.dirname(pyecharts.__file__))
import pyecharts.charts as C
print("charts exports:", [x for x in dir(C) if not x.startswith("_")])
try:
    from pyecharts.composites import Grid, Tab, Timeline, Page
    print("composites OK:", Grid, Tab, Timeline, Page)
except Exception as e:
    print("composites err:", e)
try:
    from pyecharts.components import Grid as G2
    print("components Grid", G2)
except Exception as e:
    print("components Grid err:", e)
