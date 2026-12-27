# -*- coding: utf-8 -*-
"""大屏构建主脚本（角色 D / 第4周 · 任务3 交付物）

运行：
    python -m src.dashboard.build_dashboard

产出：
    report/就业市场分析大屏.html   —— 单文件离线大屏（JS/地图全内嵌）
    report/charts/*.html            —— 9 张单图（用于"核心图表代码截图"）

设计：
    - 图表由 charts.py 提供（pyecharts 对象），本脚本只做组装，不改指标口径。
    - ECharts / 词云插件 / 中国地图全部内联，双击 HTML 即可离线演示。
    - 地图数据把「北京市」等全称转为简称，与 C 角色数据的省份简称对齐。
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from . import charts as C
from . import data_loader as dl
from . import theme as T

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]          # python-/ 仓库根
ASSETS = HERE / "assets"
TEMPLATE = HERE / "template.html"
REPORT = ROOT / "report"
CHARTS_OUT = REPORT / "charts"
DASHBOARD_OUT = REPORT / "就业市场分析大屏.html"

# 需内嵌到网格的图表（顺序即大屏顺序）；chart2b 作为第9张补充图
GRID_CHARTS = [
    ("chart1_edu_salary", "① 学历 × 实习日薪（柱状）"),
    ("chart2_city_salary_box", "② 城市 × 实习日薪分布（箱线）"),
    ("chart4_city_industry_heat", "④ 城市 × 行业岗位密度（热力）"),
    ("chart5_province_map", "⑤ 区域岗位分布（地图）"),
    ("chart6_skill_wordcloud", "⑥ 高频技能词云（交互）"),
    ("chart7_kaoyan_line", "⑦ 考研国家线趋势（折线+缩放）"),
    ("chart8_two_wave", "⑧ 双期对比变化率（红涨绿跌）"),
    ("chart3_exp_salary", "③ 经验 × 日薪（散点）"),
    ("chart2b_city_monthly", "②b 城市 × 全职月薪分布（箱线）"),
]

# 省份全称 → 简称（仅用于地图 GeoJSON 的 name 对齐，不改数据）
SUFFIX_MAP = [
    ("维吾尔自治区", ""), ("壮族自治区", ""), ("回族自治区", ""),
    ("特别行政区", ""), ("自治区", ""), ("省", ""), ("市", ""),
]


def _short(name: str) -> str:
    for suf, rep in SUFFIX_MAP:
        if name.endswith(suf):
            return name[: -len(suf)] + rep
    return name


def load_china_geojson_short() -> str:
    """读取本地中国地图 GeoJSON，把省名全称改为简称，返回压缩后的 JSON 字符串。"""
    data = json.loads((ASSETS / "china.json").read_text(encoding="utf-8"))
    for feat in data.get("features", []):
        props = feat.get("properties", {})
        if "name" in props:
            props["name"] = _short(props["name"])
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def build_header_meta() -> dict:
    """顶栏统计与 KPI/清洗数据同源，禁止手写业务数字。"""
    import pandas as pd
    kpi = dl.load_kpi()
    total = int(float(kpi.loc[kpi["metric_name"] == "岗位总数", "value"].iloc[0]))
    clean = pd.read_csv(ROOT / "data" / "clean" / "clean_data.csv", dtype=str, keep_default_na=False)
    city_count = int(clean.loc[~clean["city_std"].isin(["", "未知", "不限"]), "city_std"].nunique())
    hist_path = ROOT / "data" / "processed" / "history_full.csv"
    if hist_path.exists():
        history_count = int(len(pd.read_csv(hist_path, dtype=str, keep_default_na=False)))
    else:
        history_count = 0
    return {"total_jobs": f"{total:,}", "city_count": str(city_count), "history_count": str(history_count)}


def build_kpi_cards() -> str:
    """由 kpi_cards.csv 生成 4 张 KPI 卡片的 HTML。"""
    df = dl.load_kpi()
    parts = []
    for _, r in df.iterrows():
        val = r["value"]
        val_str = f"{int(val):,}" if float(val).is_integer() else f"{val:,.2f}"
        parts.append(
            f'<div class="kpi-card">'
            f'<div class="label">{r["metric_name"]}</div>'
            f'<div class="value">{val_str}<span class="unit">{r["unit"]}</span></div>'
            f'<div class="note">{r["note"]}</div>'
            f"</div>"
        )
    return "\n    ".join(parts)


def build_chart_grid(options: dict) -> str:
    """生成图表卡片网格；每张卡片只放一个 div，option 由下方脚本统一注入。"""
    parts = []
    for cid, label in GRID_CHARTS:
        if cid not in options:
            continue
        parts.append(
            f'<div class="chart-card" title="{label}"><div id="{cid}" class="chart"></div></div>'
        )
    return "\n    ".join(parts)


def get_options() -> dict[str, str]:
    """把每个 pyecharts 图表导出为 JS 对象字面量字符串（键带引号）。"""
    all_charts = C.build_all()
    out = {}
    for cid, ch in all_charts.items():
        out[cid] = ch.dump_options()
    return out


def export_single_charts(options: dict[str, str]):
    """导出每张图为独立 HTML（内嵌 ECharts 与必要插件），用于核心图表截图。"""
    CHARTS_OUT.mkdir(parents=True, exist_ok=True)
    echarts_js = (ASSETS / "echarts.js").read_text(encoding="utf-8")
    wordcloud_js = (ASSETS / "wordcloud.js").read_text(encoding="utf-8")
    china_geo = load_china_geojson_short()

    for cid, opt_js in options.items():
        need_map = cid == "chart5_province_map"
        need_wc = cid == "chart6_skill_wordcloud"
        reg = ""
        if need_map:
            reg = "echarts.registerMap('china', " + china_geo + ");"
        plugins = wordcloud_js if need_wc else ""
        html = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>{cid}</title>
<style>html,body{{margin:0;height:100%;background:{T.BG_DEEP};}}
#c{{width:100%;height:100vh;}}</style></head><body>
<div id="c"></div>
<script>{echarts_js}</script>
<script>{plugins}</script>
<script>{reg}
var ch=echarts.init(document.getElementById('c'),null,{{renderer:'canvas'}});
ch.setOption({opt_js});
window.addEventListener('resize',function(){{ch.resize();}});
</script></body></html>"""
        (CHARTS_OUT / f"{cid}.html").write_text(html, encoding="utf-8")


