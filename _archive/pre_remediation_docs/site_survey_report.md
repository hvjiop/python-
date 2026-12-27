# 站点探查与反爬验证报告（任务 1）

- 探查时间：2026-12-04 18:46—19:10（Asia/Shanghai）
- 探查方式：浏览器开发者工具思路 + `requests` 最小请求 + BeautifulSoup / 正则解析
- 采集伦理：只访问公开页面，不登录、不绕过验证码、不破解 WAF；单线程、随机延时 1.0-1.8 秒；失败重试 3 次
- 结论：**源A 选择实习僧作为主数据源；拉勾、V2EX 在本网络环境下不可稳定抓取；源B 采用“官方公告/统计表 + 公开转录数据”组合**

---

## 1. 目标站点可达性总览

| 站点 | 入口 | HTTP 状态 | 实际返回 | 反爬判断 | 决策 |
|---|---|---|---|---|---|
| 实习僧 | `https://www.shixiseng.com/interns?page=1&type=intern` | 200 | 约 596 KB SSR HTML，20 条/页 | 无登录墙/验证码；有字体反爬、SSR 变量混淆、偶发读超时 | **主源，限速采集** |
| 拉勾 | `https://www.lagou.com/wn/jobs?kd=Python&city=北京` | 200 | 约 96 KB，阿里云 WAF `renderData` + JS 挑战 | JS 挑战/WAF；`robots.txt` 同样返回 WAF 页 | 放弃（不破解 WAF） |
| V2EX | `https://www.v2ex.com/go/jobs`、`/api/topics/show.json?node_name=jobs` | 连接超时 | 20 秒无响应 | 当前网络到该域不可达 | 放弃 |
| GitHub | `https://github.com/topics/jobs` | 读超时（首次首页曾 200） | 网络不稳定 | 非结构化招聘数据，仓库质量参差 | 不作为岗位主源 |
| 实习僧 robots | `https://www.shixiseng.com/robots.txt` | 200 | 0 字节 | 未声明规则 | 仍按 1-3 秒限速 |

补充证据：

- 拉勾 `robots.txt` 返回的不是 robots 文本，而是 98 KB 的阿里云 WAF 页面：
  ```html
  <textarea id="renderData" style="display:none">{"_waf_bd8ce2ce37":"..."}</textarea>
  <script>...aliyun_waf...</script>
  ```
- V2EX 两次请求均在 20 秒连接阶段超时：`ConnectTimeout ... port=443`。
- 实习僧详情页可直接访问，页面可见“登录/注册”入口，但**岗位正文不需要登录**。

---

## 2. 实习僧（shixiseng.com）页面结构

### 2.1 列表页

- URL：`https://www.shixiseng.com/interns?page={page}&type=intern`
- 分页：`page` 从 1 递增；每页 20 条；实测第 1、2、3、10、20、30、50、60、80、100 页均正常返回，未触发登录墙。
- 页面为 Nuxt SSR，数据在 `window.__NUXT__` 中，但不是标准 JSON，而是：
  ```js
  __NUXT__=(function(a,b,c,...){return {data:[{interns:{data:[{uuid:"inn_...",name:aa,...}]}}]}})(false,0,"...");
  ```
  字段值通过函数参数引用（如 `name:aa`、`city:v`），不能直接 `json.loads`。
- 可见卡片选择器：
  - `div.intern-detail`
  - `a.title[href*="/intern/inn_"]`
  - `.city`、`.day`、`.intern-detail__company a.title`
- SSR 对象中可用字段：`uuid`、`name`、`cname`、`city`、`degree`、`industry`、`minsalary`、`maxsalary`、`skill`、`refresh`、`scale` 等。
- **字体反爬**：列表页标题中的部分汉字被替换为私有区（PUA）图标字符，例如
  - 页面可见：`全球优才寒假实践—智能组`
  - 实际文本含 `&#xedec;`、`&#xf8c9;` 等 PUA 码点，直接清洗会缺字（如“新一代”变成“新代”）。
  - 详情页 `.new_job_name` 为正常文本，可修复标题。因此采集流程必须是“列表页发现 → 详情页取标题/正文”。

