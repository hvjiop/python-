# -*- coding: utf-8 -*-
"""8 张 pyecharts 图表构建函数（角色 D / 第4周 · 任务1+任务2）

每对应一个分析维度，类型覆盖：柱状 / 箱线 / 散点 / 热力 / 地图 / 词云 / 折线 / 双期对比。
数据源一律来自 data_loader（即 C 角色产出），本模块只负责呈现与交互。

每个 build_* 函数返回一个 pyecharts Chart 对象，便于：
    - 单独 render 出图表用于"核心图表代码截图"
    - 被 build_dashboard.py 汇总进大屏
"""

from pyecharts.charts import Bar, Boxplot, HeatMap, Line, Map, Scatter, WordCloud
from pyecharts import options as opts
from pyecharts.commons.utils import JsCode

from . import data_loader as dl
from . import theme as T


def build_chart1_edu_salary():
    """维度①：学历 × 日薪 —— 柱状图（均值+中位数双系列）+ 样本量标注。"""
    df = dl.load_edu_salary()
    cats = df["education"].tolist()
    c = (
        Bar(init_opts=T.init_opts("chart1_edu_salary"))
        .add_xaxis(cats)
        .add_yaxis("日薪均值", df["salary_avg"].round(1).tolist(),
                   itemstyle_opts=opts.ItemStyleOpts(color=T.SERIES_COLORS[0]))
        .add_yaxis("日薪中位数", df["salary_median"].tolist(),
                   itemstyle_opts=opts.ItemStyleOpts(color=T.SERIES_COLORS[2]))
        .set_global_opts(
            title_opts=T.title_opts("① 学历 × 实习日薪", "硕士较本科 +28.6%（n=1768 实习岗）"),
            tooltip_opts=T.tooltip("axis"),
            toolbox_opts=T.toolbox(),
            legend_opts=T.legend_top(),
            xaxis_opts=opts.AxisOpts(
                axislabel_opts=T.axis_label(), axisline_opts=T.axis_line(),
                name="学历", name_textstyle_opts=opts.TextStyleOpts(color=T.TEXT_MUTED, font_size=10),
            ),
            yaxis_opts=opts.AxisOpts(
                name="元/天", name_textstyle_opts=opts.TextStyleOpts(color=T.TEXT_MUTED, font_size=10),
                axislabel_opts=T.axis_label(), splitline_opts=T.split_line(),
            ),
        )
        .set_series_opts(
            label_opts=opts.LabelOpts(is_show=True, position="top", color=T.TEXT_SUB, font_size=9),
        )
    )
    T.apply_grid(c, T.grid(top="24%"))
    return c


def build_chart2_city_salary_box():
    """维度②：城市 × 薪资分位 —— 箱线图（真实 p10/25/50/75/90 五数）。

    monthly(全职月薪) 与 daily(实习日薪) 量纲不同，分两页呈现，绝不混算：
    这里以「日薪」为主图（城市更多、样本更均衡）；月薪版本见 build_chart2b。
    """
    df = dl.load_city_salary_box()
    daily = df[df["salary_type"] == "daily"].copy()
    daily = daily.sort_values("p50", ascending=False)

    # pyecharts Boxplot 需要 [min, Q1, median, Q3, max] 结构
    data = daily[["p10", "p25", "p50", "p75", "p90"]].round(0).values.tolist()
    c = (
        Boxplot(init_opts=T.init_opts("chart2_city_salary_box"))
        .add_xaxis(daily["city"].tolist())
        .add_yaxis("日薪分位", data,
                   itemstyle_opts=opts.ItemStyleOpts(color=T.SERIES_COLORS[1], border_color=T.SERIES_COLORS[0]))
        .set_global_opts(
            title_opts=T.title_opts("② 城市 × 实习日薪分布", "箱线：p10 / p25 / 中位 / p75 / p90（元/天）"),
            tooltip_opts=T.tooltip("item"),
            toolbox_opts=T.toolbox(),
            xaxis_opts=opts.AxisOpts(axislabel_opts=T.axis_label(), axisline_opts=T.axis_line()),
            yaxis_opts=opts.AxisOpts(
                name="元/天", name_textstyle_opts=opts.TextStyleOpts(color=T.TEXT_MUTED, font_size=10),
                axislabel_opts=T.axis_label(), splitline_opts=T.split_line(),
            ),
        )
    )
    T.apply_grid(c, T.grid(top="24%", bottom="18%"))
    return c


