# 招聘岗位与公考/考研历史数据采集器（导出包）

这是项目爬虫与质量校验部分的最小可运行导出包，不包含完整数据文件、日志和 Git 历史。

## 1. 包含文件

```text
spider.py              # 采集主脚本：实习僧岗位 + 公考/考研历史
demo_probe.py          # 最小可抓取性 Demo（1 页列表 + 10 条详情）
qc.py                  # 质量校验：完整性、去重、薪资范围、真实性回访
requirements.txt       # 最小依赖
data/history_seed.csv  # 源B人工核对的公开历史数据（带来源 URL）
data/demo_sample.csv   # Demo 样例输出（10 条）
docs/data_dictionary.md# 字段字典
```

## 2. 环境

- Python 3.10+
- Windows / macOS / Linux 均可
- 依赖：

```powershell
pip install -r requirements.txt
```

`requirements.txt` 只包含：

```text
requests>=2.31
beautifulsoup4>=4.12
```

## 3. 快速运行

```powershell
# 1) 最小 Demo：抓 1 页列表 + 10 条详情
python demo_probe.py

# 2) 采集实习僧岗位：目标 1200 条，含详情页补全
python spider.py --source shixiseng --target 1200 --pages 70 --resume

# 3) 采集历史数据：华图国考统计 + 考研国家线 + history_seed.csv
python spider.py --source history

# 4) 质量校验：默认回访 10 条原始页面
python qc.py --verify-sample 10
```

如果中断，直接加 `--resume` 重跑：列表索引在 `data/jobs_index.json`，明细断点在 `data/raw_jobs.jsonl`。

## 4. 输出文件

运行后会在 `data/` 下生成：

```text
jobs_index.json      # 列表页索引
raw_jobs.jsonl       # 明细断点，可 resume
raw_jobs.csv         # 源A 原始岗位
raw_history.csv      # 源B 历史数据
clean_jobs.csv       # 去重后岗位（附质检标记）
clean_jobs_valid.csv # 去重且无阻断性问题
clean_history.csv    # 去重后历史数据
qc_jobs_issues.csv   # 岗位异常/缺失清单
qc_history_issues.csv
authenticity_sample.csv
```

字段口径见 `docs/data_dictionary.md`。

## 5. 实习僧字段来源

| 字段 | 来源 |
|---|---|
| job_title | 详情页 `.new_job_name` |
| company | 详情页 `.com-name` |
| salary_raw | 详情页 `.job_money` |
| education | 详情页 `.job_academic` |
| experience | 详情页正文关键词匹配，未命中记“未标注” |
| city | 详情页 `.job_position` |
| skills | 职位描述关键词抽取，弱字段 |
| industry | 列表页 SSR 的 `industry` |
| publish_date | 详情页 `.job_date` |

## 6. 反爬与合规

- 单线程，`1.0-1.8` 秒随机延时，不做并发。
- 失败重试 3 次；连续失败 8 次自动停止。
- 只抓公开岗位页面；不登录、不采简历/联系方式、不破解验证码或 WAF。
- 每个请求写 `logs/requests.jsonl`：URL、状态码、字节数、耗时、是否 block。
- 拉勾为阿里云 WAF、V2EX 在当前网络不可达，未做绕过；主源使用实习僧。

## 7. 常见问题

**Q：为什么列表页标题会缺字？**  
实习僧列表页用 PUA 图标字体替换了部分汉字，详情页标题是正常的；脚本统一从详情页取 `job_title`。

**Q：为什么 `experience` 很多是“未标注”？**  
实习岗位普遍不写经验要求；没有命中“经验不限/经验优先/1-3年”等模式时保持“未标注”，不推断。

**Q：`skills` 为什么有空值？**  
站点没有标准技能标签，`skills` 是从职位描述按词典抽取的弱字段；描述未提技能时为空，不按行业硬填。

**Q：历史数据为什么有些行没有招录/报名人数？**  
只有“国考-全国汇总”类记录有这两个数；“国考合格线”“考研国家线”等记录，公开来源只公布分数线。
