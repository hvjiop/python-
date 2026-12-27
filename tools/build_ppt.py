# -*- coding: utf-8 -*-
"""生成最终答辩 PPT：report/就业市场数据分析_答辩.pptx（16:9，12 页）。"""
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "report" / "就业市场数据分析_答辩.pptx"
SHOTS = ROOT / "report" / "screenshots"

BG = RGBColor(0x0B, 0x1F, 0x33)
PANEL = RGBColor(0x12, 0x30, 0x4A)
PANEL2 = RGBColor(0x15, 0x3B, 0x55)
ACCENT = RGBColor(0x22, 0xD3, 0xEE)
TEXT = RGBColor(0xF4, 0xF7, 0xFB)
MUTED = RGBColor(0xA9, 0xBF, 0xD4)
GOLD = RGBColor(0xF5, 0xA5, 0x24)
GREEN = RGBColor(0x34, 0xD3, 0x99)
RED = RGBColor(0xF8, 0x71, 0x71)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
DARKTX = RGBColor(0x0B, 0x1F, 0x33)

FONT = "Microsoft YaHei"
prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)
BLANK = prs.slide_layouts[6]


def set_run(run, size=16, color=TEXT, bold=False, italic=False):
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = color
    run.font.name = FONT
    rPr = run._r.get_or_add_rPr()
    ea = rPr.find(qn("a:ea"))
    if ea is None:
        ea = rPr.makeelement(qn("a:ea"), {})
        rPr.append(ea)
    ea.set("typeface", FONT)


def add_text(slide, x, y, w, h, text, size=16, color=TEXT, bold=False,
             align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, line_spacing=1.15, space_after=4):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Inches(0.04)
    tf.margin_top = tf.margin_bottom = Inches(0.02)
    lines = text.split("\n") if isinstance(text, str) else text
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = line_spacing
        p.space_after = Pt(space_after)
        r = p.add_run()
        r.text = line
        set_run(r, size, color, bold)
    return tb


def add_rect(slide, x, y, w, h, fill=PANEL, line=None, radius=False, line_w=1.0, transparency=0):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE
    shp = slide.shapes.add_shape(shape_type, Inches(x), Inches(y), Inches(w), Inches(h))
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill
    if transparency:
        # python-pptx 无直接透明度 API，置空透明度保持稳定
        pass
    if line is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = line
        shp.line.width = Pt(line_w)
    shp.shadow.inherit = False
    if radius:
        try:
            shp.adjustments[0] = 0.08
        except Exception:
            pass
    return shp


def new_slide(title=None, eyebrow=None, page=None):
    s = prs.slides.add_slide(BLANK)
    bg = s.background.fill
    bg.solid()
    bg.fore_color.rgb = BG
    if title:
        if eyebrow:
            add_text(s, 0.6, 0.28, 9.5, 0.3, eyebrow, 10, ACCENT, True)
            add_text(s, 0.6, 0.55, 11.2, 0.62, title, 24, WHITE, True)
        else:
            add_text(s, 0.6, 0.42, 11.2, 0.62, title, 25, WHITE, True)
        add_rect(s, 0.6, 1.18, 0.85, 0.05, ACCENT)
    add_text(s, 0.6, 7.05, 7.0, 0.25, "就业市场数据分析与可视化 · Python 数据分析与可视化课程大作业", 8.5, MUTED)
    if page:
        add_text(s, 11.7, 7.05, 1.05, 0.25, f"{page:02d} / 12", 8.5, MUTED, align=PP_ALIGN.RIGHT)
    return s


def add_image_fit(slide, img_path, x, y, w, h, border=True):
    pic = slide.shapes.add_picture(str(img_path), Inches(x), Inches(y), width=Inches(w), height=Inches(h))
    if border:
        pic.line.color.rgb = RGBColor(0x1E, 0x4A, 0x66)
        pic.line.width = Pt(1)
    return pic


def add_pic_ratio(slide, img_path, x, y, max_w, max_h, border=True):
    from PIL import Image
    iw, ih = Image.open(img_path).size
    ratio = iw / ih
    w = max_w
    h = w / ratio
    if h > max_h:
        h = max_h
        w = h * ratio
    px = x + (max_w - w) / 2
    py = y + (max_h - h) / 2
    return add_image_fit(slide, img_path, px, py, w, h, border)


def add_kpi(slide, x, y, w, h, value, label, note="", color=ACCENT, vsize=26, lsize=12):
    add_rect(slide, x, y, w, h, PANEL, RGBColor(0x1E, 0x4A, 0x66), radius=True)
    add_text(slide, x + 0.16, y + 0.12, w - 0.3, 0.5, value, vsize, color, True)
    add_text(slide, x + 0.16, y + 0.62, w - 0.3, 0.3, label, lsize, TEXT, True)
    if note:
        add_text(slide, x + 0.16, y + 0.92, w - 0.3, h - 0.98, note, 9, MUTED)


