# 分工 D｜可视化与前端工程师

> **口径与路径校正提示（2026-12-27，A 维护）**：本文为历史阶段文档，部分路径/样本量/结论已被最终版本替代。引用前请以 docs/交付目录与路径清单.md、docs/接口契约.md（v2.0）、docs/数字对账表.md 与最终数据 data/clean/clean_data.csv（3,803 行）、data/clean/agg/ 为准；旧数字（如 1,173、1,043、42.9%、Python 29.3%）与旧路径（data/agg、src/spider/、src/storage/、logs/requests.jsonl、erify_shots、docs/team）不再代表最终状态。整改要求见 优化任务书/。


> **只读这一份就够。**
> 承担分值：Pyecharts 前端大屏与交互 **25 分**（全组最大单项）
> 排期统一看 [排期总表](../排期总表.md)，本文不重复
> 输出目录：`src/dashboard/`、`demo/`、`docs/`

---

## 一、你的角色定位

1. **你一个人扛 25 分，是全组最大单点故障。** W5 B 会来支援你，你**必须主动分活**。
2. **你最大的风险是 W4 才发现 pyecharts 1.2.1 没有 Tab。** 这个坑已帮你踩过，结论在第二节。
3. **不要等 C 的完整数据。** W1 就用 5 行样例数据把骨架搭出来。

---

## 二、环境实测结论（已踩过，直接用）

| 项 | 实测结果 | 影响 |
|---|---|---|
| `pyecharts` | **1.2.1** | — |
| `Tab` | ❌ **不存在** | 多标签必须手写 HTML |
| `Page` 布局 | 只有 `SimplePageLayout`，❌ 无 `DraggablePageLayout` | 同上 |
| `Grid` | ✅ | 可做组合图 |
| `Timeline` | ✅ | 可做时间轴轮播 |
| `Map` | ✅，但 ❌ 无 `add_coordinate_json` | 不能画经纬度散点，要画点用 `Geo` |
| `DataZoomOpts` | ✅ | 放心用 |
| `VisualMapOpts` | ✅ | 放心用 |
| `ToolboxOpts` | ✅ | 放心用 |
| `TooltipOpts` | ✅ | 放心用 |
| `echarts.min.js` | ✅ 可下载 780KB | 必须本地化 |
| `china.js` | ✅ 可下载 91KB | 必须本地化 |
| 中文 | ✅ 正常（需 `<meta charset="utf-8">`） | — |

### 🔴 最重要的一条：不要用 Page 拼页面

```python
# ❌ 拼不出你想要的大屏（只能垂直堆）
from pyecharts.charts import Page
p = Page(); p.add(chart1); p.add(chart2)

# ✅ 改用「配置驱动」
opt = chart.dump_options_with_quotes()   # 得到 JSON 字符串
# 塞进自己写的 HTML 模板，echarts.init(dom).setOption(JSON)
```

**三个好处**：
1. 完全绕开 pyecharts 布局限制，想怎么排就怎么排
2. **顺便满足「进阶路线」加分项**（后端输出 JSON 配置）
3. W5 B 接手时只改一个 dict，不用懂 pyecharts

---

## 三、你的交付物

| 阶段 | 交付物 | 路径 |
|---|---|---|
| W1 | **3 个 js 本地化** | `src/dashboard/assets/` |
| W1 | **HTML 骨架 + 深色 CSS** | `src/dashboard/index.html`、`style.css` |
| W1 | c1、c6 两张真图 | `src/dashboard/charts/` |
| W1 | 省名映射表 | `src/dashboard/province_map.json` |
| W2 | **6 张图全完成** | `src/dashboard/charts/c1-c6` |
| W2 | 4 个 KPI 卡 | `src/dashboard/` |
| W2 | 图表清单 | `docs/图表清单.md` |
| W3 | 布局精调 + 交互组件配齐 | `src/dashboard/` |
| W3 | **断网全量测试** | 测试记录 |
| W4 | Timeline 轮播 | `charts/c8_timeline.py` |
| W4 | 演示录屏 2-3 分钟 | `demo/演示录屏.mp4` |
| W4 | 演示流程文档 | `docs/演示流程.md` |
| W5 | 交接 c4/c5/c6 给 B | 注释 + 说明 |
| W5 | 打磨 + 再测断网 | — |

---

## 四、W1 具体怎么做

### 4.1 资源本地化（第一件事，别拖）

```
1. 下载（实测可访问）：
   https://assets.pyecharts.org/assets/echarts.min.js          (780KB)
   https://assets.pyecharts.org/assets/maps/china.js           (91KB)
2. 词云扩展另外找 echarts-wordcloud.min.js
3. 全部放到 src/dashboard/assets/
4. HTML 里相对路径引用：<script src="assets/echarts.min.js"></script>
```

> **这是现场演示最容易翻车的地方。** 断网时 CDN 拉不到，整页白板。

### 4.2 HTML 骨架

```html
<body>
  <header>标题栏</header>
  <section class="kpi-row">          <!-- 4 个 KPI 卡 -->
    <div class="kpi-card">总岗位数 <b>--</b></div>
    <div class="kpi-card">中位月薪 <b>--</b></div>
    <div class="kpi-card">TOP技能 <b>--</b></div>
    <div class="kpi-card">覆盖城市 <b>--</b></div>
  </section>
  <main class="chart-grid">          <!-- 2×3 网格 -->
    <div id="c1" class="chart-box"></div>
    <div id="c2" class="chart-box"></div>
    <div id="c3" class="chart-box"></div>
    <div id="c4" class="chart-box"></div>
    <div id="c5" class="chart-box"></div>
    <div id="c6" class="chart-box"></div>
  </main>
  <section id="c8" class="full-width"></section>   <!-- Timeline -->
</body>
```