### 2.2 详情页

- URL：`https://www.shixiseng.com/intern/{uuid}`
- 页面约 550-560 KB，服务端渲染，岗位正文无需登录。
- 关键选择器：

| 字段 | 选择器 | 示例 |
|---|---|---|
| 岗位名称 | `.new_job_name` | 全球优才寒假实践生—人工智能组 |
| 公司 | `.com-name` | 珠海·横琴2027年全球知名高校优秀青年 |
| 薪资 | `.job_money` | 薪资面议 / 150-180元/天 |
| 城市 | `.job_position` | 珠海 |
| 学历 | `.job_academic` | 硕士 |
| 刷新时间 | `.job_date .cutom_font` | 2026-12-04 15:52:22 |
| 每周天数 | `.job_week` | 5天／周 |
| 实习时长 | `.job_time` | 实习1个月 |
| 职位描述 | `.con-job`（取文本最长者） | 职位描述全文 |
| 公司名（备用） | `.content_right .com-name` | 同上 |

- 详情页 `__NUXT__` 还包含 `skills`、`industry`、`scale`、`refresh`、`info` 等字段，但同样是变量引用；行业直接取列表 SSR 的 `industry` 更稳。
- 实习岗位通常只写“学历要求”，**很少写经验要求**；因此 `experience` 字段大量为“未标注”，没有用推断值填充。

### 2.3 分页与数据量

- 实测 65 页得到 **1,299 个唯一 uuid**，页间重复极少（第 38 页出现 1 条重复）。
- 按 20 条/页估算，1,200 条详情约需 60 页列表 + 1,200 次详情请求。
- 单线程、1.0-1.8 秒随机延时下，详情约 1.4-2.4 秒/条；1,200 条实测约 34 分钟（含少量超时重试）。

### 2.4 反爬手段清单（实测）

| 手段 | 是否遇到 | 表现 | 应对 |
|---|---|---|---|
| User-Agent 检测 | 未明确触发 | 使用真实 Chrome UA 正常 | 固定真实 UA + Accept-Language + Referer |
| 登录墙 | 否 | 列表/详情正文公开 | 不登录，不采集投递入口 |
| 验证码 | 否 | 未出现 | 不绕过；出现即停止 |
| 频率限制 | 疑似 | 约每 60 条出现 1 次 Read timeout | 1.0-1.8 秒延时，失败重试 3 次，连续失败 8 次停止 |
| IP 封锁 | 否 | 未出现 403/429 | 单线程，不并发 |
| 字体反爬 | **是** | 列表标题 PUA 图标字符替换汉字 | 详情页取标题；清洗 PUA 码点 |
| SSR 变量混淆 | **是** | Nuxt 数据不是 JSON | 自写 JS 字面量解析器，解析函数参数映射 |
| WAF/JS 挑战 | 否（实习僧） | — | — |

全量采集结束后统计：1,308 次请求中 1,301 次成功（99.46%），7 次为读超时/连接错误，**0 次 403/429/验证码**；说明 1.0-1.8 秒单线程限速足以稳定采集。

---

## 3. 拉勾（lagou.com）

- 首页和搜索页均返回 HTTP 200，但正文是阿里云 WAF 挑战页，包含：
  - `<textarea id="renderData">{"_waf_...":"..."}</textarea>`
  - 动态 `<script>` 与 `aliyun_waf` 标记
  - 需要执行 JS 生成 Cookie，才能拿到真实 DOM。
- `robots.txt` 也被 WAF 接管，返回 98 KB 挑战页，而非 robots 规则。
- 结论：不采用。若后续必须使用，应改用官方开放平台/API 或获得授权，而不是破解 WAF。

