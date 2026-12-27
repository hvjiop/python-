"""B-04｜数据采集包：纯解析器 + 统一 CLI。

联网采集：``python -m src.spider --source shixiseng``（委托根 spider.py 的实测实现）
离线复现：``python -m src.spider --fixtures-dir tests/fixtures --source all``
"""
from .parsers import (  # noqa: F401
    ParseError, extract_shixiseng_uuids, kaoyan_total_vector, parse_kaoyan, parse_kaoyan_lines,
    parse_mohrss, parse_mohrss_page, parse_mohrss_pages, parse_salary, parse_shixiseng_detail,
    parse_shixiseng_list, parse_shixiseng_list_and_uuids,
)

__all__ = [
    "ParseError", "extract_shixiseng_uuids", "kaoyan_total_vector", "parse_kaoyan",
    "parse_kaoyan_lines", "parse_mohrss", "parse_mohrss_page", "parse_mohrss_pages",
    "parse_salary", "parse_shixiseng_detail", "parse_shixiseng_list", "parse_shixiseng_list_and_uuids",
]
