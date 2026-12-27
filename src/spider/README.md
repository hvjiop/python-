# src/spider — 采集工程说明（B-04 整改后）

## 1. 入口与环境

- **唯一联网入口**：`python -m src.spider --source shixiseng|history|all [--resume]`。`src/spider/cli.py` 将联网模式委托给根 `spider.py` 的既有实测实现（根 `spider.py` 保留兼容入口；两者不是两套爬虫，逻辑同一份）。root `spider.py` 仍可直接运行。
- **离线 fixture 入口**：`python -m src.spider --fixtures-dir tests/fixtures --source all`；只读本地真实响应裁剪，不联网。
- 环境：Python 3.10+（本机 3.14，`D:\py\python.exe`）；`pip install -r requirements.txt`（requests、beautifulsoup4、openpyxl、Pillow、pytest；PPT 可选 python-pptx/lxml）。
- 当前联网模式只启用 `shixiseng/history/all`；`mohrss`、`kaoyan` 仅交付离线解析器与真实 fixture，不冒充可重跑采集。历史 W1/mohrss 归档不重抓。

## 2. 文件与职责

| 文件 | 作用 |
|---|---|
| `parsers.py` | 纯解析函数，不写库不联网：`parse_shixiseng_list`、`extract_shixiseng_uuids`、`parse_shixiseng_detail`、`parse_mohrss_page/parse_mohrss_pages`、`parse_kaoyan_lines/parse_kaoyan`、`parse_salary`（封装薪资解析） |
| `cli.py` | `--source/--config/--out/--limit/--fixtures-dir/--dry-run`，联网透传 `--target/--pages/--resume/--keep/--delay-min/--delay-max/--timeout/--retries` |
| `__init__.py` / `__main__.py` | 导出解析器；支持 `python -m src.spider` |
| 根 `spider.py` | 实际联网 HttpClient/限速重试、实习僧 Nuxt/详情解析、历史数据合并；读取 `crawl_config.json` |
| `tests/fixtures/` | 2026-12-27 真实响应裁剪/脱敏；见 fixture README/SOURCES/EXPECTED |
| `tests/test_spider_parsers.py` | 25 个左右 parser/CLI 用例；离线可跑 |

## 3. 配置项（`crawl_config.json` v1.0，脚本实际读取）

| 配置 | 实际值 | 代码读取/校验 |
|---|---|---|
| `request.user_agent` | Chrome/120.0.0.0 Windows UA | `spider.UA`、HttpClient session；verify PASS |
| `request.interval_sec` | `{min:1.0,max:1.8}` | `HttpClient(delay_min,delay_max)` + argparse 默认；每次 `_throttle` random.uniform |
| `request.timeout_sec` / `retries` | 25s / 3 | HttpClient.timeout/retries；argparse |
| `request.concurrency/single_threaded/proxy_enabled` | 1 / true / false | 单线程串行；无代理池 |
| `sources.shixiseng.target_records/max_pages` | 1200 / 80 | argparse 默认；run 目标参数 |
| `sources.shixiseng.list_url_template` | `.../interns?page={page}&type=intern` | `collect_shixiseng` 读取 |
| `sources.shixiseng.detail_url_template` | `.../intern/{job_id}` | 列表解析生成 source_url |
| `sources.mohrss.city_pool` | 36 城/区划码 | 归档代码/离线；city_total 交接 |
| `sources.kaoyan.url/years` | lnfsx / 2022–2026 | 离线 fixture 解析器对齐（不交付真实 raw） |

`verify_crawl_config.py`：20 项全部 PASS；`report/verification/config_consistency.json`。改配置要重新生成 manifest 的 `config_sha256`，且 W1 归档不可据此声称同参。

## 4. 运行命令

```powershell
# 正式联网采集（谨慎，遵守限速；默认续跑）
D:\py\python.exe -m src.spider --source shixiseng --target 1200 --resume
D:\py\python.exe -m src.spider --source history
# 离线完整解析（只写 report/offline_fixture_run，不计入 raw）
D:\py\python.exe -m src.spider --fixtures-dir tests/fixtures --source all
D:\py\python.exe -m src.spider --fixtures-dir tests/fixtures --source mohrss --limit 1 --out .tmp/demo
D:\py\python.exe -m src.spider --fixtures-dir tests/fixtures --dry-run
# 纯解析测试
D:\py\python.exe -m pytest -q tests/test_spider_parsers.py
```

离线 fixture 输出（默认 `report/offline_fixture_run/`）：`shixiseng_list.json`（20 卡）、`shixiseng_detail.json`（1 条）、`mohrss.json`（2 记录 + totalcount122172/totalpages6109）、`kaoyan.json`（14 学科 69 行）、`run.log`、`parse_events.jsonl`、`MANIFEST.json`、`NOTICE.md`。`EXPECTED.json` 逐项比对，不一致退出码非0；损坏输入（缺节点/坏 JSON/缺变量/缺文件）打印明确 ERROR 并非0，不写 manifest。`--dry-run` 不写文件。