## 4. V2EX 招聘板块

- `https://www.v2ex.com/go/jobs` 与 `https://www.v2ex.com/api/topics/show.json?node_name=jobs` 均连接超时（20 秒），当前网络不可达。
- 即使可达，V2EX 招聘帖是自由文本，字段（薪资/学历/经验/技能）需 NLP 抽取，结构化成本高，不适合作为 1,000 条岗位的主源。
- 结论：放弃；在报告中保留为“不可达/非结构化”风险项。

## 5. GitHub 招聘板块/仓库

- `github.com` 首页首次可访问（约 537 KB），随后 `github.com/topics/jobs` 读超时；`raw.githubusercontent.com` 连接被重置。
- GitHub 没有统一的“招聘岗位”结构，相关仓库多为 Awesome 列表、远程岗位聚合或已停止维护的 README。
- 结论：不作为岗位主源；仅在源B需要公开数据转录时使用 GitHub API（`api.github.com` 可访问）。

---

## 6. 源B（公考考编/考研历史）探查

### 6.1 可达来源

| 来源 | 入口 | 结果 | 可用字段 |
|---|---|---|---|
| 华图国考报名统计 | `https://yn.huatu.com/zt/2020gjgwyksw/gkbmrs/` | 200，GB2312，HTML 表格 | 年份、招录人数、报名人数、审核通过、竞争比（2019-2026） |
| 国家公务员局公告（北京政府转载） | `https://www.beijing.gov.cn/.../t20260116_4437053.html` | 200，正文可解析 | 2026 国考合格线（总分/行测） |
| 国家公务员局公告（光明网转载） | `https://m.gmw.cn/2025-01/15/content_1303948394.htm` | 200，正文可解析 | 2025 国考合格线 |
| 国家公务员局公告（光明网转载） | `https://m.gmw.cn/2024-01/14/content_1303630770.htm` | 200，正文可解析 | 2024 国考合格线 |
| 研招网国家线 | `https://www.chsi.com.cn/kyzx/kydt/202502/20250224/2293352955.html` | 200，但分数线是 **PNG 图片** | 无法直接文本解析 |
| 教育在线国家线 | `https://www.eol.cn/liaoning/lngd/202502/t20250224_2655713.shtml` | 200，正文也是图片 | 无法直接文本解析 |
| 考研国家线公开转录 | GitHub `Dear-jia/ai-for-unidata` 的 `national-lines.csv` | API 200，CSV 可读 | 2025/2026 各学科 A/B 类总分、单科线 |
| 院校复试线（北大/清华/浙大） | 新东方转载院校研招网 | 200，HTML 表格 | 2025 经济学/工学/理学总分与单科 |
| 事业单位联考 | 腾讯新闻转载北青报/华图 | 200，正文 | 2024 青海/山西/云南/贵州/辽宁 招录与报名 |
| 国家公务员局官网 | `https://www.scs.gov.cn/` | HTTPS SSL 错误；HTTP 仅 987 字节跳转页 | 不作为直接入口 |

### 6.2 源B的主要障碍

1. **图片化**：研招网、教育在线、多数院校研招网的分数线表是图片，普通 `requests + BeautifulSoup` 无法提取；需要 OCR 或人工转录。
2. **口径不一致**：国考“报名人数”和“过审人数”常被混用；竞争比有“报名/招录”“过审/招录”两种口径。本项目的处理是：优先用报名人数，按“报名÷招录”复算，并在 `note` 标明。
3. **字段缺失**：国家线只有分数，没有招录/报名；事业单位联考只有部分省份公开报名人数。空值保留，不做推算。
4. **页面反爬**：部分站点有 WAF/JS 挑战；本项目只取可直接读取的官方转载页和公开 CSV，不绕过验证。

### 6.3 源B字段可获取性

