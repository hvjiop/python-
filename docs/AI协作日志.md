# AI 协作日志（真实排错案例）

> 团队：就业市场数据分析与可视化课程项目组　|　整理：A（项目经理 & 数据架构）　|　日期：2026-12-27
> 说明：本日志记录本项目在开发与整改中使用 AI 编程助手的真实案例，重点保留“AI 初版哪里错了、人如何发现与修复、如何验证”，不美化为“AI 一次生成成功”。共 3 个案例，覆盖 C（分析）/ D（可视化）/ B+C（采集与清洗）三类问题。
> **C 轮后续整改注记（2026-12-27）**：案例 3 中的编码/时间/去重/对账、AI 人工验证与流计算引擎已由 C-01~C-07 整改完成（clean 编码残留 0、3,803 行 ISO、契约 69 项、对账 50 项、44 项测试、`src/stream/**` 已交付）；WS 接入仍挂 D-02。

---

## 案例 1：pandas 2.x 下 Categorical 列 `fillna` 导致 9 图聚合无法重生成

- **参与角色**：C（清洗分析）+ A（复现验收）
- **场景与目标**：`src/analysis/stats.py` 要把 9 张图的聚合结果写成 CSV，空值统一填成空字符串、浮点保留两位小数；其中 chart4 城市×行业热力图为了排序，把 `city` / `industry` 转成了 `Categorical`。
- **关键 Prompt（整改时实际使用）**：
  > “运行 `python src/analysis/stats.py` 复现当前报错，定位根因并最小修复；要求 `clean.py` 和 `stats.py` 在当前 requirements 锁定的 pandas 版本下退出码为 0，并说明为什么之前生成的 agg CSV 仍在仓库里。”
- **AI 初版输出 / 问题**：
  - `stats.py::save()` 原实现直接对全部列执行 `out[c] = out[c].fillna("")`，在 chart1~3 上工作正常；
  - 到 chart4 写出时抛错：
    ```text
    TypeError: Cannot setitem on a Categorical with a new category ()
    ```
  - 仓库里已提交的 `data/clean/agg/chart4_city_industry_heat.csv` 是旧环境生成的，导致“产物存在、代码不可复现”，此前无测试发现。
- **人工排查过程**：
  1. 先运行 `python src/analysis/stats.py`，看到 chart1~3 文件生成、chart4 保存阶段崩溃，排除数据读取问题；
  2. 打印 `chart4_city_industry_heat()` 返回结果 `dtypes`，发现 `city` / `industry` 为 category；
  3. 对照 pandas 2.3.3 行为：对 Categorical 用新类别 `""` 做 `fillna` 会触发 `TypeError`，且 `requirements.txt` 写的是 `pandas>=2.0.0`，说明声明范围本身允许该版本。
- **根因**：`save()` 对所有列一视同仁 `fillna("")`，忽略了 chart4 的排序用了 Categorical；依赖未锁定 + 无回归测试，问题在旧环境被掩盖。
- **修复方案**：
  - 在 `save()` 中先判断 `isinstance(out[c].dtype, pd.CategoricalDtype)`，用 `astype(object)` 转回普通列再 `fillna("")`；
  - 锁定 `pandas==2.3.3`（见 `requirements.txt` / `requirements.lock.txt`）；
  - 增加 `tests/test_repro.py` 断言 9 个 agg 存在、KPI 与 clean 行数一致、chart8 单位正确、契约脚本退出码 0。
- **验证结果**：修复后 `python src/analysis/stats.py` 退出码 0，9 个 agg + KPI 全部重生成；`python src/analysis/verify_contract.py` 54 项通过、0 失败；`python -m unittest discover -s tests -v` 10 项通过。
- **对应提交 / 证据**：本轮整改提交（见文末提交索引）；`src/analysis/stats.py`、`tests/test_repro.py`、`docs/复现记录.md`。
- **经验总结**：AI 很容易写出“在它训练时的 pandas 上能跑”的代码；必须让声明版本与锁文件一致，并把“旧产物存在”当成“代码可复现”的假象来防。

---

## 案例 2：pyecharts 版本口径冲突导致大屏构建失败，以及词云“修好也不显示”

- **参与角色**：D（可视化）+ A（依赖与打包）
- **场景与目标**：让 `python -m src.dashboard.build_dashboard` 与 `GET /api/charts` 在当前环境可复现，9 张图（柱/箱线/散点/热力/地图/词云/折线/双期对比，含 ②b）与 4 个 KPI 完整重建。
- **关键 Prompt（整改时实际使用）**：
  > “当前环境安装的是 pyecharts 1.2.1，但 README 写 1.2.1、requirements 写 >=2.1.0、theme.py 用 2.x API；请先复现 build_dashboard 和 /api/charts 的报错，再在 1.2.1 下做最小兼容，并逐图确认渲染效果。”