def add_bullets(slide, x, y, w, h, items, size=14, color=TEXT, bullet_color=ACCENT, spacing=8):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.03)
    for i, item in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(spacing)
        p.line_spacing = 1.25
        r0 = p.add_run()
        r0.text = "● "
        set_run(r0, max(size - 4, 8), bullet_color, True)
        if isinstance(item, tuple):
            head, rest = item
            r1 = p.add_run()
            r1.text = head
            set_run(r1, size, WHITE, True)
            r2 = p.add_run()
            r2.text = rest
            set_run(r2, size, color, False)
        else:
            r1 = p.add_run()
            r1.text = item
            set_run(r1, size, color, False)
    return tb


def add_table(slide, x, y, w, h, data, col_widths=None, header=True, font_size=11,
              header_fill=RGBColor(0x15, 0x4A, 0x63), row_fills=(PANEL, PANEL2)):
    rows, cols = len(data), len(data[0])
    tbl_shape = slide.shapes.add_table(rows, cols, Inches(x), Inches(y), Inches(w), Inches(h))
    tbl = tbl_shape.table
    if col_widths:
        total = sum(col_widths)
        for i, cw in enumerate(col_widths):
            tbl.columns[i].width = Inches(w * cw / total)
    for r in range(rows):
        for c in range(cols):
            cell = tbl.cell(r, c)
            cell.margin_left = cell.margin_right = Inches(0.08)
            cell.margin_top = cell.margin_bottom = Inches(0.04)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.fill.solid()
            if header and r == 0:
                cell.fill.fore_color.rgb = header_fill
            else:
                cell.fill.fore_color.rgb = row_fills[(r - (1 if header else 0)) % 2]
            tf = cell.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT
            run = p.add_run()
            run.text = str(data[r][c])
            set_run(run, font_size, WHITE if (header and r == 0) else TEXT, bold=(header and r == 0))
    tbl.first_row = header
    return tbl


def add_notes(slide, text):
    slide.notes_slide.notes_text_frame.text = text


# ---------------- 1 封面 ----------------
s = prs.slides.add_slide(BLANK)
bg = s.background.fill
bg.solid()
bg.fore_color.rgb = BG
add_rect(s, 0, 0, 0.22, 7.5, ACCENT)
add_rect(s, 0.95, 1.15, 11.4, 5.3, PANEL, RGBColor(0x1E, 0x4A, 0x66), radius=True)
add_text(s, 1.45, 1.55, 9.5, 0.35, "PYTHON 数据分析与可视化 · 课程大作业答辩", 12, ACCENT, True)
add_text(s, 1.45, 2.05, 10.4, 1.0, "就业市场数据分析与可视化", 40, WHITE, True)
add_text(s, 1.45, 3.05, 10.4, 0.55, "基于 3,803 条招聘岗位的区域薪资、技能需求与双期变化分析", 18, RGBColor(0xCF, 0xE8, 0xF5))
add_rect(s, 1.45, 3.78, 1.3, 0.06, ACCENT)
add_text(s, 1.45, 4.05, 10.2, 0.9,
         "选题方向 A：区域就业市场与薪资竞争力分析\n"
         "团队角色：A 项目经理 & 数据架构 · B 数据采集工程师 · C 数据清洗与分析工程师 · D 可视化与前端工程师",
         13, TEXT, line_spacing=1.35)
add_text(s, 1.45, 5.35, 10.2, 0.45,
         "数据基线：3,803 条岗位 · 105 座城市 · 54 条历史  |  交付：PDF 报告 · 离线大屏 · FastAPI 联动看板 · 答辩 PPT",
         11.5, MUTED)
add_text(s, 1.45, 6.0, 10.2, 0.3, "2026-12-27　|　对应接口契约 v2.0 / 数字对账表", 10, MUTED)
add_notes(s, "各位老师好，我们是就业市场数据分析与可视化项目组。我们的数据基线是 3,803 条清洗岗位和 54 条历史记录，今天从数据、口径、发现、局限与复现五个方面汇报。")

# ---------------- 2 项目概览 ----------------
s = new_slide("项目概览：一组基线数字与四类交付", "OVERVIEW", 2)
kpis = [
    ("3,803", "清洗后岗位总数", "流水线去重剔除 178 条；processed 多 1 行已定位", ACCENT),
    ("1,843", "全职月薪样本", "mohrss 月薪岗；平均 5,807.23 元/月", GOLD),
    ("1,768", "实习日薪样本", "shixiseng 日薪岗；中位数 175 元/天", GREEN),
    ("105", "有效城市数", "另有历史记录 54 条（近一年 18 条）", ACCENT),
]
for i, (v, l, n, c) in enumerate(kpis):
    add_kpi(s, 0.6 + i * 3.08, 1.5, 2.9, 1.62, v, l, n, c, vsize=27, lsize=11.5)