| 字段 | 国考全国汇总 | 国考合格线 | 事业单位联考 | 考研国家线 | 院校复试线 |
|---|---|---|---|---|---|
| category | ✅ | ✅ | ✅ | ✅ | ✅ |
| job_or_school | ✅ | ✅ | ✅ | ✅（学科） | ✅（院校+学科） |
| recruit_num | ✅ | ❌ | ✅ | ❌ | ❌ |
| apply_num | ✅ | ❌ | ✅（部分省份） | ❌ | ❌ |
| competition_ratio | ✅（复算） | ❌ | ✅（复算） | ❌ | ❌ |
| score_line | ❌ | ✅ | ❌ | ✅ | ✅ |
| year | ✅ | ✅ | ✅ | ✅ | ✅ |

---

## 7. 源A字段可提取性（实习僧）

| 要求字段 | 可提取 | 来源 | 说明 |
|---|---|---|---|
| job_title | ✅ | 详情 `.new_job_name` | 列表页有 PUA 缺字，必须详情页修复 |
| company | ✅ | 详情 `.com-name` | 列表 SSR `cname` 备用 |
| salary_raw | ✅ | 详情 `.job_money` | “薪资面议”也保留原文 |
| education | ✅ | 详情 `.job_academic` / 列表 `degree` | 不限/大专/本科/硕士 |
| experience | ⚠️ 部分 | 详情正文关键词 | 实习岗多数不写；无则“未标注” |
| city | ✅ | 详情 `.job_position` | 列表 `city` 备用 |
| skills | ⚠️ 推断 | 详情正文 + 列表 `skill` | 站点无标准技能标签，按词典从描述抽取 |
| industry | ✅ | 列表 SSR `industry` | 详情页没有稳定行业字段 |
| publish_date | ✅ | 详情 `.job_date` | 刷新时间，精确到秒 |

结论：9 个字段均可落库；其中 `experience`、`skills` 是弱字段，报告中会标注缺失率，不用编造值。

---

## 8. 最小 Demo 验证结果

脚本：`demo_probe.py`

- 列表页：SSR 解析 20 条，首条 `uuid=inn_kfieyyrrvtpd`
- 详情页 1：
  - `job_title=全球优才寒假实践生—人工智能组`
  - `company=珠海·横琴2027年全球知名高校优秀青年`
  - `salary_raw=薪资面议`
  - `education=硕士`
  - `experience=未标注`
  - `city=珠海`
  - `skills=人工智能`
  - `industry=不限`
  - `publish_date=2026-12-04 15:52:22`
- 详情页 2：`job_title=全球优才寒假实践生—新一代信息技术产业集群组`（列表页缺“一”字，详情页修复）
- 样例落盘：`data/demo_sample.csv`

---

## 9. 风险与后续建议

1. **实习僧是唯一稳定主源**：若其页面改版，选择器会失效；脚本已把列表解析与详情解析分离，改版时只需改对应函数。
2. **限速是硬约束**：不建议为了提高速度改成并发；当前 1,200 条实测约 34 分钟，属于可接受范围。
3. **字体反爬可能扩展**：目前只影响列表标题；若详情页也开始 PUA 化，需要建立字体映射或改用官方 API。
4. **源B 的图片化**：若课程要求更大规模院校报录比，建议引入 OCR 或采购授权数据；当前只承诺“可公开核验”的字段。
5. **合规**：不采集简历/联系方式，不登录，不绕过验证码/WAF；数据仅用于课程分析。

---

## 10. 验收对照

- [x] 第 1 周内完成站点探查（2026-12-04 当日完成）
- [x] 页面结构、反爬策略、字段可提取性有实测记录
- [x] 最小 Demo 抓取 10-20 条样本（列表 20 条 + 详情 10 条）
- [x] 提前确认实习僧可稳定抓取；拉勾/V2EX 已评估并调整数据源
- [x] 源B 公开来源清单、可获取年份/字段已整理
