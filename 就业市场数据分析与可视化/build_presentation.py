#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 6 页课程作业 PPT：从岗位数据到就业洞察。"""
from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION, XL_LABEL_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt
from lxml import etree

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "report" / "就业市场数据分析_6页.pptx"
OUT.parent.mkdir(parents=True, exist_ok=True)

W, H = 13.333, 7.5
NAVY = RGBColor(0x0B, 0x1F, 0x33)
NAVY_2 = RGBColor(0x13, 0x2D, 0x47)
INK = RGBColor(0x17, 0x2B, 0x4D)
TEAL = RGBColor(0x19, 0xA8, 0x9D)
TEAL_L = RGBColor(0xE5, 0xF6, 0xF3)
ORANGE = RGBColor(0xF2, 0xA6, 0x5A)
ORANGE_L = RGBColor(0xFD, 0xF0, 0xE4)
LIGHT = RGBColor(0xF4, 0xF7, 0xFA)
GREY = RGBColor(0x6B, 0x7A, 0x90)
MID = RGBColor(0x9A, 0xA7, 0xB8)
LINE = RGBColor(0xE1, 0xE8, 0xF1)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)

FONT = "微软雅黑"


def set_run_font(run, size=12, color=INK, bold=False, name=FONT):
    run.font.name = name
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    rPr = run._r.get_or_add_rPr()
    ea = rPr.find(qn("a:ea"))
    if ea is None:
        ea = etree.SubElement(rPr, qn("a:ea"))
    ea.set("typeface", name)