add_text(s, 0.6, 3.35, 12.1, 0.35, "四类可复现交付物", 16, WHITE, True)
cards = [
    ("数据与代码", "spider.py / src/clean / src/analysis / src/dashboard\nclean_data.csv 3,803 × 59；9 个 agg + KPI\nrun_all.ps1 一键离线 11 步"),
    ("可视化", "离线单文件大屏：9 图 + 4 KPI（断网可用）\nFastAPI 程序版：多维筛选联动 + 9 图 API\nWS /ws/realtime 为演示原型（如实标注）"),
    ("文档与报告", "PDF 报告 21 页（封面/目录/页码）\n接口契约 v2.0 · 数字对账表 30 项\nAI 协作日志 3 个真实案例 · 合规/PII"),
    ("答辩与交付", "答辩 PPT（本文件）+ 逐页讲稿 + 15 问答\n最终交付 zip（不含 .git）\nD-06 演示视频缺口已在包内如实声明"),
]
for i, (h, body) in enumerate(cards):
    x = 0.6 + i * 3.08
    add_rect(s, x, 3.78, 2.9, 2.55, PANEL, RGBColor(0x1E, 0x4A, 0x66), radius=True)
    add_rect(s, x, 3.78, 2.9, 0.06, ACCENT)
    add_text(s, x + 0.16, 3.93, 2.58, 0.35, h, 13.5, ACCENT, True)
    add_text(s, x + 0.16, 4.35, 2.6, 1.85, body, 9.6, TEXT, line_spacing=1.35, space_after=5)
add_notes(s, "先看基线：3,803 条清洗岗位，全职月薪 1,843 条，实习日薪 1,768 条，有效城市 105 座。右侧是四类交付：代码数据、可视化、文档合规、答辩交付；所有数字经对账表与契约校验。")

# ---------------- 3 数据来源与流水线 ----------------
s = new_slide("数据来源与可复现流水线", "DATA PIPELINE", 3)
add_text(s, 0.6, 1.42, 5.8, 0.3, "四个来源批次（流水线去重 178 条 → 3,803）", 14, WHITE, True)
src_rows = [
    ["来源批次", "清洗后", "类型/说明"],
    ["shixiseng 2026-12 新采", "1,175", "实习日薪；有 URL/发布日期"],
    ["shixiseng 2026W1 归档", "785", "双期基期；发布日期全缺"],
    ["mohrss 2026W1", "1,040", "月薪；无 URL、学历未标注"],
    ["mohrss 2026W1_strat", "803", "月薪补充；同上"],
    ["历史数据（考学）", "54", "近一年 18；宏观参照"],
]
add_table(s, 0.6, 1.82, 5.7, 2.4, src_rows, [2.2, 0.8, 2.7], font_size=10.2)
add_rect(s, 0.6, 4.45, 5.7, 1.95, PANEL, RGBColor(0x1E, 0x4A, 0x66), radius=True)
add_text(s, 0.78, 4.58, 5.3, 0.3, "关键处理", 12.5, ACCENT, True)
add_bullets(s, 0.78, 4.92, 5.35, 1.4, [
    ("去重：", "合并后剔除 178 条得到 3,803；processed 3,804 与 clean 差 1 行 mohrss:81850947 已定位"),
    ("分型：", "daily 1,768 / monthly 1,843 / negotiable 191 / unknown 1，日薪月薪绝不混算"),
    ("采集：", "公开页面、单线程、1.0–1.8s 延时、不绕登录/验证码、不采个人简历"),
], size=10.5, spacing=4)
add_text(s, 6.55, 1.42, 6.15, 0.3, "一键离线复现：run_all.ps1 -SkipCrawl（11 步）", 14, WHITE, True)
steps = [
    "① qc.py 质检 → ② build_sqlite.py 中间库 → ③ organize_recent_data.py（cutoff 2025-12-04）",
    "④ format_data_tables.py → ⑤ verify_data_integrity.py（25 PASS / fatal=0）",
    "⑥ src/clean/clean.py → ⑦ src/analysis/stats.py（9 agg + KPI）",
    "⑧ build_dashboard（离线大屏 9 图 + 单图导出）",
    "⑨ verify_contract.py（54 通过 / 0 失败）→ ⑩ compileall → ⑪ unittest（10 通过）",
]
for i, st in enumerate(steps):
    add_rect(s, 6.55, 1.85 + i * 0.66, 6.15, 0.52, PANEL if i % 2 == 0 else PANEL2, RGBColor(0x1E, 0x4A, 0x66), radius=True)
    add_text(s, 6.7, 1.95 + i * 0.66, 5.9, 0.35, st, 10.2, TEXT)
