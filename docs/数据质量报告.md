# 数据质量报告（B-02 / B-03 整改后 canonical 口径）

- 生成时间：2026-12-27 18:07:35；脚本：`qc.py`；机器可读：`data/processed/qc_report.json`。
- 输入：`jobs_recent_1y.csv` 3,981 行（一年内全集）；`jobs_recent_1y_dedup.csv` 3,803 行（canonical 分析主表）。
- **总体结论：PASS，fatal=0，失败规则=0，已知薪资异常保留标记 2 条。**

## 1. 编码修复（raw 原始件不改，raw_repaired 单独留痕）

- 归档 mohrss 原始件扫描 2095 行：命中 43 条记录、421 个转义 token（x5c;n 换行 176、4 位 hex 240、2 位 hex 3、ldquo;/rdquo; 2）。
- 修复规则：`x5c;n`→真实换行；`xHHHH;`→Unicode 字符；`xHH;`→Latin-1 字符；`ldquo;`/`rdquo;` 等→对应标点；真实 HTML 实体→html.unescape。不改写其他文本。
- 修复前 canonical processed（dedup 口径）含污染 42 行（mohrss W1 2 行 + 分层 40 行），修复后 `processed_after_polluted_records=0`，`processed_after_hits={'hex_escape': 0, 'named_entity_residue': 0, 'replacement_char': 0, 'html_entity': 0, 'literal_backslash_escape': 0, 'control_char': 0}`。
- raw_repaired 扫描 2095 行，残留 {'hex_escape': 0, 'named_entity_residue': 0, 'replacement_char': 0, 'html_entity': 0, 'literal_backslash_escape': 0, 'control_char': 0}；原始 raw 仍保留污染供审计，修复件与日志见 `data/raw_repaired/repair_log.csv`、`repair_diff.md`。
- 说明：任务书写的“46 行”与仓库实物不一致。按本仓库脚本可复算：raw mohrss 43 条、canonical processed 42 条；另一个 46 恰好是归档 `SALARY_ZERO` fatal 剔除行数，不能把两个口径混用。

## 2. 时间标准化与缺失 fallback

- `collected_at`：3,803 / 3,803 匹配 `YYYY-MM-DD HH:MM:SS`，无效 0 条，含 T 的 0 条；规范化前含 T 2,781 条已统一为空格格式。
- `publish_date`：缺失 785 / 3,803 = 20.64%；全部来自实习僧 2026W1 归档。`publish_date_missing=1` 与缺失完全一致（mismatch=0），`date_basis=collected_at`（mismatch=0）。
- fallback 规则：有 publish_date 用发布日期；缺失时不编造，用 collected_at 的日期部分做一年内过滤并显式打标。

## 3. 字段缺失率（canonical dedup 3,803 行；全字段逐条见 qc_missing_values.csv）

| 字段 | 非空 | 缺失 | 缺失率 | 是否核心必填 |
|---|---:|---:|---:|---|
| `record_id` | 3,803 | 0 | 0.00% | 是 |
| `source` | 3,803 | 0 | 0.00% | 是 |
| `job_title` | 3,803 | 0 | 0.00% | 是 |
| `company` | 3,803 | 0 | 0.00% | 是 |
| `city` | 3,803 | 0 | 0.00% | 是 |
| `salary_raw` | 3,803 | 0 | 0.00% | 是 |
| `salary_min` | 3,612 | 191 | 5.02% | 否 |
| `salary_max` | 3,612 | 191 | 5.02% | 否 |
| `salary_unit` | 3,612 | 191 | 5.02% | 否 |
| `education` | 3,803 | 0 | 0.00% | 是 |
| `experience` | 3,803 | 0 | 0.00% | 是 |
| `industry` | 1,175 | 2,628 | 69.10% | 否 |
| `skills` | 1,793 | 2,010 | 52.85% | 否 |
| `publish_date` | 3,018 | 785 | 20.64% | 否 |
| `collected_at` | 3,803 | 0 | 0.00% | 是 |
| `description` | 3,803 | 0 | 0.00% | 否 |
| `headcount` | 1,191 | 2,612 | 68.68% | 否 |
| `job_category` | 1,833 | 1,970 | 51.80% | 否 |
| `source_url` | 1,960 | 1,843 | 48.46% | 否 |
| `days_per_week` | 1,960 | 1,843 | 48.46% | 否 |
| `duration` | 1,960 | 1,843 | 48.46% | 否 |
| `provenance_level` | 3,803 | 0 | 0.00% | 是 |
| `record_hash` | 3,803 | 0 | 0.00% | 是 |

说明：`education`/`experience` 非空率 100% 包含 mohrss 与 W1 的占位值“未标注”，不等于真实可用率；其余缺失均按上表原样保留，不静默补值。

## 4. 薪资校验（保留原值并标记，不静默删除）

- 全量 3,981：可解析 3,782；薪资面议 199；无法解析 0。
- 异常 2 条（与旧校验口径一致，均在 dedup 主表保留）：

| record_id | salary_raw | 解析 | 月薪估算（元） | 异常类型 | 处置 |
|---|---|---|---|---|---|
| `shixiseng:inn_g0ncd8kviimv` | `100-0/天` | 100–0 元/天 | 2175.0–0.0 | salary_min_gt_max | 保留原值、标记 warn，不参与薪资统计 |
| `shixiseng:inn_nzs1jintkvdw` | `5-10/天` | 5–10 元/天 | 108.75–217.5 | salary_monthly_out_of_1k_100k | 保留原值、标记 warn，不参与薪资统计 |

