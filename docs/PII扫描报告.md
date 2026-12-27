# PII 扫描报告

> 生成：`python tools/pii_scan.py`　|　扫描对象：raw + clean 全量文本字段
> 覆盖模式：中国大陆手机号、邮箱、18 位身份证号（正则匹配，仅做字段级扫描）

## 汇总

- 扫描组合数：18；总命中：**0**；未处理的 PII 命中 = **0**。
- 结论：公开岗位文本字段未检出手机号/邮箱/身份证号模式；仍建议在发布/商用前做人工抽检并遵循 `docs/合规与版权声明.md`。

## 明细

| 文件 | 字段 | 模式 | 命中数 | 结论 |
|---|---|---|---:|---|
| data/raw_jobs.csv | description | 手机号 | 0 | PASS |
| data/raw_jobs.csv | description | 邮箱 | 0 | PASS |
| data/raw_jobs.csv | description | 身份证号 | 0 | PASS |
| data/raw_jobs.csv | company | 手机号 | 0 | PASS |
| data/raw_jobs.csv | company | 邮箱 | 0 | PASS |
| data/raw_jobs.csv | company | 身份证号 | 0 | PASS |
| data/clean/clean_data.csv | description | 手机号 | 0 | PASS |
| data/clean/clean_data.csv | description | 邮箱 | 0 | PASS |
| data/clean/clean_data.csv | description | 身份证号 | 0 | PASS |
| data/clean/clean_data.csv | description_clean | 手机号 | 0 | PASS |
| data/clean/clean_data.csv | description_clean | 邮箱 | 0 | PASS |
| data/clean/clean_data.csv | description_clean | 身份证号 | 0 | PASS |
| data/clean/clean_data.csv | job_title | 手机号 | 0 | PASS |
| data/clean/clean_data.csv | job_title | 邮箱 | 0 | PASS |
| data/clean/clean_data.csv | job_title | 身份证号 | 0 | PASS |
| data/clean/clean_data.csv | company | 手机号 | 0 | PASS |
| data/clean/clean_data.csv | company | 邮箱 | 0 | PASS |
| data/clean/clean_data.csv | company | 身份证号 | 0 | PASS |