add_rect(s, 6.55, 5.25, 6.15, 1.2, RGBColor(0x3A, 0x2A, 0x12), GOLD, radius=True)
add_text(s, 6.72, 5.36, 5.85, 1.0,
         "如实披露：raw manifest / crawl_config / 请求日志 / verify_shots 目前缺失或未入库（B-01）；source_url 仅覆盖 51.5%，mohrss 1,843 条全空，不编造。",
         10.2, RGBColor(0xFB, 0xE3, 0xB0), line_spacing=1.3)
add_notes(s, "数据来自四个批次：实习僧新采集 1,175 条、归档 W1 785 条、公共招聘网两个批次 1,843 条、历史 54 条。合并后清洗去重 178 条，得到 3,803 条。右侧是 11 步离线全链路，每一步失败即停。需要坦诚说明：采集证据链（manifest、日志、截屏）目前缺失，已列为 B-01 整改项。")

# ---------------- 4 清洗与质控 ----------------
s = new_slide("清洗与质控：把口径做成可测的闸门", "QUALITY GATE", 4)
q_rows = [
    ["检查项", "结果", "处置/说明"],
    ["clean_data 规模", "3,803 行 × 59 列", "唯一分析源；PII 扫描 18 组字段 0 命中"],
    ["契约校验 verify_contract", "54 通过 / 0 失败", "chart8 单位、chart5 3,793+10=3,803 断言"],
    ["完整性 verify_data_integrity", "25 PASS / fatal=0", "已知异常 2 行薪资保留并标记"],
    ["回归测试 unittest", "10 项全部通过", "数据形状/KPI/agg/大屏/API/WS 首帧"],
    ["缺失：publish_date", "785 行（20.64%）", "W1 归档全缺；双期仅描述性对比"],
    ["缺失：job_category", "51.8%", "热力图仅样本内 Top 组合"],
    ["描述编码残留", "46 行（xff0c; 20 行）", "已登记 B-02/C-02 修复；QC 规则补齐"],
    ["collected_at 混用格式", "2,628 / 1,175", "T 与空格两格式；待 C-02 统一"],
    ["来源 URL 覆盖", "51.5%（1,960/3,803）", "mohrss 全空；溯源等级如实下调"],
]
add_table(s, 0.6, 1.45, 7.4, 4.95, q_rows, [2.15, 1.55, 3.7], font_size=10.2)
add_kpi(s, 8.3, 1.45, 4.4, 1.35, "3,803 × 59", "唯一分析源 clean_data.csv", "处理：去重/分型/派生字段/异常标记（不静默删除）", ACCENT, vsize=24, lsize=11)
add_rect(s, 8.3, 3.0, 4.4, 3.4, PANEL, RGBColor(0x1E, 0x4A, 0x66), radius=True)
add_text(s, 8.48, 3.14, 4.05, 0.32, "本轮修复的真实问题", 13, GOLD, True)
add_bullets(s, 8.48, 3.55, 4.05, 2.7, [
    ("pandas 2.3.3：", "Categorical 列 fillna 报 TypeError，转 object 后修复并锁定版本"),
    ("pyecharts 1.2.1：", "2.x API 失效、词云 girdSize/textStyle 异常、散点丢点，逐项兼容"),
    ("口径不一致：", "顶栏旧硬编码→动态 3,803；chart8 拆分 % 与 pp；来源趋势全职 n=1,843"),
], size=10.4, bullet_color=GOLD, spacing=8)
add_notes(s, "质控不靠口头保证：契约 54 项、完整性 25 项、回归测试 10 项都是可执行命令。右侧是三个真实排错：pandas Categorical 崩溃、pyecharts 1.2.1 兼容、口径不一致。已知问题没有隐藏，46 行编码残留等都在表中。")