def build_dashboard():
    """组装并输出单文件离线大屏 HTML。"""
    if not dl.check_agg_available():
        raise SystemExit("缺少 data/clean/agg/ 下的图表数据，请先运行角色 C 的分析脚本。")

    print("[1/5] 构建 9 张图表 option ...")
    options = get_options()

    print("[2/5] 读取本地 ECharts / 词云插件 / 中国地图 ...")
    echarts_js = (ASSETS / "echarts.js").read_text(encoding="utf-8")
    wordcloud_js = (ASSETS / "wordcloud.js").read_text(encoding="utf-8")
    china_geo = load_china_geojson_short()

    print("[3/5] 生成 KPI 卡片与图表网格 ...")
    kpi_html = build_kpi_cards()
    grid_html = build_chart_grid(options)
    header_meta = build_header_meta()

    # 把所有图表 option 拼成一个 JS 对象： { "id": {...}, ... }
    opt_obj = "{\n" + ",\n".join(f'"{k}": {v}' for k, v in options.items()) + "\n}"

    print("[4/5] 注入模板 ...")
    html = TEMPLATE.read_text(encoding="utf-8")
    replacements = {
        "__ECHARTS_JS__": echarts_js,
        "__WORDCLOUD_JS__": wordcloud_js,
        "__CHINA_GEO__": china_geo,
        "__CHART_OPTIONS__": opt_obj,
        "__KPI_CARDS__": kpi_html,
        "__CHART_GRID__": grid_html,
        "__TOTAL_JOBS__": header_meta["total_jobs"],
        "__CITY_COUNT__": header_meta["city_count"],
        "__HISTORY_COUNT__": header_meta["history_count"],
        "__GENERATED_AT__": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
    for k, v in replacements.items():
        html = html.replace(k, v)

    REPORT.mkdir(parents=True, exist_ok=True)
    DASHBOARD_OUT.write_text(html, encoding="utf-8")
    print(f"[5/5] 已输出大屏：{DASHBOARD_OUT}  ({DASHBOARD_OUT.stat().st_size/1024:.0f} KB)")

    print("      导出单图用于截图 ...")
    export_single_charts(options)
    print(f"      单图目录：{CHARTS_OUT}  ({len(options)} 张)")

    # 残留占位符检查（排除 ECharts 源码自带的内部占位符）
    ec_internal = {"___EC__COMPONENT__CONTAINER___", "___EC__EXTENDED_CLASS___"}
    leftover = set(re.findall(r"__[A-Z_]+__", html)) - ec_internal
    if leftover:
        print(f"      [警告] 未替换占位符：{leftover}")
    else:
        print("      模板占位符全部替换完成。")
    return DASHBOARD_OUT


if __name__ == "__main__":
    build_dashboard()
