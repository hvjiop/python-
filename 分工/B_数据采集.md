# 分工 B｜数据采集工程师

> **口径与路径校正提示（2026-12-27，A 维护）**：本文为历史阶段文档，部分路径/样本量/结论已被最终版本替代。引用前请以 docs/交付目录与路径清单.md、docs/接口契约.md（v2.0）、docs/数字对账表.md 与最终数据 data/clean/clean_data.csv（3,803 行）、data/clean/agg/ 为准；旧数字（如 1,173、1,043、42.9%、Python 29.3%）与旧路径（data/agg、src/spider/、src/storage/、logs/requests.jsonl、erify_shots、docs/team）不再代表最终状态。整改要求见 优化任务书/。


> **只读这一份就够。**
> 承担分值：数据采集与质量 **13 分**
> 排期统一看 [排期总表](../排期总表.md)，本文不重复
> 输出目录：`src/spider/`、`data/raw/`、`logs/`、`docs/`

---

## 一、你的角色定位

1. **你是整条链的源头。你交不出数据，全组都停。**
2. **你最大的风险是二期口径漂移。** W2 和 W4 参数不一致，双期对比直接作废，报告少一章。
3. **单纯「抓够 1000 条」只能拿及格。** 13 分里「数据真实有效」「爬虫稳定可复现」「反爬保护与日志」三项都要证据。

---

## 二、你的交付物

| 阶段 | 交付物 | 路径 |
|---|---|---|
| W1 | 主源爬虫 | `src/spider/spider_mohrss.py` |
| W1 | 实习僧爬虫 | `src/spider/spider_shixiseng.py` |
| W1 | 考研爬虫 | `src/spider/spider_kaoyan.py` |
| W1 | 行业代码映射表 | `docs/行业映射.md` |
| W1 | 源可行性 + 20 条样本 | `docs/源可行性.md` |
| W2 | 4 个数据集落盘 CSV + manifest | `data/raw/` |
| W2 | 采集日志 + 10 张截屏 | `logs/`、`data/raw/verify_shots/` |
| W2 | 数据质量报告 | `docs/数据质量报告.md` |
| W2 | 参数固化 | `src/spider/crawl_config.json` |
| W3 | 跨源一致性 + 反爬说明 | `docs/跨源一致性.md`、`src/spider/README.md` |
| W4 | 二期数据 + 跨期对比报告 | `data/raw/`、`docs/跨期对比.md` |
| W5 | 接手 D 的 c4/c5/c6 三张图 | `src/dashboard/charts/` |

---

## 三、四个数据源采集规格

### D1 主源｜中国公共招聘网

| 项 | 值 |
|---|---|
| URL | `http://job.mohrss.gov.cn/cjobs/jobinfolist/listJobinfolist?pageNo={n}` |
| 数据位置 | `<input id="findjoblist" value='[JSON数组]'>` |
| 每页 | 20 条 / 93 字段 |
| 目标 | **≥1200 条**（60 页） |
| 响应 | 约 2 秒/页 |
| 间隔 | **≥0.25 秒**（写进日志，合规证据） |

```python
from bs4 import BeautifulSoup
import json
soup = BeautifulSoup(resp.text, "lxml")
records = json.loads(soup.find(id="findjoblist")["value"])
```

**必取字段**：`acb200` `aab004` `aca112` `aca111_` `acb241` `acb242` `aab301` `aac011` `acb222` `acb22a` `s_aae395`

### D1分层｜按城市采集（地图/热力图必需）

| 项 | 值 |
|---|---|
| URL | 同上 + `?AREA={城市编码}` |
| 城市池 | 36 个主要城市（见 `crawl_config.json`） |
| 每城 | 40 条 |
| 目标 | **≥800 条** |

**为什么必须分层**：默认翻页采 1200 条，湖北占 **79.6%**（荆州单城 27%），直接画地图是「湖北一省独红」。
`AREA` 已验证真实生效（`AREA=110100` 返回的 `aab301` 全是 `1101xx`）。

**⚠️ 必须同时记录各城真实总量到 `city_total.csv`**，C 做地图加权要用。

### D2｜实习僧（学历 + 技能的唯一来源）

| 项 | 值 |
|---|---|
| 列表 | `https://www.shixiseng.com/interns?keyword={kw}&page={p}` |
| 详情 | `https://www.shixiseng.com/intern/{uuid}` |
| 关键词 | 10 个：python 数据分析 算法 前端 后端 产品经理 运营 测试 设计 财务 |
| 目标 | **≥800 条**（列表去重后逐个进详情） |
| 间隔 | ≥0.5 秒 |

**省力技巧**：`__NUXT__` 是形参压缩 IIFE，还原很麻烦。
但 **`uuid` 能直接正则拿到**：`re.findall(r'uuid:"(inn_[a-z0-9]+)"', payload)`
走详情页命中率 **100%**，比还原 payload 省一天。

**详情页选择器**：`.job_money`（日薪）、`.job_position`（城市）、`.job_academic`（**学历**）、`.job_week`、`.job_time`、`.com-name`、`.job_detail`（**描述正文**）

### D3｜考研国家线

| 项 | 值 |
|---|---|
| URL | `https://yz.chsi.com.cn/kyzx/zt/lnfsx.shtml` |
| 数据 | 页面内嵌 4 个 JS 变量 |
| 目标 | 约 22 学科 × 5 年（2022–2026） |

提取：`var yearList` / `var tyhxList` / `var ddhxList` / `var zgzcList`

```json
{"name":"哲学",
 "gjx":{"typea":[314,323,333,321,326],   // ⚠️ 2022→2026 时间升序
        "typeb":[304,313,323,311,316]},
 "dkx":[{"year":"2026",...}]}            // ⚠️ 年份降序
```