# ---------------- 5 双期对比 ----------------
s = new_slide("双期对比：放量 +49.68%，均薪 −9.49%，AI 提及 +4.63pp", "TWO-WAVE COMPARE", 5)
add_pic_ratio(s, SHOTS / "fig_chart8.png", 0.55, 1.45, 6.55, 4.3)
rows = [
    ["指标", "W1→W2", "变化", "单位"],
    ["岗位数", "785→1,175", "+49.68%", "%"],
    ["日薪均值", "210.19→190.24", "−9.49%", "%"],
    ["日薪中位数", "175→165", "−5.71%", "%"],
    ["AI 岗位占比", "41.66→42.55", "+0.89", "pp"],
    ["AI 技能占比", "35.80→40.43", "+4.63", "pp"],
    ["Python 占比", "29.17→13.11", "−16.06", "pp"],
    ["一线占比", "74.27→70.38", "−3.89", "pp"],
    ["平均技能数", "4.94→3.55", "−28.14%", "%"],
]
add_table(s, 7.35, 1.45, 5.35, 3.55, rows, [1.55, 1.85, 1.15, 0.6], font_size=10.4)
add_rect(s, 7.35, 5.15, 5.35, 1.25, RGBColor(0x3A, 0x2A, 0x12), GOLD, radius=True)
add_text(s, 7.5, 5.25, 5.05, 1.05,
         "口径红线：百分点差写 pp，相对变化写 %。W1 为归档样本、publish_date 全缺，两期非同一岗位面板，仅作描述性对比，不能推断薪资下降或 Python 需求萎缩。",
         10.0, RGBColor(0xFB, 0xE3, 0xB0), line_spacing=1.3)
add_notes(s, "双期对比 W1 785 条到 W2 1,175 条：岗位数 +49.68%，但日薪均值 −9.49%；AI 岗位占比 +0.89 个百分点、人工智能技能 +4.63 个百分点、Python −16.06 个百分点。强调单位：pp 不是 %。更关键的是两期不是同一批岗位，W1 没有发布日期，因此只做描述性比较。")

# ---------------- 6 大屏总览 ----------------
s = new_slide("交互式可视化：离线大屏 9 图 + 4 KPI", "DASHBOARD", 6)
add_pic_ratio(s, SHOTS / "大屏全览.png", 0.5, 1.38, 7.2, 5.55)
add_rect(s, 7.95, 1.45, 4.8, 2.35, PANEL, RGBColor(0x1E, 0x4A, 0x66), radius=True)
add_text(s, 8.12, 1.58, 4.45, 0.3, "图表类型覆盖（6 类以上）", 13, ACCENT, True)
add_bullets(s, 8.12, 1.95, 4.45, 1.75, [
    "柱状（学历）/ 箱线（城市，日&月薪）",
    "散点（经验）/ 热力（城市×行业）",
    "地图 choropleth / 词云 / 折线 / 双期横向柱",
], size=10.8, spacing=4)
add_rect(s, 7.95, 3.95, 4.8, 2.95, PANEL, RGBColor(0x1E, 0x4A, 0x66), radius=True)
add_text(s, 8.12, 4.08, 4.45, 0.3, "交互与工程事实", 13, ACCENT, True)
add_bullets(s, 8.12, 4.45, 4.45, 2.3, [
    ("交互：", "Tooltip / Toolbox 数据视图 / VisualMap / DataZoom / 图例；程序版支持城市、学历、类别、AI 联动筛选"),
    ("静态：", "单文件 1.76MB 内嵌 ECharts、词云插件、中国地图，断网可开"),
    ("如实说明：", "WS /ws/realtime 为演示原型（±3 随机抖动），非真实流计算，C-06/D-02 整改"),
], size=10.2, spacing=6)
add_notes(s, "这是离线单文件大屏，9 张图加 4 张 KPI。交互包括 Tooltip、数据视图、VisualMap、DataZoom，程序版还可以按城市、学历、岗位类别筛选。需要主动说明：WebSocket 实时接口目前是演示原型，有随机抖动，不是真实流计算，我们已在契约、报告里标注，不会说成生产级实时系统。")

# ---------------- 7 核心发现 1 ----------------
s = new_slide("发现① 学历溢价明确；月薪样本高度偏湖北", "FINDINGS 1/3", 7)
add_pic_ratio(s, SHOTS / "fig_chart1.png", 0.5, 1.4, 6.15, 3.3)
add_pic_ratio(s, SHOTS / "fig_chart2b.png", 6.75, 1.4, 6.1, 3.3)
add_rect(s, 0.55, 4.92, 5.9, 1.85, PANEL, RGBColor(0x1E, 0x4A, 0x66), radius=True)
add_text(s, 0.72, 5.03, 5.55, 0.3, "学历 × 实习日薪（daily，四类 n=1,767）", 12.5, ACCENT, True)
add_text(s, 0.72, 5.38, 5.55, 1.3,
         "硕士中位 225 元/天 vs 本科 175 元/天，+50 元/天（+28.6%）；均值 259.81 vs 197.13。\n"
         "本科占样本 62.7%；未控制岗位类别，不能把差异全归因于学历。另有 1 条博士未纳入四类展示。",
         10.6, TEXT, line_spacing=1.35)
