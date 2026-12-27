# -*- coding: utf-8 -*-
"""深色商务大屏 · 统一视觉主题与 pyecharts 公共组件（角色 D / 第4周）

设计目标
--------
1. 全局统一配色，避免每张图各自配色导致大屏视觉割裂。
2. 所有图表共享同一套 Tooltip / Toolbox / DataZoom / VisualMap 组件配置。
3. 背景透明，便于嵌入自定义 HTML 卡片的深色背景。

被 charts.py 引用，不要在这里写具体图表逻辑。
"""

from pyecharts import options as opts

# ---------------------------------------------------------------------------
# 配色规范（深色商务风）
# ---------------------------------------------------------------------------
BG_DEEP = "#0A1628"        # 大屏主背景
BG_CARD = "#11223B"        # 卡片背景
BG_PANEL = "#0E1B30"       # 面板背景
BORDER = "rgba(90,160,230,0.16)"

TEXT_MAIN = "#E6EDF7"      # 主文字
TEXT_SUB = "#9FB3CC"       # 次文字
TEXT_MUTED = "#6B829E"     # 弱化文字

ACCENT = "#22D3EE"         # 主题强调色（青）
ACCENT2 = "#3B82F6"        # 主题辅色（蓝）

# 统一系列配色：青、蓝、紫、橙、绿、粉、浅蓝、金
SERIES_COLORS = [
    "#22D3EE", "#3B82F6", "#A78BFA", "#F5A524",
    "#34D399", "#F472B6", "#60A5FA", "#FBBF24",
]

# 语义色：中国习惯——上升红、下降绿
UP_RED = "#F05A7E"
DOWN_GREEN = "#34D399"

FONT_FAMILY = "'Microsoft YaHei','PingFang SC','Noto Sans SC',sans-serif"


# ---------------------------------------------------------------------------
# 初始化与标题
# ---------------------------------------------------------------------------
def init_opts(chart_id: str, height: str = "100%") -> opts.InitOpts:
    """统一初始化：透明背景，百分比尺寸，指定 chart_id 便于前端定位。"""
    return opts.InitOpts(
        chart_id=chart_id,
        width="100%",
        height=height,
        bg_color="transparent",
        page_title="就业大屏",
    )


def title_opts(title: str, subtitle: str = "") -> opts.TitleOpts:
    return opts.TitleOpts(
        title=title,
        subtitle=subtitle,
        pos_left="center",
        pos_top="2%",
        title_textstyle_opts=opts.TextStyleOpts(
            color=TEXT_MAIN, font_size=15, font_weight="bold", font_family=FONT_FAMILY
        ),
        subtitle_textstyle_opts=opts.TextStyleOpts(
            color=TEXT_MUTED, font_size=10, font_family=FONT_FAMILY
        ),
    )


def axis_label(color: str = TEXT_SUB, size: int = 10) -> opts.LabelOpts:
    """轴标签用 LabelOpts（pyecharts 2.x 无 AxisLabelOpts 类）。"""
    return opts.LabelOpts(color=color, font_size=size, font_family=FONT_FAMILY)


def axis_line() -> opts.AxisLineOpts:
    return opts.AxisLineOpts(linestyle_opts=opts.LineStyleOpts(color=BORDER))


def split_line() -> opts.SplitLineOpts:
    return opts.SplitLineOpts(
        linestyle_opts=opts.LineStyleOpts(color="rgba(120,160,210,0.10)")
    )


# ---------------------------------------------------------------------------
# 交互组件（任务2 验收点）
# ---------------------------------------------------------------------------
def tooltip(trigger: str = "axis") -> opts.TooltipOpts:
    """悬停提示：深色底、主题色边框、完整文字。"""
    return opts.TooltipOpts(
        is_show=True,
        trigger=trigger,
        background_color=BG_PANEL,
        border_color=ACCENT,
        border_width=1,
        textstyle_opts=opts.TextStyleOpts(color=TEXT_MAIN, font_size=12, font_family=FONT_FAMILY),
        axis_pointer_type="cross",
    )


def toolbox() -> opts.ToolboxOpts:
    """工具箱：数据视图 + 图片下载 + 还原（兼容 pyecharts 1.2.1）。

    1.2.1 没有 ToolBoxFeatureDataViewOpts 等细分类，feature 直接传 ECharts 原生字典。
    """
    return opts.ToolboxOpts(
        is_show=True,
        pos_right="6%",
        pos_top="2%",
        item_size=12,
        feature={
            "dataView": {
                "show": True, "title": "数据视图", "readOnly": False,
                "lang": ["数据视图", "关闭", "刷新"],
                "backgroundColor": BG_PANEL, "textColor": TEXT_MAIN,
                "buttonColor": ACCENT, "buttonTextColor": BG_DEEP,
            },
            "saveAsImage": {
                "show": True, "title": "下载图片", "pixelRatio": 2,
                "backgroundColor": BG_DEEP,
            },
            "restore": {"show": True, "title": "还原"},
        },
        item_gap=10,
    )


def datazoom() -> list:
    """区域缩放：滑块 + 内置滚轮，作用于 x 轴。

    注：pyecharts 2.x 的 DataZoomOpts 不再接受样式类参数（background/filler/handle
    等），这些交给大屏全局 ECharts 主题统一接管；这里只保留功能参数。
    """
    slider = opts.DataZoomOpts(
        is_show=True, type_="slider", xaxis_index=0,
        range_start=0, range_end=100, pos_bottom="2%",
    )
    inside = opts.DataZoomOpts(is_show=True, type_="inside", xaxis_index=0,
                               range_start=0, range_end=100)
    return [slider, inside]


def visual_map(min_: float, max_: float, name: str, colors: list | None = None) -> opts.VisualMapOpts:
    """视觉映射：颜色深浅表示数值大小。"""
    vm = opts.VisualMapOpts(
        min_=min_,
        max_=max_,
        range_text=[name, ""],
        textstyle_opts=opts.TextStyleOpts(color=TEXT_SUB, font_size=10, font_family=FONT_FAMILY),
        range_color=colors or ["#0E2A47", "#155E75", "#0891B2", "#22D3EE", "#F5A524"],
        pos_left="left",
        pos_bottom="10%",
        orient="vertical",
    )
    # pyecharts 1.2.1 的 VisualMapOpts 不支持 is_show/item_width/item_height，直接补原生 ECharts 字段
    vm.opts.update({"show": True, "itemWidth": 10, "itemHeight": 120})
    return vm


def legend_top() -> opts.LegendOpts:
    return opts.LegendOpts(
        is_show=True, pos_top="15%", pos_left="center",
        textstyle_opts=opts.TextStyleOpts(color=TEXT_SUB, font_size=10, font_family=FONT_FAMILY),
    )


def grid(left: str = "8%", right: str = "6%", top: str = "22%", bottom: str = "16%") -> dict:
    """返回 ECharts grid 原生字典。

    pyecharts 2.x 的 set_global_opts() 不再接受 grid_opts，需通过底层
    chart.options.update(grid=...) 设置，本函数返回的就是可直接写入的字典。
    """
    return {
        "left": left, "right": right, "top": top, "bottom": bottom,
        "containLabel": True,
    }


def apply_grid(chart, grid_dict: dict):
    """把 grid 字典写入 chart 的 option（供各 build_* 收尾调用）。"""
    chart.options.update(grid=grid_dict)
    return chart