- **AI 初版输出 / 问题**：
  1. 首次直接运行报错：`AttributeError: module 'pyecharts.options' has no attribute 'ToolBoxFeatureDataViewOpts'`（1.2.1 没有 2.x 的细分类）；
  2. 按 AI 建议改成字典后，又报 `VisualMapOpts.__init__() got an unexpected keyword argument 'is_show'`；
  3. WordCloud 1.2.1 也没有 `textstyle_opts`；改用 `itemstyle_opts` 后页面能构建，但截图里**词云区域仍为空白**；
  4. `build_dashboard.py` 原先调用 2.x 的 `dump_options_with_quotes()`，1.2.1 只有 `dump_options()`，导致 JSON 序列化异常；API 用 `json.loads(chart.dump_options())` 在存在 `JsCode` 格式化器时直接失败。
- **人工排查过程**：
  1. 逐类用 `inspect.signature` 对比已安装 pyecharts 1.2.1 与代码调用的 option 类，定位不兼容参数；
  2. 词云空白时先怀疑异步加载，写注入脚本捕获 `window.onerror`，确认无 JS 异常、9 个 canvas 都在；再用 Git 里旧版构建 HTML 做静态对比，发现 1.2.1 生成的词云 series 把 `gridSize` 拼成了 `girdSize`，且数据项 `textStyle` 是旧版 `{normal:{color}}` 嵌套结构，而新版插件读 `textStyle.color` 导致全透明；
  3. 截图仍空白时继续对比“旧 HTML 在新 Edge headless 下也空白”，从而确认是无头浏览器异步时序问题，改用 CDP 等待真实 8 秒后截图，词云正常显示。
- **根因**：AI 按 pyecharts 2.x 文档生成代码，但本机安装 1.2.1；同时口碑/截图工具对异步 canvas 图表存在时序盲区，容易误判为代码 Bug。
- **修复方案**：
  - `theme.toolbox()` 改为向 1.2.1 传原生 feature 字典；`VisualMapOpts` 构造后补 `show/itemWidth/itemHeight`；
  - `build_dashboard.py` 改用 1.2.1 的 `dump_options()`；`app.py` 改用 `get_options()`；
  - `charts.py` 对 WordCloud 做两处兼容后处理：`girdSize→gridSize`（保留旧键兼容）和展平数据项 `textStyle.normal`；
  - 顺带修复图③散点在 1.2.1 下为空（1.2.1 `Scatter.add_yaxis` 会与空 xaxis zip）、图⑦标签重叠、图⑧ %/pp 同图混标、顶栏硬编码 3,981 等问题；
  - requirements/README 统一锁定 `pyecharts==1.2.1`。
- **验证结果**：`python -m src.dashboard.build_dashboard` 退出码 0；`/api/charts` 200 且 count=9；CDP 截图（`report/screenshots/大屏全览.png`）确认 9 图（含词云）完整、顶栏显示 3,803；`tests/test_repro.py` 中大屏结构与 API 测试通过。
- **对应提交 / 证据**：本轮整改提交；`src/dashboard/theme.py`、`charts.py`、`build_dashboard.py`、`app.py`、`requirements.txt`。
- **经验总结**：AI 给出的“能运行”判断必须落到真实环境复测；遇到图表空白要区分“数据/配置错误”与“截图时机/异步渲染”，用控制台错误 + 新旧输出对比定位，而不是反复改样式。

---

## 案例 3：AI 只查了 `\ufffd` 漏掉十六进制转义脏文本；以及“实时”页面其实是随机抖动

- **参与角色**：B（采集）+ C（清洗）+ A（审计）
- **场景与目标**：课程任务书要求清洗环节处理缺失、重复、异常、格式统一与多源合并；D 的标注任务书写了“禁止随机/静态快照伪装实时”。原实现声称已完成清洗与 WS 实时监控。
- **关键 Prompt（整改审计时实际使用）**：
  > “抽查 clean_data.csv 的字段完整性、编码、时间格式、去重、样本量与聚合一致性；并验证 WebSocket 实时监控是否满足任务书‘至少 2 项真实流式计算’，不要只看接口是否返回 200。”
