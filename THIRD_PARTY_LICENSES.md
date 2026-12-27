# 第三方组件与数据许可说明（THIRD PARTY NOTICES）

> 维护人：A（项目经理 & 数据架构）　|　更新日期：2026-12-27
> 说明：本项目为课程教学用途，随仓库/交付包分发的第三方前端资产、Python 依赖与地图数据如下。商业使用前请逐项复核原始许可证文本。

## 1. 随页面分发的静态资产

| 资产 | 文件 | 版本/来源 | 许可证 | 当前归档状态 |
|---|---|---|---|---|
| Apache ECharts | `src/dashboard/assets/echarts.js` | Apache ECharts 官方发行版（文件头含 ASF 许可声明） | Apache License 2.0 | 文件头声明保留；完整 Apache-2.0 文本见 https://www.apache.org/licenses/LICENSE-2.0 |
| ECharts WordCloud 插件 | `src/dashboard/assets/wordcloud.js` | 压缩文件头注明 “For license information please see echarts-wordcloud.min.js.LICENSE.txt” | 原插件随附许可证（以原发行包为准） | **缺口**：仓库未附 `echarts-wordcloud.min.js.LICENSE.txt`；已在优化任务书 D-06/A-07 中登记，需补入 `src/dashboard/assets/licenses/` 后再对外分发 |
| 中国地图 GeoJSON | `src/dashboard/assets/china.json` | 仅课堂演示用中国省级边界数据；文件未含审图号元数据 | 待核实 | **缺口**：未记录原始数据来源与审图号；不得用于公开出版或商业发布。公开/商用前须替换为国家测绘地理信息主管部门提供、带审图号的合规地图数据，或改用无版权争议的示意图 |

**处理建议（在补齐前）**：所有对外材料（报告、PPT、答辩、大屏）注明“中国地图仅用于课堂演示，不作公开出版/商业发布”；补入 ECharts WordCloud 原许可证文件与地图来源/审图号记录后再变更本说明。

## 2. Python 依赖（通过 requirements.txt 安装，不随仓库源码再分发）

| 依赖 | 精确版本 | 许可证（上游） |
|---|---|---|
| pandas / numpy | 2.3.3 / 1.26.4 | BSD-3-Clause / BSD-3-Clause |
| requests / beautifulsoup4 / lxml | 2.32.5 / 4.15.0 / 6.1.1 | Apache-2.0 / MIT / BSD-3-Clause |
| pyecharts / prettytable / jinja2 | 1.2.1 / 3.18.0 / 3.1.6 | MIT / BSD-3-Clause / BSD-3-Clause |
| openpyxl | 3.1.5 | MIT |
| fastapi / uvicorn | 0.143.0 / 0.54.0 | MIT / BSD-3-Clause |
| python-docx / python-pptx / pillow / matplotlib | 1.2.0 / 1.0.2 / 12.0.0 / 3.10.7 | MIT / MIT / HPND / PSF-based |
| pypdf | 6.11.0 | BSD-3-Clause |

> 具体许可证文本请以各包发行说明为准；本表为课程交付记录，不替代法律意见。

## 3. 数据来源与使用边界

- 数据来源包括实习僧公开实习岗位页面、中国公共招聘网公开岗位信息及公开考研/公考历史数据（详见 `docs/合规与版权声明.md`）。
- 原始数据仅用于《Python 数据分析与可视化》课程作业与课堂答辩，不用于商业转售、二次分发或对个人的画像/招聘决策。
- 原始数据版权归原网站/发布方所有；本项目仅保留为教学分析所需的有限副本，未改变原始记录含义。

## 4. 本项目自有许可

- 自写代码与文档：MIT License，见根目录 `LICENSE`（仅覆盖项目组原创部分）。
- 引用/修改第三方代码时须保留原许可声明；若移除上述“缺口”中任一资产，须同步更新本文件与 README。
