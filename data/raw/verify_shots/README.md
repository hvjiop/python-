# 抽样截屏证据（verify_shots）

- 生成时间：2026-12-27 18:04:15；脚本：`build_screenshots.py`；索引：`screenshot_index.csv`；机器清单：`MANIFEST.json`。
- 共 10 张 PNG，1440×1500，均可被 Pillow 打开且非空白；文件名 = record_id 把 `:` 换成 `__`（Windows 文件名不能含冒号）。
- 对应关系：`safely_named_png ↔ screenshot_index.csv ↔ record_id ↔ canonical raw shixiseng_2026-12_raw.csv`。

| record_id | PNG | 页面标题（真实响应） | 公司 | 标题/公司匹配 | PNG bytes |
|---|---|---|---|---|---:|
| `shixiseng:inn_cja6frvqgmdw` | `shixiseng__inn_cja6frvqgmdw.png` | 销售实习生 | 普瑞姆PSS | ✅/✅ | 69,571 |
| `shixiseng:inn_hpykefrxpbqz` | `shixiseng__inn_hpykefrxpbqz.png` | 猎头实习生 | 翰雨人力 | ✅/✅ | 88,770 |
| `shixiseng:inn_jlaflvmvli4i` | `shixiseng__inn_jlaflvmvli4i.png` | 法务风控实习生 | 财通创新投资 | ✅/✅ | 85,319 |
| `shixiseng:inn_kfieyyrrvtpd` | `shixiseng__inn_kfieyyrrvtpd.png` | 全球优才寒假实践生—人工智能组 | 珠海·横琴2027年全球知名高校优秀青年 | ✅/✅ | 83,362 |
| `shixiseng:inn_ongeezloaecw` | `shixiseng__inn_ongeezloaecw.png` | 视频剪辑实习生 | 同道猎聘集团 | ✅/✅ | 91,362 |
| `shixiseng:inn_t5d4szfl9grv` | `shixiseng__inn_t5d4szfl9grv.png` | 远程新媒体运营实习生 | 敏思跃动 | ✅/✅ | 121,241 |
| `shixiseng:inn_uctbwpsv6shz` | `shixiseng__inn_uctbwpsv6shz.png` | 产品运营实习生 - 西瓜视频 | 字节跳动 | ✅/✅ | 100,846 |
| `shixiseng:inn_ure04wpoqmgo` | `shixiseng__inn_ure04wpoqmgo.png` | 开发实习生 | NNIT | ✅/✅ | 97,689 |
| `shixiseng:inn_vbgztvpoi1oi` | `shixiseng__inn_vbgztvpoi1oi.png` | 线上内容编辑 | 弘文致远 | ✅/✅ | 89,484 |
| `shixiseng:inn_ytjvvinf8yzk` | `shixiseng__inn_ytjvvinf8yzk.png` | 运营实习生（体育方向）-【主站】（北京） | 快手 | ✅/✅ | 97,509 |

## 证据生成方式（如实披露）

- 2026-12-27 用 requests（UA 同 crawl_config Chrome/120）GET 真实详情页，HTTP 200；保存在 .tmp 的原始响应 sha256 见索引 `original_response_sha256`。
- 为防止页面脚本外链导致渲染挂起，静态快照移除 script/iframe，下载真实响应引用的 CSS 并内联，图片/字体外链置占位；**可见岗位文字未改写**。
- Microsoft Edge headless 从本地 127.0.0.1 渲染快照为 PNG。该证据证明的是“存档响应中的记录与 record_id 对应”，不是实时在线页面当前状态的公证；在线页面可能已过期/改版。
- 10 条记录的 live_title/live_company 与 canonical raw 期望值逐条严格相等（去空白后）；不匹配的响应没有采用。
- **时效披露**：2026-12-27 抓取时 4 条页面已出现“当前职位已下线”标记，但页面标题、公司仍与 W2 归档匹配；这属于事后抽样复核，不代表 2026-12-04 采集当时的状态。
- 原始响应缓存（.tmp，不入 Git）不公开联系方式；公开仓库只保留去脚本快照/截图/哈希。