- **AI 初版输出 / 问题**：
  1. **编码漏检**：早期 QC/清洗只检查了 Unicode 替换符 `\ufffd`，结论“无乱码”；全量扫描发现原始描述 57 行含编码转义/字面实体（452 处十六进制转义 + 24 处字面实体，如 `xff0c;`、`x5c;n`、`ldquo;`、`rdquo;` 等），且 `collected_at` 原始数据混用 `2026-11-30T...` 与 `2026-12-04 ...` 两种格式（2,781 / 1,200 行）；
  2. **伪实时**：`app.py` 的 `/ws/realtime` 每秒重读整份 CSV，只对岗位总数加 `random.randint(-3, 3)` 抖动；实测连续帧 `total_jobs` 为 3803→3801→3805，而 AI 占比、平均技能数、薪资中位数完全不变；没有滑动窗口、TPS、阈值告警、热词或 `deque` 缓冲；
  3. **硬编码数字**：大屏顶栏写死“岗位 3,981 条 · 覆盖城市 105 座”，KPI 卡却显示 3,803；chart8 把百分点差（AI 占比 +0.89）和相对变化率（岗位数 +49.68%）统一标成“变化率(%)”。
- **人工排查过程**：
  1. 对 `description` / `description_clean` 用正则 `[0-9a-f]{2,4};` 与 `\ufffd` 双指标全量扫描，抽到原行 `...卫生xff0c;包食宿...` 对照归档 mohrss 原文，确认是解码残留而非正常文本；
  2. 读 `/ws/realtime` 源码看到 `random.randint` 并抓取连续 3 帧；确认没有任何窗口/TPS/告警逻辑，属于“接口看起来实时、数据是伪造”；
  3. 用 `clean_data.csv` 与 `agg/` 逐项重算：3,981 → 去重 3,804 vs clean 3,803（差 `mohrss:81850947`），chart5 合计 3,793 vs 3,803（剔除全国 7+香港 3），AI 相关占比按 clean 全量是 853/3,803=22.43%；发现旧文档中 1,173、42.9%、Python 29.3% 等口径已过时。
- **根因**：AI 默认按“任务字面 + 正常样本”写代码：QC 只想到 `\ufffd`；WS 为了演示“有变化”加了随机数；前端为了排版直接写死业务数字。缺少基于全量数据的对账与验收测试。
- **修复 / 处置方案**：
  - 本轮已落实：`stats.py` 输出 chart8 新增 `change_abs/change_unit/unit/note`，UI 按 %/pp 分别标注；顶栏改为动态占位（3,803 / 105 / 54）；来源薪资趋势合并 mohrss 两批使全职 n=1,843；契约校验新增 chart8/chart5 断言；报告与 PPT 统一以 `docs/数字对账表.md` 为准；
  - 已建立整改任务：B-02/C-02（编码/时间/缺失修复与 QC 规则）、C-03（全部 agg 对账）、C-06（真实流计算引擎：滑动窗口/TPS/阈值告警/热词 + deque + 确定性回放）、D-02（去随机、真实回放、重连/心跳/广播）；在未完成前，契约、报告与答辩统一如实标注 WS 为“演示原型，非真实流计算”；
  - 旧文档顶部/README 加入口径与路径校正提示，避免继续引用过时数字。
- **验证结果**：`verify_contract.py` 69 项通过；`reconcile.py` 50/50；`unittest` 44 项（缺 httpx2 时 API/WS 2 项跳过）；`tests/test_repro.py` 断言 chart8 单位/n1/n2、chart5 3,793+10=3,803、顶栏不再出现 3,981；`docs/PII扫描报告.md` 0 命中；`docs/数字对账表.md` 登记并关闭可见冲突。C 轮已完成编码/时间/去重修复与真实流计算引擎；WS 接入挂 D-02。
- **对应提交 / 证据**：本轮整改提交（`stats.py`、`verify_contract.py`、`charts.py`、`template.html`、`build_dashboard.py`、`tests/test_repro.py`、`docs/数字对账表.md`）。
- **经验总结**：AI 生成的“看起来合理”的结果最容易通过人工直觉检查——必须用全量数据对账、连续帧采样、异常样本扫描来验证；发现造假/漏检时优先如实披露并建立可验收的整改标准，不在报告里继续沿用。

---

## 提交索引

| 案例 | 本轮修复提交 | 相关文件 |
|---|---|---|
| 案例 1 | `914c5d6` | `src/analysis/stats.py`、`src/analysis/verify_contract.py`、`tests/test_repro.py` |
| 案例 2 | `914c5d6` | `src/dashboard/theme.py`、`src/dashboard/charts.py`、`src/dashboard/build_dashboard.py`、`src/dashboard/app.py`、`requirements.txt` |
| 案例 3 | `914c5d6` | `src/analysis/stats.py`、`src/dashboard/charts.py`、`src/dashboard/filter_engine.py`、`src/dashboard/template.html`、`docs/数字对账表.md`、`docs/接口契约.md` |

> C 轮已完成 C-02/C-06 并登记于 `a92224d`；剩余跨角色项 B-02 采集端加固、D-02 WS 接入待办。
