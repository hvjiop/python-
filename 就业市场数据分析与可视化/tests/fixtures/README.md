# 真实响应裁剪 fixture

- 抓取时间：2026-12-27 17:39（Asia/Shanghai），单次 GET，UA 为 `crawl_config.json` 中的 Chrome/120。
- 来源 URL 与裁剪规则见 [SOURCES.json](SOURCES.json)；原始完整响应只保存在本机 `.tmp/fixtures_raw/`（不入库）。
- `shixiseng_list_nuxt.html`：真实列表页 `window.__NUXT__` 的 script 片段，20 个岗位，无手机号/邮箱。
- `shixiseng_detail_excerpt.html`：真实详情页仅保留解析选择器命中的节点；手机号/邮箱已脱敏，其余文本原样。
- `mohrss_page1_excerpt.html`：真实列表响应仅保留前 2 条记录 + totalcount/totalpages；手机号/邮箱已脱敏。页面里的 `impid` 等长数字不是手机号。
- `kaoyan_lnfsx_excerpt.js`：真实页面 `yearList` + `tyhxList` 两个 JS 变量，覆盖 14 个学科，其中 13 个为 5 年、交叉学科为 4 年（2023–2026）。

fixture 只用于 parser 回归与离线演示，**不是**实际采集交付数据，不计入任何 raw/manifest 记录数。