### 4.3 省名映射（地图最容易翻车）

`china.js` 里是**简称**，数据里可能是**全称**，不匹配那块就是灰的。

```json
{
  "内蒙古自治区": "内蒙古", "广西壮族自治区": "广西",
  "西藏自治区": "西藏", "宁夏回族自治区": "宁夏",
  "新疆维吾尔自治区": "新疆", "香港特别行政区": "香港",
  "澳门特别行政区": "澳门", "黑龙江省": "黑龙江",
  "北京市": "北京", "上海市": "上海", "天津市": "天津", "重庆市": "重庆"
}
```

> 其余省份一般是「XX省」→「XX」，去掉「省」字即可。
> **先核对 C 给的是全称还是简称，再决定要不要映射。**

---

## 五、6 张图的实现要点

| 图 | 数据文件 | 类型 | 关键配置 |
|---|---|---|---|
| c1 | `chart1_edu_salary.csv` | Bar | `TooltipOpts(trigger="axis")` |
| c2 | `chart2_city_salary_box.csv` | Boxplot | 见下方格式转换 |
| c3 | `chart3_exp_salary.csv` | Scatter | `VisualMapOpts` 按薪资着色 |
| c4 | `chart4_city_industry_heat.csv` | HeatMap | `VisualMapOpts` 色阶 |
| c5 | `chart5_province_map.csv` | Map | **省名必须匹配** |
| c6 | `chart6_skill_wordcloud.csv` | WordCloud | 需 wordcloud 扩展 |
| c8 | `chart8_two_wave_compare.csv` | Timeline | 两期切换 |

### c2 的坑（箱线图数据格式）

```python
# pyecharts Boxplot 要 [[min, p25, p50, p75, max], ...]
# C 给的是 p10/p25/p50/p75/p90
# 方案：用 p10 当 min、p90 当 max
box_data = [[r["p10"], r["p25"], r["p50"], r["p75"], r["p90"]] for r in rows]
# 图注必须写明"图中箱线为 P10-P90 区间"
```

### c6 的坑（词云要额外依赖）

```
WordCloud 依赖 echarts-wordcloud 扩展
本地化时必须额外下载 echarts-wordcloud.min.js
否则断网后词云空白 —— 现场演示最容易翻车
```

---

## 六、任务书硬指标自查（25 分细则）

```text
□ ≥6 张不同类型的图表（柱状/箱线/散点/热力/地图/词云 = 6 种 ✅）
□ 3-4 个 KPI 卡
□ DataZoomOpts    ✅
□ VisualMapOpts   ✅
□ ToolboxOpts     ✅
□ TooltipOpts     ✅
□ ≥1 张 Timeline 轮播或地理/词云交互图
□ 深色商务风，配色统一
□ 中文无乱码
□ 断网可打开
```

---

## 七、关于 WebSocket 加分项（+15 分）

**建议 W4 先不做。** 理由：

1. 公开流实测不可用（`stream.wikimedia.org` 连接超时）
2. 必须自建本地模拟流，工作量 1-2 天
3. 这是加分项，**6 张图是 25 分基础分——先保基础分**

如果 W4 进度顺利，W5 再评估。最简方案：
```
后端：FastAPI 自建 WebSocket，回放爬取数据
实时计算（≥2 项）：滑动窗口均值 + 每秒事件频次
前端：原生 WebSocket 接收，setOption() 平滑更新，节流 500ms
```

---

## 八、W5 必须交接（强制）

**你一人扛 25 分是单点故障。W5 必须把 c4/c5/c6 交给 B。**

交接时给 B 写清楚：
```python
# c4_heatmap.py
# 数据来源：data/agg/chart4_city_industry_heat.csv
# 关键配置：VisualMapOpts(max_=最大岗位数)
# 已知坑：industry 列如果出现"未知"要过滤掉
# 改样式改这里：第 XX 行的 set_global_opts
```

---

## 九、验收清单

```text
W1 □ 3个js本地化  □ index.html骨架  □ style.css  □ c1/c6出图  □ 省名映射
W2 □ 6张图全完成  □ 4个KPI卡  □ 图表清单
W3 □ 布局精调  □ 4个交互组件全配  □ 断网测试通过
W4 □ Timeline轮播  □ 录屏2-3分钟  □ 演示流程文档
W5 □ c4/c5/c6已交接  □ 配色打磨  □ 再测断网
W6 □ 演示排练  □ 兜底材料  □ 能现场改参数
```

---

## 十、卡住了怎么办

| 卡点 | 应对 |
|---|---|
| 等不到 C 的数据 | **自造 5 行样例数据先搭骨架**，接口定了就换，别停工 |
| 页面拼不出来 | 降级：放弃网格，6 张图垂直排列。**先保 6 张图能看** |
| 地图全灰 | 99% 是省名不匹配。打印数据省名 vs china.js 省名，建映射 |
| 中文乱码 | HTML 加 `<meta charset="utf-8">`；读 CSV 用 `encoding="utf-8-sig"` |
| 词云空白 | 缺 `echarts-wordcloud.min.js`，检查 assets |
| 工作量扛不住 | **W3 就必须向 A 提**，不要拖到 W5 |
| 现场打不开 | 录屏兜底 + 关键图表截图。所有外部资源必须本地化 |

---

## 十一、一句话记住

> **25 分在你身上。W1 把资源下载好、骨架搭起来，W2 把 6 张图出完。**
> **W5 必须把 3 张图交给 B，不要自己硬扛。**