def add_text(slide, text, l, t, w, h, size=12, color=INK, bold=False,
             align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, line_spacing=1.05,
             margins=(0, 0, 0, 0)):
    box = slide.shapes.add_textbox(Inches(l), Inches(t), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left, tf.margin_right, tf.margin_top, tf.margin_bottom = [Inches(x) for x in margins]
    tf.vertical_anchor = anchor
    p = tf.paragraphs[0]
    p.alignment = align
    p.line_spacing = line_spacing
    r = p.add_run()
    r.text = text
    set_run_font(r, size, color, bold)
    return box


def add_lines(slide, lines, l, t, w, h, size=12, color=INK, bullet_color=TEAL,
              line_spacing=1.15, space_after=4):
    box = slide.shapes.add_textbox(Inches(l), Inches(t), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.line_spacing = line_spacing
        p.space_after = Pt(space_after)
        r = p.add_run()
        r.text = line
        set_run_font(r, size, color, False)
    return box


def add_card(slide, l, t, w, h, fill=WHITE, line=LINE, radius=0.08):
    shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(l), Inches(t), Inches(w), Inches(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill
    shape.line.color.rgb = line
    shape.line.width = Pt(0.75)
    shape.shadow.inherit = False
    try:
        shape.adjustments[0] = radius
    except Exception:
        pass
    return shape


def add_bar(slide, l, t, w, h, color):
    shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(l), Inches(t), Inches(w), Inches(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = color
    shape.line.fill.background()
    shape.shadow.inherit = False
    return shape


def add_header(slide, kicker, title, num):
    add_text(slide, kicker, 0.65, 0.35, 7.2, 0.3, 10.5, TEAL, True)
    add_text(slide, title, 0.65, 0.62, 11.2, 0.62, 27, NAVY, True)
    add_text(slide, f"{num:02d} / 06", 11.85, 0.36, 0.85, 0.3, 10, MID, False, PP_ALIGN.RIGHT)
    add_bar(slide, 0.65, 1.30, 0.85, 0.055, TEAL)


def add_footer(slide):
    add_bar(slide, 0.65, 7.04, 12.03, 0.008, LINE)
    add_text(slide, "就业市场数据分析  |  Python 数据分析与可视化课程作业", 0.65, 7.12, 8.5, 0.22, 8, MID)
    add_text(slide, "2026.12.04", 11.4, 7.12, 1.25, 0.22, 8, MID, False, PP_ALIGN.RIGHT)


def style_chart(chart, font_size=9):
    chart.has_title = False
    chart.font.name = FONT
    chart.font.size = Pt(font_size)
    chart.font.color.rgb = GREY
    for axis in (chart.category_axis, chart.value_axis):
        try:
            axis.tick_labels.font.name = FONT
            axis.tick_labels.font.size = Pt(font_size)
            axis.tick_labels.font.color.rgb = GREY
        except Exception:
            pass
    chart.value_axis.visible = False
    chart.value_axis.has_major_gridlines = False
    chart.category_axis.format.line.color.rgb = LINE
    chart.category_axis.format.line.width = Pt(0.5)


def bar_chart(slide, l, t, w, h, categories, values, color=TEAL, number_format="0"):
    data = CategoryChartData()
    data.categories = categories
    data.add_series("数量", values)
    gf = slide.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(l), Inches(t), Inches(w), Inches(h), data)
    chart = gf.chart
    style_chart(chart)
    chart.has_legend = False
    plot = chart.plots[0]
    plot.gap_width = 55
    plot.has_data_labels = True
    dl = plot.data_labels
    dl.font.name = FONT
    dl.font.size = Pt(8)
    dl.font.color.rgb = INK
    dl.number_format = number_format
    dl.number_format_is_linked = False
    dl.position = XL_LABEL_POSITION.OUTSIDE_END
    series = chart.series[0]
    series.format.fill.solid()
    series.format.fill.fore_color.rgb = color
    series.format.line.fill.background()
    chart.category_axis.reverse_order = True
    return chart


def doughnut_chart(slide, l, t, w, h, categories, values):
    data = CategoryChartData()
    data.categories = categories
    data.add_series("数量", values)
    gf = slide.shapes.add_chart(XL_CHART_TYPE.DOUGHNUT, Inches(l), Inches(t), Inches(w), Inches(h), data)
    chart = gf.chart
    chart.has_title = False
    chart.font.name = FONT
    chart.font.size = Pt(8)
    chart.has_legend = True
    chart.legend.position = XL_LEGEND_POSITION.RIGHT
    chart.legend.include_in_layout = False
    chart.legend.font.name = FONT
    chart.legend.font.size = Pt(8)
    chart.legend.font.color.rgb = GREY
    plot = chart.plots[0]
    plot.has_data_labels = True
    dl = plot.data_labels
    dl.font.name = FONT
    dl.font.size = Pt(8)
    dl.font.color.rgb = WHITE
    dl.show_value = True
    dl.show_percentage = False
    colors = [NAVY, TEAL, ORANGE, RGBColor(0x7D, 0x9C, 0xC4)]
    for i, c in enumerate(colors[:len(values)]):
        pt = chart.series[0].points[i]
        pt.format.fill.solid()
        pt.format.fill.fore_color.rgb = c
        pt.format.line.color.rgb = WHITE
        pt.format.line.width = Pt(1.2)
    return chart


def column_chart(slide, l, t, w, h, categories, values):
    data = CategoryChartData()
    data.categories = categories
    data.add_series("岗位数", values)
    gf = slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(l), Inches(t), Inches(w), Inches(h), data)
    chart = gf.chart
    style_chart(chart)
    chart.has_legend = False
    plot = chart.plots[0]
    plot.gap_width = 55
    plot.has_data_labels = True
    dl = plot.data_labels
    dl.font.name = FONT
    dl.font.size = Pt(8)
    dl.font.color.rgb = INK
    dl.number_format = "0"
    dl.number_format_is_linked = False
    dl.position = XL_LABEL_POSITION.OUTSIDE_END
    series = chart.series[0]
    series.format.fill.solid()
    series.format.fill.fore_color.rgb = RGBColor(0x7D, 0x9C, 0xC4)
    series.format.line.fill.background()
    # 高亮 2-4K
    if len(values) > 1:
        pt = series.points[1]
        pt.format.fill.solid()
        pt.format.fill.fore_color.rgb = ORANGE
    return chart


def add_notes(slide, text):
    slide.notes_slide.notes_text_frame.text = text


def slide1(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    bg = s.background.fill
    bg.solid()
    bg.fore_color.rgb = NAVY
    # 装饰圆
    for l, t, d, c in [(9.2, -1.5, 5.6, NAVY_2), (10.6, 4.3, 3.8, RGBColor(0x10, 0x27, 0x3D))]:
        o = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(l), Inches(t), Inches(d), Inches(d))
        o.fill.solid(); o.fill.fore_color.rgb = c; o.line.fill.background(); o.shadow.inherit = False
    add_text(s, "《Python 数据分析与可视化》课程作业", 0.75, 1.05, 6.8, 0.3, 12, TEAL, True)
    add_text(s, "从岗位数据\n到就业洞察", 0.72, 1.55, 7.0, 1.5, 42, WHITE, True, line_spacing=1.05)
    add_text(s, "实习僧岗位采集 × 公考/考研历史数据整理", 0.78, 3.35, 6.6, 0.4, 17, RGBColor(0xC9, 0xD6, 0xE6))
    add_text(s, "4,000 条原始岗位  ·  3,981 条合并数据  ·  54 条历史记录", 0.78, 3.95, 7.0, 0.35, 11, MID)
    add_text(s, "2026.12.04  |  数据采集与质量校验小组", 0.78, 6.55, 6.0, 0.3, 10, MID)
    # 右侧指标卡
    card = add_card(s, 8.55, 1.55, 4.05, 4.55, NAVY_2, RGBColor(0x25, 0x46, 0x63), 0.06)
    add_text(s, "DATA PIPELINE  /  2026", 8.85, 1.78, 3.4, 0.25, 8.5, TEAL, True)
    kpis = [("3,981", "岗位记录"), ("99.46%", "请求成功率"), ("1,173", "有效分析样本"), ("54", "历史记录")]
    for i, (num, lab) in enumerate(kpis):
        x = 8.85 + (i % 2) * 1.78
        y = 2.18 + (i // 2) * 1.62
        add_text(s, num, x, y, 1.6, 0.45, 22, WHITE, True)
        add_text(s, lab, x, y + 0.48, 1.55, 0.25, 8.5, MID)
        add_bar(s, x, y + 1.08, 1.45, 0.035, TEAL if i % 2 == 0 else ORANGE)
    add_text(s, "采集 → 解析 → 补全 → 校验 → 交付", 8.85, 5.55, 3.4, 0.25, 8, MID)
    add_text(s, "01 / 06", 12.0, 6.55, 0.7, 0.25, 9, MID, False, PP_ALIGN.RIGHT)
    add_notes(s, "各位老师好，我们汇报的主题是《从岗位数据到就业洞察》。这次作业我们做了两件事：一是从实习僧采集并清洗了 1,200 条实习岗位；二是把仓库里的公共招聘网数据和公考/考研历史数据合并，形成一个 3,981 条岗位、54 条历史记录的近一年数据集。下面用 6 页说明我们怎么采、怎么保证质量，以及数据说明了什么。")


def slide2(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    add_header(s, "01  选题与数据版图", "就业市场需要一张更干净的数据底图", 2)
    add_text(s, "我们不缺岗位信息，缺的是能追溯来源、口径一致、可以复用的数据。", 0.65, 1.50, 11.6, 0.32, 11.5, GREY)
    # 左：三个目标
    goals = [
        ("01", "看清结构", "城市、薪资、学历、技能，回答“岗位在哪里、要什么人”。"),
        ("02", "可复现", "采集脚本、限速日志、断点续跑，换一台机器也能重跑。"),
        ("03", "可核验", "字段字典、质量校验、SHA256 清单，每条记录能回到原页。"),
    ]
    y = 2.05
    for num, title, desc in goals:
        add_card(s, 0.65, y, 5.55, 1.18, WHITE, LINE)
        add_text(s, num, 0.88, y + 0.20, 0.55, 0.35, 15, TEAL, True)
        add_text(s, title, 1.48, y + 0.14, 1.55, 0.3, 13.5, NAVY, True)
        add_text(s, desc, 1.48, y + 0.48, 4.45, 0.55, 9.2, GREY, line_spacing=1.2)
        y += 1.35
    # 右：数据源
    add_text(s, "数据版图", 6.65, 2.02, 2.2, 0.28, 10, TEAL, True)
    sources = [
        ("实习僧 · 本次采集", "2026-12", "1,200"),
        ("实习僧 · 仓库归档", "2026W1", "832"),
        ("中国公共招聘网", "去重后", "1,968"),
        ("公考 / 考研历史", "2019–2026", "54"),
    ]
    y = 2.38
    for i, (name, sub, num) in enumerate(sources):
        add_card(s, 6.65, y, 6.05, 0.72, WHITE if i % 2 == 0 else LIGHT, LINE)
        add_text(s, name, 6.88, y + 0.12, 3.1, 0.28, 10.5, INK, True)
        add_text(s, sub, 9.75, y + 0.15, 1.15, 0.24, 8.5, MID)
        add_text(s, num, 11.55, y + 0.07, 0.9, 0.38, 17, TEAL, True, PP_ALIGN.RIGHT)
        y += 0.82
    add_card(s, 6.65, 5.82, 6.05, 0.72, NAVY, NAVY)
    add_text(s, "合并后：3,981 条岗位  ·  54 条历史记录", 6.9, 6.02, 5.55, 0.3, 12, WHITE, True)
    add_text(s, "岗位：2025-12-04 之后一年内 ｜ 历史：2019–2026 完整保留", 6.9, 6.40, 5.45, 0.22, 8.0, MID)
    add_footer(s)
    add_notes(s, "先看选题和数据版图。我们想回答三个问题：岗位集中在哪里、需要什么能力、薪资和学历是什么结构。为此用了四类数据：本次实习僧 1,200 条、归档实习僧 832 条、公共招聘网 1,968 条、公考/考研 54 条。合并后是 3,981 条岗位。所有岗位只保留 2025 年 12 月 4 日之后的一年内数据；历史数据完整保留 2019 到 2026 年，近一年视图是 18 条。")


def slide3(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    add_header(s, "02  采集方法", "一条可复现的采集流水线", 3)
    add_text(s, "静态 SSR 页面为主，单线程限速，先保证稳定和合规，再谈规模。", 0.65, 1.50, 11.4, 0.3, 11, GREY)
    steps = [("列表页", "page=n"), ("SSR 解析", "__NUXT__"), ("详情页", "补字段"),
             ("清洗去重", "CSV/SQLite"), ("校验交付", "SHA256")]
    x = 0.65
    for i, (line1, line2) in enumerate(steps):
        color = NAVY if i % 2 == 0 else TEAL
        shp = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(2.02), Inches(2.12), Inches(0.82))
        shp.fill.solid(); shp.fill.fore_color.rgb = color; shp.line.fill.background(); shp.shadow.inherit = False
        try: shp.adjustments[0] = 0.12
        except Exception: pass
        tf = shp.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_right = Inches(0.03)
        tf.margin_top = tf.margin_bottom = 0
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        tf.clear()
        p1 = tf.paragraphs[0]
        p1.alignment = PP_ALIGN.CENTER
        p1.space_after = Pt(0)
        r1 = p1.add_run(); r1.text = line1
        set_run_font(r1, 10, WHITE, True)
        p2 = tf.add_paragraph()
        p2.alignment = PP_ALIGN.CENTER
        p2.space_before = Pt(0)
        r2 = p2.add_run(); r2.text = line2
        set_run_font(r2, 8.2, WHITE, False)
        if i < 4:
            add_text(s, "→", x + 2.14, 2.22, 0.25, 0.3, 13, MID, True, PP_ALIGN.CENTER)
        x += 2.34
    # 左卡
    add_card(s, 0.65, 3.18, 6.15, 3.45, WHITE, LINE)
    add_text(s, "技术要点", 0.92, 3.38, 2.0, 0.28, 12, NAVY, True)
    points = [
        ("01", "requests + BeautifulSoup；自写 Nuxt SSR 字面量解析器"),
        ("02", "列表页取 uuid，详情页补标题、薪资、学历、技能、描述"),
        ("03", "1.0–1.8 秒单线程限速；失败重试 3 次，连续失败自动停"),
        ("04", "逐 URL 写日志；JSONL 断点，中断后 --resume 续跑"),
    ]
    y = 3.82
    for num, text in points:
        add_text(s, num, 0.95, y, 0.4, 0.24, 9, TEAL, True)
        add_text(s, text, 1.38, y - 0.01, 5.1, 0.48, 9.3, INK, line_spacing=1.1)
        y += 0.62
    # 右卡
    add_card(s, 7.05, 3.18, 5.65, 3.45, LIGHT, LINE)
    add_text(s, "1,308 次请求", 7.32, 3.38, 3.0, 0.5, 25, NAVY, True)
    add_text(s, "99.46% 成功  ·  0 次 403/429/验证码", 7.34, 3.92, 4.8, 0.28, 9, GREY)
    add_bar(s, 7.34, 4.35, 4.85, 0.07, LINE)
    add_text(s, "反爬与稳定性", 7.34, 4.55, 2.0, 0.25, 10, TEAL, True)
    chips = ["真实 UA", "Referer", "1–1.8s 限速", "不绕 WAF"]
    cx = 7.34
    for i, chip in enumerate(chips):
        cw = 1.05 if i < 2 else 1.35
        add_card(s, cx, 4.90, cw, 0.34, WHITE, LINE, 0.15)
        add_text(s, chip, cx, 4.965, cw, 0.2, 8.2, GREY, False, PP_ALIGN.CENTER)
        cx += cw + 0.12
    add_text(s, "字体反爬：列表标题含 PUA 字符 → 统一从详情页 .new_job_name 取标题。", 7.34, 5.45, 4.95, 0.5, 8.6, GREY, line_spacing=1.2)
    add_text(s, "合规优先：不登录、不采简历、不破解验证码。", 7.34, 6.02, 4.95, 0.25, 8.6, TEAL, True)
    add_footer(s)
    add_notes(s, "采集上，我们走了一条可复现的流水线：列表页、SSR 解析、详情页补全、清洗去重、CSV/SQLite 落盘。实习僧是 Nuxt 服务端渲染，数据藏在 __NUXT__ 里，不是标准 JSON，我们写了字面量解析器；列表页标题有字体反爬，会缺字，所以标题统一从详情页取。请求层面单线程、1.0 到 1.8 秒随机延时，1,308 次请求成功率 99.46%，没有出现 403、429 或验证码。失败重试 3 次，支持断点续跑，每个 URL 都有日志。")


def slide4(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    add_header(s, "03  数据质量", "先保证真实，再谈完整", 4)
    add_text(s, "不是“能跑通”就算完成，而是每条记录都能解释、能回访、能复算。", 0.65, 1.50, 11.4, 0.3, 11, GREY)
    kpis = [("1,200", "原始记录"), ("1,175", "去重后"), ("1,173", "有效样本"), ("10 / 10", "真实性回访")]
    x = 0.65
    for i, (num, lab) in enumerate(kpis):
        add_card(s, x, 1.98, 2.86, 1.12, WHITE, LINE)
        add_text(s, num, x + 0.18, 2.12, 1.6, 0.42, 24, NAVY if i < 3 else TEAL, True)
        add_text(s, lab, x + 0.18, 2.62, 2.3, 0.24, 8.8, GREY)
        x += 3.06
    # 漏斗
    add_text(s, "质量漏斗", 0.68, 3.42, 1.5, 0.25, 10, TEAL, True)
    funnel = [("1,200", "原始采集", 5.15, NAVY), ("1,175", "按岗位+公司+城市去重", 4.45, TEAL), ("1,173", "剔除 2 条薪资异常", 3.75, ORANGE)]
    y = 3.78
    for i, (num, label, w, color) in enumerate(funnel):
        xx = 0.68 + (5.15 - w) / 2
        shp = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(xx), Inches(y), Inches(w), Inches(0.66))
        shp.fill.solid(); shp.fill.fore_color.rgb = color; shp.line.fill.background(); shp.shadow.inherit = False
        try: shp.adjustments[0] = 0.12
        except Exception: pass
        tf = shp.text_frame; tf.margin_left = Inches(0.12); tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = tf.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
        r = p.add_run(); r.text = f"{num}  {label}"
        set_run_font(r, 9.8, WHITE, True)
        if i < 2:
            add_text(s, "↓", 2.95, y + 0.62, 0.4, 0.22, 10, MID, True, PP_ALIGN.CENTER)
        y += 0.86
    # 右卡
    add_card(s, 6.35, 3.42, 6.3, 3.2, WHITE, LINE)
    add_text(s, "四条质量规则", 6.62, 3.62, 2.5, 0.28, 12, NAVY, True)
    rules = [
        ("完整性", "核心字段 100% 非空；技能字段 80.7%"),
        ("一致性", "CSV / SQLite / Excel 三处行数一致"),
        ("真实性", "随机 10 条回访，标题 + 公司 10/10 匹配"),
        ("可追溯", "来源 URL、采集时间、SHA256 清单齐全"),
    ]
    y = 4.05
    for i, (label, text) in enumerate(rules):
        add_bar(s, 6.62, y + 0.05, 0.06, 0.38, TEAL if i % 2 == 0 else ORANGE)
        add_text(s, label, 6.82, y, 0.85, 0.25, 9, NAVY, True)
        add_text(s, text, 7.62, y - 0.01, 4.75, 0.32, 8.8, GREY)
        y += 0.55
    add_text(s, "已记录异常：25 条重复 / 2 条薪资异常 / 0 条手机号或邮箱泄露", 6.62, 6.24, 5.7, 0.24, 8.2, ORANGE, True)
    add_footer(s)
    add_notes(s, "质量上，我们不是只看条数。1,200 条原始记录，按岗位名、公司、城市去重后 1,175 条，剔除 2 条薪资异常后有效 1,173 条。核心字段——岗位名、公司、薪资、学历、经验、城市、行业、发布时间——100% 非空；技能字段 80.7%，因为部分描述没有提技能。我们随机回访 10 条原始页面，标题和公司 10 条全部匹配。2 条异常保留并标记，没有改写原始数据。")


def slide5(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    add_header(s, "04  数据洞察", "岗位在向哪里走", 5)
    add_text(s, "基于 1,173 条有效实习岗位；城市、技能、学历、月薪估算四个切面。", 0.65, 1.50, 11.4, 0.3, 11, GREY)
    add_text(s, "上海 + 北京占 59%   ·   Excel / AI / 数据分析前三   ·   本科 60.4%   ·   月薪中位数 3.26K", 0.65, 1.86, 11.9, 0.28, 8.8, TEAL, True)
    # 城市
    add_text(s, "城市 Top 5", 0.67, 2.24, 2.0, 0.25, 10.5, NAVY, True)
    bar_chart(s, 0.62, 2.48, 5.85, 2.02, ["上海", "北京", "广州", "杭州", "深圳"], [411, 281, 74, 74, 57], TEAL)
    # 技能
    add_text(s, "技能词 Top 5", 6.85, 2.24, 2.0, 0.25, 10.5, NAVY, True)
    bar_chart(s, 6.80, 2.48, 5.85, 2.02, ["Excel", "人工智能", "数据分析", "策划", "PPT"], [226, 222, 201, 175, 163], ORANGE)
    # 学历
    add_text(s, "学历结构", 0.67, 4.58, 1.5, 0.25, 10.5, NAVY, True)
    doughnut_chart(s, 0.60, 4.82, 3.55, 1.95, ["本科", "不限", "大专", "硕士"], [709, 256, 105, 103])
    # 薪资
    add_text(s, "月薪估算分布（元/月）", 4.45, 4.58, 3.2, 0.25, 10.5, NAVY, True)
    column_chart(s, 4.38, 4.82, 8.25, 1.95, ["<2K", "2–4K", "4–6K", "6–8K", ">8K"], [58, 679, 210, 49, 28])
    add_footer(s)
    add_notes(s, "数据最有意思的是结构。城市上，上海 411 条、北京 281 条，两个城市占有效样本的 59%；广州和杭州各 74 条，深圳 57 条。技能上，Excel 226 次、人工智能 222 次、数据分析 201 次，说明办公软件、AI 和数据能力已经进入通用岗位要求；策划、PPT、Python、文案紧随其后。学历以本科为主，709 条，占 60.4%；大专 105 条，硕士 103 条。薪资按每月 21.75 个工作日折算，中位数约 3,263 元/月，主要集中在 2 到 4K。")


def slide6(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    add_header(s, "05  总结与展望", "把数据变成可复用的能力", 6)
    add_text(s, "这次作业的终点不是几张表，而是一套以后还能继续用的采集与校验流程。", 0.65, 1.50, 11.5, 0.3, 11, GREY)
    # 左：三项交付
    add_text(s, "三项交付", 0.68, 2.02, 1.8, 0.28, 10, TEAL, True)
    items = [
        ("01", "可复现采集", "1,308 次请求、99.46% 成功；限速、重试、断点、日志齐全。"),
        ("02", "可核验数据", "3,981 条岗位 + 54 条历史；来源 URL 与 SHA256 清单可回查。"),
        ("03", "可解释质量", "核心字段 100%；2 条异常保留标记，不用推测值填充。"),
    ]
    y = 2.38
    for num, title, desc in items:
        add_card(s, 0.65, y, 5.95, 1.02, WHITE, LINE)
        add_text(s, num, 0.88, y + 0.15, 0.45, 0.25, 9, TEAL, True)
        add_text(s, title, 1.32, y + 0.12, 1.75, 0.28, 11.5, NAVY, True)
        add_text(s, desc, 1.32, y + 0.46, 4.95, 0.42, 8.6, GREY, line_spacing=1.15)
        y += 1.18
    # 右：不足与下一步
    add_text(s, "不足与下一步", 6.95, 2.02, 2.0, 0.28, 10, ORANGE, True)
    nexts = [
        ("行业/技能缺失", "回访详情页补行业；扩充技能词典并抽样校验"),
        ("历史人数只覆盖汇总", "补充省考、院校报录比；分数线与人数分表呈现"),
        ("分析维度可扩展", "接入可视化大屏；增加城市×行业×薪资交叉分析"),
    ]
    y = 2.38
    for i, (title, desc) in enumerate(nexts):
        add_card(s, 6.85, y, 5.85, 0.88, LIGHT, LINE)
        add_text(s, f"0{i+4}", 7.05, y + 0.14, 0.4, 0.22, 8.5, ORANGE, True)
        add_text(s, title, 7.45, y + 0.10, 2.3, 0.25, 9.8, NAVY, True)
        add_text(s, desc, 7.45, y + 0.38, 4.95, 0.35, 8.3, GREY)
        y += 1.0
    # 底部引用
    add_card(s, 0.65, 5.98, 12.05, 0.68, NAVY, NAVY)
    add_text(s, "“数据不是越多越好，而是每一条都能追溯、能解释、能复用。”", 0.95, 6.16, 8.6, 0.3, 12, WHITE, True)
    add_text(s, "谢谢，欢迎提问", 10.15, 6.18, 2.2, 0.28, 10, TEAL, True, PP_ALIGN.RIGHT)
    add_footer(s)
    add_notes(s, "最后总结。我们交付了三样东西：一套可复现的采集流水线，一个 3,981 条岗位、54 条历史的近一年数据集，以及一套带 SHA256 清单的完整性校验。不足也很清楚：行业和技能字段有缺失，历史数据里只有国考汇总行有招录和报名人数，分析维度还可以继续扩展。下一步，我们计划回访详情页补行业、扩充技能词典，并补充省考和院校报录比。我们的原则是：数据不是越多越好，而是每一条都能追溯、能解释、能复用。谢谢大家。")


def main():
    prs = Presentation()
    prs.slide_width = Inches(W)
    prs.slide_height = Inches(H)
    slide1(prs)
    slide2(prs)
    slide3(prs)
    slide4(prs)
    slide5(prs)
    slide6(prs)
    prs.core_properties.title = "从岗位数据到就业洞察"
    prs.core_properties.subject = "Python 数据分析与可视化课程作业"
    prs.core_properties.author = "数据采集与质量校验小组"
    prs.save(OUT)
    print("saved", OUT, OUT.stat().st_size, "slides", len(prs.slides))


if __name__ == "__main__":
    main()
