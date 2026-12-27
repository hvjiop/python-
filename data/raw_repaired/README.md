# data/raw_repaired — mohrss 编码修复层（B-02）

- `mohrss_2026W1_repaired.csv`（1,200 行，实际修复 2 条）
- `mohrss_2026W1_strat_repaired.csv`（895 行，实际修复 41 条）
- `repair_log.csv`：43 行逐字段前后对照；字段含 record_id、source_file、field、original_value、repaired_value、tokens_replaced、tokens_by_type、rule、repaired_at、source_record_hash、repaired_record_hash。
- `repair_diff.md`：可读样例；`repair_summary.json`：汇总；`MANIFEST.json`：两个修复件/日志哈希、来源 raw sha、逐文件 repaired 数、record_hash spec。

## 不可变性与链路

- 本目录是**修复件**，不覆盖 `data/raw/mohrss_*.csv`；raw 仍保留 43 条原始污染供审计。
- 每条 repaired CSV 同时保存 `source_record_hash`（原 raw 行哈希）与重算后的 `record_hash`（修复后原生字段），`verify_raw_archive.py` 核对 linkage；`repair_status=repaired/unchanged` 可区分。
- `organize_recent_data.py` 的 mohrss 两个 loader **只读本目录修复件**；C 的 clean 层不要二次替换 `xff0c;` 等（避免双重修复）；processed 残留检测 0。
- 规则：`x5c;n`→真实换行；`xHHHH;`→Unicode 字符；`xHH;`→Latin-1 字符；脱 & 的 `ldquo;/rdquo;/...`→对应标点；真实 HTML 实体 html.unescape。只改可识别转义，不做全局文本改写。
- 实测：raw 43 条/421 tokens（x5c;n 换行176、hex4 240、hex2 3、named2）；processed(dedup) 修复前 42 条→修复后 0；repaired 残留全 0。任务书写的46行是近似/混用，口径差异见 `docs/数据质量报告.md`。
