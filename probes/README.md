# 探查脚本（任务 1 证据）

这些脚本是站点探查阶段的临时验证脚本，不属于最终采集流程；保留用于复现报告中的结论。

运行方式（在 `probes/` 目录下）：

```powershell
cd probes
python probe_pages.py       # 实习僧分页
python probe_details8.py    # 详情页字段选择器
python probe_antibot.py     # 拉勾 WAF / V2EX 超时
python probe_huatu.py       # 华图国考统计表
```

注意：`probe_nuxt.py` 是共享解析器，被其他脚本通过 `exec(open(...))` 引用，需保持同目录。
