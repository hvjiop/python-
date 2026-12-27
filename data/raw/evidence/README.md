# 采集证据：真实请求日志与抽样截屏

- 生成时间：2026-12-27 18:07:13；脚本 `build_evidence.py` / 截屏索引见下。
- 原始请求日志：`requests_raw_20261207.jsonl`，1851 行，字节级拷贝自 `logs/requests.jsonl`（sha256 `e2b021a3a70f84fa…`）。
- 归一化日志：`requests_log.jsonl`，1851 行；新增 timestamp/elapsed/interval_s/batch_label 等，原字段不改。
- 必需字段：`timestamp,url,status,elapsed,interval_s`；缺字段行数 0。`interval_s` = 相邻请求开始时间差（秒），首行为 0.0 并注 `first_request_no_previous`。
- 敏感信息：无 Cookie/Token/Authorization 字段；未采集简历/联系方式；URL 为公开页面。

## 批次归因（真实存在但有些不是 canonical 批次）

| batch_label | 行数 | 是否进入 canonical raw 证据统计 |
|---|---:|---|
| `shixiseng_2026-12` | 1276 | 是 |
| `shixiseng_rerun_2026-12-06_not_in_canonical_raw` | 331 | 否（保留但不混入） |
| `shixiseng_rerun_2026-12-07_not_in_canonical_raw` | 210 | 否（保留但不混入） |
| `demo_probe_after_capture_2026-12-04_not_in_raw` | 22 | 否（保留但不混入） |
| `history_preattempt_2026-12-04_not_in_archive` | 10 | 否（保留但不混入） |
| `history_2026-12` | 2 | 是 |

- 归入 canonical raw 的请求：1278 条；ok=1271，failed=7，blocked=0。
- 2026-12-06 23:03 之后与 2026-12-07 的补跑是真实发生过的重跑，raw 交付仍为 2026-12-04 批次；这些日志保留供审计，不冒充原批次、不计入其成功率。

## 原始采集日志

- `spider_run_20261207.log`：`logs/spider.log` 的字节级拷贝，记录运行开始/结束、列表/详情进度；无伪造。
- 历史 W1（实习僧 2026W1、mohrss 两批）没有原始请求日志；相关 manifest 中 pages_fetched/pages_failed/request_interval_sec=null 并明确 legacy，不补造。

## 抽样截屏

- `data/raw/verify_shots/` ≥10 张 PNG；索引 `data/raw/verify_shots/screenshot_index.csv` / `MANIFEST.json`。
- 截屏由真实详情页响应制作的离线快照经 Edge 无头浏览器渲染；快照来源/时间/哈希/标题公司匹配逐条见索引。

