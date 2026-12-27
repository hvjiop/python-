# data/raw — canonical raw 归档（B-01）

> canonical = 只新增统一信封列，不改写原生字段内容。raw 保持原始（未修复）状态；文本修复件在 `data/raw_repaired/`。每个数据文件都有同 stem 的 `.manifest.json`；总清单 `MANIFEST.json`。

## 1. 文件清单与数量

| 文件 | 来源 / 批次 | 行数 | provenance | source_url | 原始请求日志 |
|---|---|---:|---|---|---|
| `shixiseng_2026W1_raw.csv` | 实习僧 2026W1 归档 | 832 | `legacy_archive` | 832 有效，uuid 规则重建（origin 标明） | 无（缺失） |
| `shixiseng_2026-12_raw.csv` | 实习僧本次 W2 | 1,200 | `live_capture` | 1,200 有效 100% | `evidence/requests_log.jsonl` 可核验 |
| `mohrss_2026W1_raw.csv` | 公共招聘网 W1 默认翻页归档 | 1,200 | `legacy_archive` | 0（空） | 无（缺失） |
| `mohrss_2026W1_strat_raw.csv` | 公共招聘网 W1 城市分层归档 | 895 | `legacy_archive` | 0（空） | 无（缺失） |
| `history_2026-12_raw.csv` | 公考/考研历史（华图+公开转录+带 URL 种子） | 54 | `curated_public_source` | 54 有效 | 部分网络页，非逐条请求产生 |
| `raw_data.csv` | 上表前 4 个岗位来源的合并规范视图 | **4,127** | live1,200 / legacy2,927 | 2,032 有效（实习僧）；mohrss 2,095 空 | 合并不改变溯源 |

- `raw_data.csv` 是**岗位类**合并视图（不含历史 54 行；历史单独 `history_2026-12_raw.csv`）。统一了列名/单位，但权威原生记录以分来源 raw 为准；`record_hash` 从源文件携带，可按 record_id 回查源文件复算。
- 岗位 raw 合计 4,127 → processed 分析主表 3,803 的逐条剔除（324）见 `data/processed/removed_records.csv` 与 `docs/对账与去重口径.md`。

## 2. 信封字段

| 字段 | 说明 |
|---|---|
| `record_id` | 统一主键：`mohrss:<job_id>` / `shixiseng:<uuid>` / `history:<category>:<job_or_school>:<year>` |
| `source` | 采集来源大类：shixiseng / mohrss / history |
| `crawl_batch` | 批次：2026W1 / 2026W1_strat / 2026-12 |
| `provenance_level` | `live_capture`（本次有日志）/ `legacy_archive`（旧归档，原日志缺失）/ `curated_public_source`（带来源 URL 历史转录） |
| `source_url` | 新采集 100% 合法非空；legacy mohrss 无私造保持空；W1 实习僧由 uuid 规则重建在 `source_url_origin` 标明 |
| `source_url_origin` | `captured` / `reconstructed_from_uuid` / `missing_in_archive` / `provided_in_source_record` |
| `crawled_at` | 统一 `YYYY-MM-DD HH:MM:SS`；W1 实习僧来自归档 payload.crawl_time，mohrss 为 archive loaded_at（不是逐请求时间，origin 标明） |
| `crawled_at_origin` | `collected_at` / `payload.crawl_time` / `archive_loaded_at` |
| `record_hash` | SHA256(原生字段按名排序后的 UTF-8 JSON 数组)，规范见各 manifest `record_hash_spec` |
| `schema_version` | `raw_v2` |

各源原生字段（不含信封）见 `src/pipeline/common.py::NATIVE_FIELDS` 或该文件 manifest 的 `record_hash_spec.fields`。例如 shixiseng W2 保留原 19 列（job_title…description），mohrss 保留 raw_mohrss 的原 22 列含 payload。

## 3. provenance 分级（raw 岗位 4,127）

| provenance_level | 行数 | 含义 | 结论强度 |
|---|---:|---|---|
| `live_capture` | 1,200 | 本次实习僧 W2 实际采集；真实请求日志+事后抽样截屏 | 源级可核验；不能保证每条当前仍在招 |
| `legacy_archive` | 2,927 | W1 实习僧 832 + mohrss W1 1,200 + 分层 895；只存归档 JSON/DB，无原请求日志/截屏 | 仅归档级溯源（record_hash+原底稿），不宣称可逐条回访；mohrss 无 URL |
| `curated_public_source` | 54 | 历史 raw：每条有公开 source_url 的转录/种子 | 可回公开来源核对；不是招聘双期样本 |

## 4. manifest 字段（逐文件）

`manifest_schema_version,name=raw_manifest_v2`；`file,path,sha256,bytes,encoding= utf-8-sig,record_count,source,crawl_batch,provenance_primary,provenance_counts,crawl_start,crawl_end,time_basis,pages_fetched,pages_failed,request_interval_sec(及 design/observed),request_stats,script,record_hash_spec,source_url_coverage,config_version,config_sha256,warnings`。

- legacy 的 `pages_fetched/pages_failed/request_interval_sec=null`（明确不可得，不补造）；W2 的由真实日志统计；`warnings` 写明缺口。
- 独立校验：`python verify_raw_archive.py` 当前 PASS 115 项：逐文件 sha/bytes/rowcount、信封非空、crawled_at 格式、provenance 计数、record_hash 重算、source_url 计数、合并视图哈希=源文件并集、修复件 linkage/残留0。

## 5. 其他子目录

- `verify_shots/`：10 张 W2 抽样截屏 PNG + `screenshot_index.csv`/`MANIFEST.json`/`README.md`；文件名 record_id 的 `:`→`__`（Windows 限制），映射见索引。生成方式/时效披露见 `docs/采集证据说明.md`。
- `evidence/`：真实请求日志原样拷贝 + 归一化 + 证据 MANIFEST + 说明；`screenshot_snapshots/` 是 10 张截屏的离线渲染快照。
- `*.manifest.json` 是可机读权威；本 README 是人工导读，数字如不一致以脚本复算/verify 输出为准。`build_raw_archive.py` 生成时不会读取已修复文本；原始底稿 `_archive/prototype/data/` 保持只读并在 `MANIFEST.json::originals_readonly` 记哈希。