add_rect(s, 6.75, 4.92, 6.0, 1.85, PANEL, RGBColor(0x1E, 0x4A, 0x66), radius=True)
add_text(s, 6.92, 5.03, 5.65, 0.3, "城市 × 全职月薪 Top10（mohrss）", 12.5, GOLD, True)
add_text(s, 6.92, 5.38, 5.65, 1.3,
         "荆州 314、黄冈 91、襄阳 81、武汉 65… Top10 中 9 城位于湖北；荆州 p50=4,500、黄冈/武汉/黄石/孝感 p50=6,000。\n"
         "仅作样本内描述，不可外推全国城市月薪排名；日薪与月薪分型统计、不混算。",
         10.6, TEXT, line_spacing=1.35)
add_notes(s, "学历上，硕士实习日薪中位数 225 元，本科 175 元，高 28.6%；但样本以本科为主、岗位类别未控制。城市月薪 Top10 里有 9 个在湖北，所以右边这张图只做样本内描述，不能回答全国哪个城市月薪最高。")

# ---------------- 8 核心发现 2 ----------------
s = new_slide("发现② 经验要求在实习市场不显著；AI 技能最突出", "FINDINGS 2/3", 8)
add_pic_ratio(s, SHOTS / "fig_chart3.png", 0.5, 1.4, 6.15, 3.3)
add_pic_ratio(s, SHOTS / "fig_chart6.png", 6.75, 1.4, 6.1, 3.3)
add_rect(s, 0.55, 4.92, 5.9, 1.85, PANEL, RGBColor(0x1E, 0x4A, 0x66), radius=True)
add_text(s, 0.72, 5.03, 5.55, 0.3, "经验 × 实习日薪（有标注样本 n=343）", 12.5, ACCENT, True)
add_text(s, 0.72, 5.38, 5.55, 1.3,
         "在校/实习 201.29 元/天（n=122）vs 经验优先 196.44 元/天（n=221）；均值差 4.85 元/天。\n"
         "置换检验 p=0.68，差异不显著；但仅限有经验标注的日薪样本，不能推广到全职。",
         10.6, TEXT, line_spacing=1.35)
add_rect(s, 6.75, 4.92, 6.0, 1.85, PANEL, RGBColor(0x1E, 0x4A, 0x66), radius=True)
add_text(s, 6.92, 5.03, 5.65, 0.3, "高频技能词云（多标签，Top50/CSV 60 项）", 12.5, GOLD, True)
add_text(s, 6.92, 5.38, 5.65, 1.3,
         "人工智能 773（20.33%）、视频剪辑 449、Python 384、数据分析 364、测试 348、Excel 342；大模型 244；AI+大模型 1,017 次。\n"
         "AI 相关岗位占比 22.43%（853/3,803，词典宽口径，人工验证待 C-04）；多标签占比不可相加。",
         10.6, TEXT, line_spacing=1.35)
add_notes(s, "经验与日薪：两组均值只差 4.85 元，p=0.68，不显著。技能需求上，人工智能出现 773 次，占全部岗位 20.33%，大模型 244 次；AI 相关岗位宽口径 22.43%。注意这是多标签提及率与词典口径，尚未人工标注精确率，汇报时不夸大。")

# ---------------- 9 核心发现 3 ----------------
s = new_slide("发现③ 岗位集中于直辖市/湖北；考研线 9 涨 3 跌 2 平", "FINDINGS 3/3", 9)
add_pic_ratio(s, SHOTS / "fig_chart5.png", 0.5, 1.4, 6.15, 3.3)
add_pic_ratio(s, SHOTS / "fig_chart7.png", 6.75, 1.4, 6.1, 3.3)
add_rect(s, 0.55, 4.92, 5.9, 1.85, PANEL, RGBColor(0x1E, 0x4A, 0x66), radius=True)
add_text(s, 0.72, 5.03, 5.55, 0.3, "省级岗位分布（31 省合计 3,793）", 12.5, ACCENT, True)
add_text(s, 0.72, 5.38, 5.55, 1.3,
         "湖北 908（23.88%）、上海 678、北京 569、广东 269、江苏 204；剔除全国 7 + 香港 3 = 10 条，3,793+10=3,803 已对账。\n"
         "湖北偏高受月薪源地域结构影响，不代表全国吸引力排名；地图仅课堂演示，公开/商用须替换合规审图号数据。",
         10.6, TEXT, line_spacing=1.35)
add_rect(s, 6.75, 4.92, 6.0, 1.85, PANEL, RGBColor(0x1E, 0x4A, 0x66), radius=True)
add_text(s, 6.92, 5.03, 5.65, 0.3, "2025→2026 考研国家线（14 学科，A/B 类）", 12.5, GOLD, True)
add_text(s, 6.92, 5.38, 5.65, 1.3,
         "9 涨 3 跌 2 平，平均 +1.5 分；哲学 321→326、历史 336→341、文学 351→354、教育学 341→347；农学 245→240、法学 323→321。\n"
         "CSV 落盘两年（28 行）；五年趋势叙述见统计结论，需补历史数据才能完整复现。",
         10.6, TEXT, line_spacing=1.35)