合理区间：月薪估算 1,000–100,000 元；`元/天 × 21.75`，`元/月 ×1`，`K/月 ×1000`；面议不判异常。

## 5. 去重与主键

- 全集 3,981 行 record_id 唯一；去重主表 3,803 行唯一。业务重复 178 条标记 `is_business_duplicate=1`，分布在 140 组；3981 − 178 = 3803。
- 统一业务键（城市去“市”后缀）只新增剔除 `mohrss:81850947`；逐条 ID 与保留代表见 `docs/对账与去重口径.md`、`data/processed/dedup_removed.csv`。

## 6. provenance 与 URL

- provenance 计数：`{'live_capture': 1175, 'legacy_archive': 2628}`。URL 合法 1,960 / 3,803 = 51.54%。
- 非空 URL 全部合法（invalid=0）；`live_capture` 缺 URL 0 条；`legacy_archive` 缺 URL 1,843 条（mohrss 全部），保持空值并显式标注，不宣称可逐条回访。

## 7. 规则与阈值（逐项 PASS/FAIL）

| 规则 | 检查项 | 观测 | 阈值 / 口径 | 结果 |
|---|---|---|---|---|
| R01 | 核心字段 100% 非空 | 缺失核心字段=[] | 所有 required 字段 missing=0 | **PASS** |
| R02 | 编码转义残留 = 0（After repair） | processed hits={'hex_escape': 0, 'named_entity_residue': 0, 'replacement_char': 0, 'html_entity': 0, 'literal_backslash_escape': 0, 'control_char': 0}; processed polluted records=0 | hex/named residue/replacement char/literal escape/control char 全部 = 0 | **PASS** |
| R03 | HTML 实体未解码命中已处置 | processed html_entity_hits=0 | html_entity_hits=0；若命中必须记录处置 | **PASS** |
| R04 | collected_at 单一时间格式且可解析 | invalid=0; 含T=0; 总数=3803 | 100% 匹配 ^20\d{2}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$，可解析率 100% | **PASS** |
| R05 | publish_date 缺失 fallback 与标志一致 | missing=785; flag_mismatch=0; basis_mismatch=0; invalid=0 | publish_date_missing 与缺失一致；缺失者 date_basis=collected_at；无效日期=0 | **PASS** |
| R06 | 时间可解析率 100% | collected_at_invalid=0; publish_invalid=0 | 全部可解析 | **PASS** |
| R07 | URL 合法性与 provenance 一致 | invalid_nonempty=0; flag_mismatch=0; live_missing=0; valid_url=1960/3803 | 非空 URL 100% 合法；live_capture source_url 100% 非空合法；legacy 允许空值并显式标注 | **PASS** |
| R08 | record_id 唯一 | full 3981/3981; dedup 3803/3803 | full 与 dedup 的 record_id 均唯一 | **PASS** |
| R09 | 业务去重守恒与 dedup 集合一致 | full=3981; dedup=3803; flagged_dup=178; removed=178; groups=140; dedup_keys_unique=True | 3981 − 178 = 3803；dedup = full 中 is_business_duplicate=0 的集合；dedup 内业务键唯一 | **PASS** |
| R10 | 薪资可解析（面议除外） | parsed=3782; negotiable=199; unparseable=0 | unparseable=0；面议保留空金额、不计异常 | **PASS** |
| R11 | 薪资上下限/合理区间异常已标记 | anomaly_records=2; types={'salary_min_gt_max': 1, 'salary_monthly_out_of_1k_100k': 1}; ids=['shixiseng:inn_g0ncd8kviimv', 'shixiseng:inn_nzs1jintkvdw'] | 保留并标记已知 2 条：min>max 1 条；月薪<1K 1 条；不做静默删除/改写 | **PASS** |
| R12 | 异常长度/空描述 | short_title=0; long_title=0; long_desc>20000=0; empty_desc=0 | 岗位名 2–100 字符；描述 1–20,000 字符；阈值写入报告 | **PASS** |
| R13 | provenance_level 显式且合法 | counts={'live_capture': 1175, 'legacy_archive': 2628}; invalid=0 | 每条记录属于 live_capture / legacy_archive / curated_public_source 之一 | **PASS** |
| R14 | record_hash 为 64 位十六进制 SHA256 | invalid=0 | invalid=0 | **PASS** |

## 8. 异常清单与处置

- `data/processed/qc_issues.csv`：2,808 行，按规则：{'R11': 2, 'R09': 178, 'R05': 785, 'R07': 1843}。含薪资 warn 2 条、业务重复 info 178 条、publish_date 缺失 info 785 条、legacy 无 URL info 1,843 条（同一记录可多行）。
- `data/processed/qc_missing_values.csv`：23,947 行逐条缺失留痕（record_id + 字段 + 原值空 + 处置动作），不静默补值。
- 每条异常/缺失都带 record_id，可回查 `jobs_recent_1y.csv` / `jobs_recent_1y_dedup.csv` 原记录与 `data/raw_repaired` 修复件。

## 9. 复跑

```powershell
python organize_recent_data.py --cutoff 2025-12-04
python qc.py            # 离线；fatal=0 退出码 0
pytest -q tests/test_qc_rules.py tests/test_qc_pipeline.py
```

## 10. 结论与边界

- 编码残留、时间格式、核心字段、URL、去重守恒、provenance、record_hash 硬规则全部 PASS，fatal=0。
- 2 条薪资异常保留并逐条标记；mohrss 无 URL、实习僧 W1 无发布日期属于已披露的源数据/归档限制，不通过删改数据“做干净”。