def build_chart2b_city_salary_monthly():
    """维度②补充：城市 × 全职月薪分位 —— 箱线图（mohrss 月薪岗）。"""
    df = dl.load_city_salary_box()
    monthly = df[df["salary_type"] == "monthly"].copy().sort_values("p50", ascending=False).head(10)
    data = monthly[["p10", "p25", "p50", "p75", "p90"]].round(0).values.tolist()
    c = (
        Boxplot(init_opts=T.init_opts("chart2b_city_monthly"))
        .add_xaxis(monthly["city"].tolist())
        .add_yaxis("月薪分位", data,
                   itemstyle_opts=opts.ItemStyleOpts(color=T.SERIES_COLORS[3], border_color=T.SERIES_COLORS[2]))
        .set_global_opts(
            title_opts=T.title_opts("②b 城市 × 全职月薪分布", "mohrss 月薪岗 Top10；样本湖北集中，不宜外推全国"),
            tooltip_opts=T.tooltip("item"),
            toolbox_opts=T.toolbox(),
            xaxis_opts=opts.AxisOpts(axislabel_opts=T.axis_label(), axisline_opts=T.axis_line()),
            yaxis_opts=opts.AxisOpts(
                name="元/月", name_textstyle_opts=opts.TextStyleOpts(color=T.TEXT_MUTED, font_size=10),
                axislabel_opts=T.axis_label(), splitline_opts=T.split_line(),
            ),
        )
    )
    T.apply_grid(c, T.grid(top="24%", bottom="18%"))
    return c


def build_chart3_exp_salary():
    """维度③：经验 × 日薪 —— 散点图（抖动展开）+ 分组均值线。"""
    df = dl.load_exp_salary()
    series = []
    palette = [T.SERIES_COLORS[0], T.SERIES_COLORS[3]]
    for i, (exp, g) in enumerate(df.groupby("exp_level")):
        # x 加轻微抖动，避免点完全重叠
        xs = [i + (idx % 17) / 17 - 0.5 + (0 if i == 0 else 1) for idx in range(len(g))]
        ys = g["salary_mid"].round(1).tolist()
        series.append((exp, list(zip(xs, ys)), palette[i % len(palette)], round(g["salary_mid"].mean(), 1)))

    c = Scatter(init_opts=T.init_opts("chart3_exp_salary"))
    c.add_xaxis([])
    for exp, pts, color, mean in series:
        c.add_yaxis(
            exp, pts,
            symbol_size=7,
            label_opts=opts.LabelOpts(is_show=False),
            itemstyle_opts=opts.ItemStyleOpts(color=color, opacity=0.65),
            markline_opts=opts.MarkLineOpts(
                data=[opts.MarkLineItem(y=mean, name=f"{exp}均值 {mean}")],
                linestyle_opts=opts.LineStyleOpts(color=color, type_="dashed", width=2),
                label_opts=opts.LabelOpts(color=color, font_size=9, formatter="{b}"),
            ),
        )
    c.set_global_opts(
        title_opts=T.title_opts("③ 经验 × 实习日薪", "经验优先与在校实习无显著差异（p=0.68）；虚线为组均值"),
        tooltip_opts=T.tooltip("item"),
        toolbox_opts=T.toolbox(),
        legend_opts=T.legend_top(),
        xaxis_opts=opts.AxisOpts(
            type_="value", min_=-0.8, max_=1.8,
            axislabel_opts=opts.LabelOpts(
                formatter="", color=T.TEXT_SUB, font_size=10, font_family=T.FONT_FAMILY
            ),
            axisline_opts=T.axis_line(), splitline_opts=T.split_line(),
        ),
        yaxis_opts=opts.AxisOpts(
            name="元/天", name_textstyle_opts=opts.TextStyleOpts(color=T.TEXT_MUTED, font_size=10),
            axislabel_opts=T.axis_label(), splitline_opts=T.split_line(),
        ),
    )
    T.apply_grid(c, T.grid(left="10%"))
    return c