add_notes(s, "地域上，湖北 908、上海 678、北京 569，地图合计 3,793，是因为剔除了全国 7 条和香港 3 条，与总量 3,803 对账一致。湖北偏高跟月薪源结构有关，不能说湖北吸引力全国第一。考研线 14 个学科 9 涨 3 跌 2 平，平均 +1.5 分。")

# ---------------- 10 结论与建议 ----------------
s = new_slide("结论、建议与边界", "CONCLUSION", 10)
cols = [
    ("对求职者 / 学生", ACCENT, [
        "学历分层明显：硕士较本科实习日薪中位 +28.6%，但需结合岗位类别与读研机会成本",
        "优先补齐高提及技能：人工智能、Python、数据分析、测试、Excel",
        "经验优先实习未显示显著溢价（p=0.68），不必因“无经验”过度焦虑，但样本仅 343 条日薪岗",
    ]),
    ("对高校 / 就业指导", GREEN, [
        "按技能簇组织课程：AI/数据簇（AI、大模型、Python、数据分析、测试、Excel）+ 内容运营簇（视频剪辑、市场营销、策划）",
        "月薪样本偏湖北，做地区就业指导时必须先看数据覆盖，不能直接横向排名",
        "加强数据素养：区分提及率/必需率、描述性对比与因果结论",
    ]),
    ("对项目后续", GOLD, [
        "证据链：补 raw manifest/日志/截屏/crawl_config/source_url（B-01/B-03）",
        "质量：修复 46 行编码残留、时间格式、去重 3,804/3,803 规则统一（B-02/C-02）",
        "分析与实时：AI 词表人工 Precision/Recall（C-04）；真实流计算引擎（C-06/D-02）；补 2–3 分钟演示视频（D-06）",
    ]),
]
for i, (h, color, items) in enumerate(cols):
    x = 0.6 + i * 4.1
    add_rect(s, x, 1.42, 3.85, 4.2, PANEL, RGBColor(0x1E, 0x4A, 0x66), radius=True)
    add_rect(s, x, 1.42, 3.85, 0.07, color)
    add_text(s, x + 0.18, 1.62, 3.5, 0.35, h, 14.5, color, True)
    add_bullets(s, x + 0.18, 2.08, 3.5, 3.4, items, size=10.8, bullet_color=color, spacing=8)
add_rect(s, 0.6, 5.82, 12.15, 0.95, RGBColor(0x3A, 0x2A, 0x12), GOLD, radius=True)
add_text(s, 0.78, 5.94, 11.8, 0.75,
         "必须说清的边界：观察性、非因果；样本不代表全国；mohrss 无 source_url、W1 无发布日期；双期非同一岗位面板；WS 为演示原型（随机抖动）；地图缺审图号、词云许可文本待补。",
         11.2, RGBColor(0xFB, 0xE3, 0xB0), line_spacing=1.3)
add_notes(s, "结论分三层：求职者层面，学历溢价明确、技能优先、经验不显著；高校层面按技能簇做指导，但先看样本覆盖；项目后续是证据链、质量修复、AI 词表人工验证和真实流计算。底部是我们的边界声明，答辩中不会回避。")

# ---------------- 11 复现与协作 ----------------
s = new_slide("可复现与真实协作：让每个数字可重算", "REPRODUCIBILITY & TEAMWORK", 11)
add_rect(s, 0.6, 1.42, 6.0, 5.35, PANEL, RGBColor(0x1E, 0x4A, 0x66), radius=True)
add_text(s, 0.78, 1.56, 5.6, 0.32, "一键复现与质量闸门", 14, ACCENT, True)
add_text(s, 0.78, 1.95, 5.6, 2.1,
         "python -m pip install -r requirements.txt\n"
         "powershell -ExecutionPolicy Bypass -File .\\run_all.ps1 -SkipCrawl\n"
         "python src/analysis/verify_contract.py    # 54 通过 / 0 失败\n"
         "python -m unittest discover -s tests -v   # 10 项通过\n"
         "python tools/check_links.py               # 相对链接 missing=0\n"
         "python tools/pii_scan.py                  # PII 命中 0",
         10.4, RGBColor(0xD5, 0xF3, 0xFB), line_spacing=1.45)