## 5. 离线解析要点与坑

- **实习僧**：列表 __NUXT__ 是压缩 IIFE，参数映射需还原；**纯 uuid 正则在真实页面只能拿少数直写值（fixture 只有5/20）**，所以 `extract_shixiseng_uuids` 优先用 Nuxt 解析结果、正则只兜底（见测试）。详情用 `.new_job_name/.com-name/.job_money/.job_position/.job_academic/.job_date .cutom_font/.job_week/.job_time/.con-job`；缺字段回退列表 base，坏页面不崩。
- **公共招聘网**：`<input id="findjoblist" value='[JSON]'>`，属性中 `&#034;` 由 BeautifulSoup 还原；totalcount/totalpages 从 hidden input 读。坏页/坏 JSON 抛 `ParseError`，批量时指出第几页。
- **考研线**：`yearList` 是 JS 非严格 JSON（单引号/无引号键），tyhxList 是 JSON；`gjx.typea/typeb` 按年份**升序**，`dkx` 列表**降序**且自带 `year`。必须用 year 映射：哲学 A 类 2022→2026=[314,323,333,321,326]；2026 单科 A 41/62；2022 单科 A45/68、B42/63（别把2025的36/54错配到2022）。交叉学科只有4年(2023–2026)，不能全用全局5年数组硬配长度，用该学科 dkx 的 year 集合对齐。缺变量/坏 JSON/长度冲突抛 ParseError。
- **薪资**：`parse_salary("150-200/天")->(150,200,"元/天")`；`"5-8K"->(5,8,"K/月")`；`"5000-8000元/月"->(5000,8000,"元/月")`；面议/无数字->(None,None,unit)。解析器不修正异常：`100-0/天`、`5-10/天`原样给数，由 QC 保留标记 warn。

## 6. 请求规模估算（W2 实际可核验）

- 配置：目标1,200、列表最多80页（列表多翻8%余量）。
- 2026-12-04 实际：总 shixiseng 类请求1,276 attempts；成功1,269、失败7（全部读超时重试后补齐，blocked=0）；列表65页、详情唯一岗位1,200（含最初8条 demo 记录，正式续跑补其余1,192）。raw 交付1,200。
- 估算：列表≈65次 + 详情≈1,200次 + 重试≈失败页×最多2次；典型 1,265–1,300 次请求。单线程间隔1.0–1.8s，纯 sleep 约 25–35 分钟；另有响应耗时与重试退避（2s×attempt，blocked 8s×attempt，实际 blocked=0）。**实际规模以 `data/raw/evidence/requests_log.jsonl` 的计数为准，不在 README 写拍脑袋数字。**
- 历史：`raw_history.csv` 54 条中仅部分由网络页请求产生（本次窗口2页）；其余为带 URL 转录种子，不能按记录数估算请求数。

## 7. 反爬合规与 robots

- 单线程、无并发、无代理池、无 Cookie 登录、无验证码/WAF 绕过；只公开页面；仅采集岗位公开字段；processed 描述手机/邮箱脱敏；raw 归档含原始公开 payload，不在文档/README 散播联系方式。
- robots 实测（2026-12-27 17:39 前后，详见 `report/verification/robots_probe.json`）：shixiseng 200 空正文、mohrss 200 空正文、研招网 404、华图 200 有 Allow/Disallow 规则、GitHub 200 长规则。**空 robots/404 不等于授权**，只是没有 robots 禁止声明；站点条款未做法律审核，课程学习使用、不高频、不商业转载。
- 限速异常：站点会间歇 ReadTimeout（本轮事后复核多次超时），不要并发轰炸；失败按策略退避，连续详情失败8次停止，非零退出/明确日志提示。

## 8. 已知站点变更风险与维护

- 实习僧：Nuxt 结构、详情 CSS 类、登录/反爬；列表标题有 PUA 图标缺字→详情标题修复；页面过期/下线（事后再访4/10显示已下线）。改版只改 parser/selector，先跑 fixture 测试+离线 CLI，再小样本 live。
- mohrss：AREA 参数与 `area_` 字段有 bug，地区只用 `aab301` 区划码；学历/经验编码失效；salary_hi=0 的46条归档fatal保留raw不进processed；薪资/招聘人数缺失不猜。
- 研招网：内嵌JS变量格式可能改；真实 fixture 14学科不是22；本次仅解析器，不交 raw；若正式补采需另立批次、manifest、provenance。
- 编码：mohrss 源站缺反斜杠转义污染只能在 raw_repaired 修，raw 不动；验证器与 fixture 防回归。
- 任何改配置/解析规则：跑 `pytest -q tests`、离线 CLI `--dry-run`、`verify_crawl_config.py`；不要改历史 raw 文件来让测试变绿。