def build_chart4_city_industry_heat():
    """维度④：城市 × 行业岗位密度 —— 热力图 + VisualMap。"""
    df = dl.load_city_industry_heat()
    cities = sorted(df["city"].unique().tolist())
    industries = [
        "互联网/游戏/软件", "汽车/机械/制造", "广告/传媒/公关/展览",
        "金融/经济/投资/财会", "教育/培训", "企业服务/咨询",
        "快消/百货/批发/零售", "电子/通信/硬件",
    ]
    # pyecharts HeatMap: [x_idx, y_idx, value]，y 轴反向让第一行在顶部
    data = []
    for _, r in df.iterrows():
        if r["industry"] in industries:
            data.append([cities.index(r["city"]), industries.index(r["industry"]), int(r["job_count"])])
    max_v = max(d[2] for d in data)

    c = (
        HeatMap(init_opts=T.init_opts("chart4_city_industry_heat"))
        .add_xaxis(cities)
        .add_yaxis("岗位数", industries, data)
        .set_global_opts(
            title_opts=T.title_opts("④ 城市 × 行业岗位密度", "北京-互联网 165、上海-互联网 107 为最密组合"),
            tooltip_opts=T.tooltip("item"),
            toolbox_opts=T.toolbox(),
            visualmap_opts=T.visual_map(0, max_v, "岗位数",
                                        ["#0E2A47", "#155E75", "#0891B2", "#22D3EE", "#F5A524"]),
            xaxis_opts=opts.AxisOpts(
                axislabel_opts=T.axis_label(), axisline_opts=T.axis_line(),
            ),
            yaxis_opts=opts.AxisOpts(
                axislabel_opts=T.axis_label(size=9), axisline_opts=T.axis_line(),
            ),
        )
    )
    T.apply_grid(c, T.grid(left="20%", right="5%", top="20%", bottom="18%"))
    return c


def build_chart5_province_map():
    """维度⑤：区域岗位分布 —— 中国地图 choropleth（本地注册 china.json）。"""
    df = dl.load_province_map()
    data = [[r["province"], int(r["job_count"])] for _, r in df.iterrows()]
    max_v = max(v for _, v in data)

    c = (
        Map(init_opts=T.init_opts("chart5_province_map"))
        .add("岗位数", data, "china",
             is_roam=False,
             label_opts=opts.LabelOpts(is_show=False))
        .set_global_opts(
            title_opts=T.title_opts("⑤ 区域岗位分布（省份）", "湖北 908 / 上海 678 / 北京 569；地图含完整中国疆域"),
            tooltip_opts=T.tooltip("item"),
            toolbox_opts=T.toolbox(),
            visualmap_opts=T.visual_map(0, max_v, "岗位数",
                                        ["#0E2A47", "#155E75", "#0891B2", "#22D3EE", "#F5A524"]),
        )
    )
    return c


def build_chart6_skill_wordcloud():
    """维度⑥：高频技能 —— 词云图（交互型，满足验收"词云交互图"）。"""
    df = dl.load_skill_wordcloud().head(50)
    data = [(r["skill"], float(r["freq"])) for _, r in df.iterrows()]
    c = (
        WordCloud(init_opts=T.init_opts("chart6_skill_wordcloud"))
        .add("", data,
             word_size_range=[12, 52],
             shape="circle",
             rotate_step=30,
             textstyle_opts=opts.TextStyleOpts(
                 font_family=T.FONT_FAMILY,
                 color=T.SERIES_COLORS[0],
             ))
        .set_global_opts(
            title_opts=T.title_opts("⑥ 高频技能词云", "人工智能 773 次居首；AI+大模型合计 1017 次"),
            tooltip_opts=T.tooltip("item"),
            toolbox_opts=T.toolbox(),
        )
    )
    return c