add_text(s, 0.78, 4.2, 5.6, 0.3, "依赖锁定与环境", 13, WHITE, True)
add_bullets(s, 0.78, 4.58, 5.6, 1.9, [
    ("锁定：", "pyecharts==1.2.1、pandas==2.3.3、fastapi==0.143.0、uvicorn==0.54.0 等（requirements + lock）"),
    ("本地实测：", "Python 3.14.3；离线全链路 11 步退出码 0，本机实测 32–152 秒（最新 152.3 秒，随环境波动）；另含 CDP 截图与 PDF 导出脚本"),
    ("安全/边界：", "PII 0 命中；无 .env 密钥；.gitignore 排除 db、缓存与日志"),
], size=10.4, spacing=6)
add_rect(s, 6.85, 1.42, 5.9, 2.55, PANEL, RGBColor(0x1E, 0x4A, 0x66), radius=True)
add_text(s, 7.02, 1.56, 5.55, 0.32, "Git 历史贡献（真实统计）", 14, ACCENT, True)
git_rows = [
    ["作者", "提交数", "主要产出"],
    ["buzhidaonie2（B 采集/流水线/骨架）", "15", "spider、raw/processed、质检、DDL/MANIFEST、初版 PPT"],
    ["role-d（D 可视化）", "3", "src/dashboard、大屏/程序版、README 章节"],
    ["role-c（C 清洗分析）", "1", "src/clean、src/analysis、统计结论文档"],
    ["A（本轮整改，hvjiop）", "本轮", "A-01~A-08：契约/对账/报告/PPT/AI 日志/合规/复现/交付包"],
]
add_table(s, 7.02, 1.95, 5.55, 1.85, git_rows, [2.35, 0.55, 2.65], font_size=9.0)
add_rect(s, 6.85, 4.12, 5.9, 2.65, PANEL, RGBColor(0x1E, 0x4A, 0x66), radius=True)
add_text(s, 7.02, 4.25, 5.55, 0.32, "AI 协作日志：3 个真实排错案例（不美化）", 13.5, GOLD, True)
add_bullets(s, 7.02, 4.65, 5.55, 2.0, [
    ("pandas：", "Categorical fillna 报 TypeError → 转 object 修复并锁版本、补回归测试"),
    ("pyecharts 1.2.1：", "2.x API 失效 + 词云 girdSize/textStyle 异常 + 散点丢点 → 逐项兼容并 CDP 截图验证"),
    ("真实性审计：", "AI 只查 \\ufffd 漏 46 行转义残留；WS 随机抖动伪装实时 → 如实披露并建整改项"),
], size=10.0, bullet_color=GOLD, spacing=6)
add_notes(s, "可复现性方面，一条 run_all.ps1 -SkipCrawl 离线 11 步全部退出码 0，本机实测 32 到 152 秒（最新一次 152.3 秒，随环境波动），契约 54 项、单测 10 项、PII 0 命中。协作方面，历史提交 19 次：B 15 次、D 3 次、C 1 次，本轮 A 整改提交见贡献说明。AI 协作日志记录了三个真实踩坑：pandas、pyecharts 1.2.1 和真实性审计。")

# ---------------- 12 结束页 ----------------
s = new_slide(None, None, None)
add_rect(s, 0, 0, 0.22, 7.5, ACCENT)
add_text(s, 1.0, 1.65, 11.2, 0.4, "THANK YOU · 欢迎提问", 13, ACCENT, True)
add_text(s, 1.0, 2.15, 11.2, 1.1, "让每个数字可重算，让每条结论有边界", 38, WHITE, True)
add_rect(s, 1.0, 3.5, 1.3, 0.06, ACCENT)
add_text(s, 1.0, 3.8, 11.2, 0.8,
         "交付索引：report/就业市场数据分析报告.pdf · report/就业市场分析大屏.html · 就业市场数据分析_答辩.pptx\n"
         "docs/数字对账表.md · docs/AI协作日志.md · docs/答辩问答手册.md · 就业市场数据分析与可视化_最终交付包.zip",
         12.5, MUTED, line_spacing=1.45)
add_text(s, 1.0, 5.0, 11.2, 0.4, "答辩即问即答要点：3,803 / 1,843 / 1,768 / 105；+28.6%；20.33%；p=0.68；pp 与 % 不混用；WS 为演示原型；视频缺口已如实声明", 11, RGBColor(0xCF, 0xE8, 0xF5))
add_text(s, 1.0, 7.05, 10, 0.25, "就业市场数据分析与可视化 · Python 数据分析与可视化课程大作业 · 2026-12-27", 8.5, MUTED)
add_notes(s, "我们的汇报到这里，核心数字和边界都可在报告、对账表与问答手册中查到。欢迎老师提问。")

prs.save(OUT)
print(f"PPT saved: {OUT} ({OUT.stat().st_size/1024:.1f} KB), slides={len(prs.slides)}")