**🔴 必踩的坑**：`gjx.typea` 升序、`dkx` 降序，**必须按 `year` 字段对齐，不能按索引硬配**。
**自检**：哲学 A 类应为 `[314,323,333,321,326]`，对不上就是解析错了。

---

## 四、CSV 输出规范（关键，按 `数据存储规范.md` 执行）

| 项 | 要求 | 理由 |
|---|---|---|
| 编码 | **UTF-8 with BOM**（`utf-8-sig`） | 否则 Excel 打开中文乱码 |
| 引号 | 含逗号/换行字段用双引号 | 描述里必有逗号 |
| 表头 | 首行英文列名 | — |
| 空值 | 空字段 | 不写 NaN/NULL |

### 每条记录的信封字段（缺一不可）

```csv
record_id,source_url,crawled_at,crawl_batch,record_hash
```

> `source_url` 是真实性核验的命门。没有它，这条记录无法验证，等同编造。

### manifest（每个 CSV 配一份）

```json
{
  "file": "mohrss_W1_20261207.csv",
  "sha256": "文件完整哈希",
  "record_count": 1200,
  "crawl_start": "...", "crawl_end": "...",
  "pages_fetched": 60, "pages_failed": [],
  "request_interval_sec": 0.3,
  "source": "job.mohrss.gov.cn",
  "script": "src/spider/spider_mohrss.py",
  "encoding": "utf-8-sig"
}
```

---

## 五、crawl_config.json（二期必须一字不改）

```json
{
  "mohrss": {
    "base_url": "http://job.mohrss.gov.cn/cjobs/jobinfolist/listJobinfolist",
    "pages": 60, "interval_sec": 0.3, "timeout_sec": 30, "max_retry": 3,
    "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
  },
  "mohrss_stratified": {
    "city_pool": {
      "北京":"110100","上海":"310100","广州":"440100","深圳":"440300",
      "杭州":"330100","南京":"320100","成都":"510100","武汉":"420100",
      "西安":"610100","重庆":"500100","天津":"120100","苏州":"320500",
      "宁波":"330200","合肥":"340100","长沙":"430100","郑州":"410100",
      "青岛":"370200","济南":"370100","福州":"350100","厦门":"350200",
      "沈阳":"210100","大连":"210200","哈尔滨":"230100","昆明":"530100",
      "长春":"220100","石家庄":"130100","太原":"140100","南昌":"360100",
      "贵阳":"520100","南宁":"450100","兰州":"620100","乌鲁木齐":"650100",
      "呼和浩特":"150100","银川":"640100","西宁":"630100","海口":"460100"
    },
    "per_city": 40, "interval_sec": 0.4
  },
  "shixiseng": {
    "keywords": ["python","数据分析","算法","前端","后端","产品经理","运营","测试","设计","财务"],
    "pages_per_keyword": 3, "detail_limit": 800, "interval_sec": 0.5
  },
  "kaoyan": {"url": "https://yz.chsi.com.cn/kyzx/zt/lnfsx.shtml"}
}
```

> **二期唯一合法差异**：输出文件名里的日期。参数一字不改，改了就失去对比意义。

---

## 六、爬虫必须补齐的五样（才算正式交付）

```python
# 1. 日志：每条请求都记
logging.info(f"GET {url} -> {status} in {elapsed:.2f}s, sleep {interval}s")

# 2. 异常处理：失败重试 + 记录失败页
for attempt in range(max_retry):
    try:
        resp = session.get(url, timeout=30); break
    except Exception:
        failed_pages.append(page_no); time.sleep(2 ** attempt)

# 3. UA 伪装
session.headers["User-Agent"] = config["user_agent"]

# 4. 合理延时（合规证据，不是可选项）
time.sleep(config["interval_sec"])

# 5. 每次采集产出 manifest
```

**README 里必须写清**：
```
单线程，无并发
请求间隔 0.25-0.5 秒
总请求数：D1 60 次 + 分层 36 次 + D2 约 40 次 + D3 1 次
未使用代理池 / 遵守 robots 协议
```

---

## 七、验收清单

```text
W1 □ 3个爬虫能跑  □ 行业映射表  □ 源可行性文档  □ 20条样本
W2 □ D1≥1200  □ 分层≥800  □ city_total.csv  □ D2≥800  □ 考研22×5
   □ 4份manifest  □ 日志完整  □ 10张截屏  □ 质量报告
W3 □ 跨源一致性  □ README_spider  □ config冻结并commit
W4 □ 二期≥1200  □ 跨期对比（三类分明）  □ 两期日志对比
W5 □ 接手c4/c5/c6  □ assets收尾
W6 □ 现场能复跑  □ 能演示改参数
```

**数据规范自查**：
```text
□ 每个 CSV 是 UTF-8 with BOM
□ 每条有 5 个信封字段
□ 每个 CSV 配 manifest，sha256 与实际一致
□ Excel 打开中文不乱码
```

---

## 八、卡住了怎么办

| 卡点 | 应对 |
|---|---|
| 网站结构变了 | 看 `_archive/probe/` 里的诊断脚本定位哪环节断 |
| `__NUXT__` 还原失败 | **放弃还原**，只提 uuid 走详情页（命中率 100%） |
| 被封 IP | `interval_sec` 加到 1.0，减页数，分时段跑。**不要用代理池**（合规风险） |
| D2 抓不够 800 | 关键词扩到 15 个。**别为凑数硬抓**，600 条也够 |
| 二期口径被质疑 | 拿 `crawl_config.json` 的 Git commit 记录证明两期一致 |
| 行业映射解析不出 | 页面右键看源码搜 `searchvalue`；或按国标 GB/T 4754 手工对照 |
| 考研哲学数对不上 | 检查是不是按索引硬配了，必须按 `year` 字段对齐 |