def build_chart7_kaoyan_line():
    """维度⑦：考研国家线 2025→2026 —— 折线图 + DataZoom + 双年对比。"""
    df = dl.load_kaoyan_line()
    y2025 = df[df["year"] == 2025].set_index("subject")["type_a"]
    y2026 = df[df["year"] == 2026].set_index("subject")["type_a"]
    subjects = y2025.index.tolist()
    c = (
        Line(init_opts=T.init_opts("chart7_kaoyan_line"))
        .add_xaxis(subjects)
        .add_yaxis("2025", y2025.reindex(subjects).tolist(),
                   is_smooth=True, symbol_size=6,
                   linestyle_opts=opts.LineStyleOpts(color=T.SERIES_COLORS[1], width=2),
                   itemstyle_opts=opts.ItemStyleOpts(color=T.SERIES_COLORS[1]))
        .add_yaxis("2026", y2026.reindex(subjects).tolist(),
                   is_smooth=True, symbol_size=6,
                   linestyle_opts=opts.LineStyleOpts(color=T.SERIES_COLORS[0], width=2),
                   itemstyle_opts=opts.ItemStyleOpts(color=T.SERIES_COLORS[0]))
        .set_global_opts(
            title_opts=T.title_opts("⑦ 考研国家线（A类总分）", "14 学科：9 涨 / 3 跌 / 2 平，平均 +1.5 分"),
            tooltip_opts=T.tooltip("axis"),
            toolbox_opts=T.toolbox(),
            legend_opts=T.legend_top(),
            datazoom_opts=T.datazoom(),
            xaxis_opts=opts.AxisOpts(
                axislabel_opts=T.axis_label(size=9), axisline_opts=T.axis_line(),
                boundary_gap=False,
            ),
            yaxis_opts=opts.AxisOpts(
                name="总分", name_textstyle_opts=opts.TextStyleOpts(color=T.TEXT_MUTED, font_size=10),
                axislabel_opts=T.axis_label(), splitline_opts=T.split_line(),
            ),
        )
    )
    T.apply_grid(c, T.grid(top="24%", bottom="22%"))
    return c


def build_chart8_two_wave():
    """维度⑧：双期对比 —— 变化率柱状图（红涨绿跌，符合国内习惯）。"""
    df = dl.load_two_wave()
    metrics = df["metric"].tolist()
    rates = df["change_rate"].round(2).tolist()

    # 红涨绿跌：在每个数据项上直接指定颜色（最可靠，不依赖 JS 回调的 p.value）
    data_items = [
        {
            "value": v,
            "itemStyle": {"color": T.UP_RED if v >= 0 else T.DOWN_GREEN},
        }
        for v in rates
    ]

    c = (
        Bar(init_opts=T.init_opts("chart8_two_wave"))
        .add_xaxis(metrics)
        .add_yaxis(
            "变化率(%)", data_items,
            label_opts=opts.LabelOpts(
                is_show=True, position="right", font_size=9, color=T.TEXT_SUB,
                formatter="{c}%",
            ),
        )
        .reversal_axis()
        .set_global_opts(
            title_opts=T.title_opts("⑧ 双期对比 · 变化率", "W1→W2：岗位数 +49.7%，日薪均值 −9.5%（红涨绿跌）"),
            tooltip_opts=T.tooltip("axis"),
            toolbox_opts=T.toolbox(),
            xaxis_opts=opts.AxisOpts(
                name="%", name_textstyle_opts=opts.TextStyleOpts(color=T.TEXT_MUTED, font_size=10),
                axislabel_opts=T.axis_label(), splitline_opts=T.split_line(),
            ),
            yaxis_opts=opts.AxisOpts(axislabel_opts=T.axis_label(size=9), axisline_opts=T.axis_line()),
        )
    )
    T.apply_grid(c, T.grid(left="16%", top="22%", bottom="12%"))
    return c


def build_all():
    """返回 {id: chart} 字典，供大屏汇总与单独导出。"""
    return {
        "chart1_edu_salary": build_chart1_edu_salary(),
        "chart2_city_salary_box": build_chart2_city_salary_box(),
        "chart2b_city_monthly": build_chart2b_city_salary_monthly(),
        "chart3_exp_salary": build_chart3_exp_salary(),
        "chart4_city_industry_heat": build_chart4_city_industry_heat(),
        "chart5_province_map": build_chart5_province_map(),
        "chart6_skill_wordcloud": build_chart6_skill_wordcloud(),
        "chart7_kaoyan_line": build_chart7_kaoyan_line(),
        "chart8_two_wave": build_chart8_two_wave(),
    }
