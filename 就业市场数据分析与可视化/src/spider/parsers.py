#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B-04｜纯解析函数（不发起网络请求，可离线单测）。

- 实习僧：复用根 spider.py 中已实测的 Nuxt/详情页解析器，并提供 uuid 正则提取。
- 中国公共招聘网：解析 listJobinfolist 响应中的 findjoblist JSON 与 totalcount/totalpages。
- 考研国家线：解析研招网 lnfsx 页面内嵌的 yearList / tyhxList；总分数组升序、dkx 降序，
  必须按 year 对齐（哲学 A 类 2022→2026 = [314,323,333,321,326]）。
- 薪资：封装 parse_salary_text（元/天、元/月、K/月、面议、异常输入）。

任何解析器不写数据库、不访问网络；坏输入抛 ParseError（实习僧列表/详情按旧实现返回
空列表/回退 base，由测试明确其降级行为）。
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[2]


class ParseError(ValueError):
    """响应结构不符合预期（缺字段/坏 JSON/缺失年份等）。"""


def _legacy():
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    import spider as legacy  # 延迟导入，避免仅解析时初始化日志/目录副作用
    return legacy


# ---------------------------------------------------------------------------
# 实习僧
# ---------------------------------------------------------------------------
def extract_shixiseng_uuids(text: str) -> list[str]:
    """从列表页文本中提取去重后的实习僧 uuid（保持出现顺序）。

    真实页面的 __NUXT__ 是压缩 IIFE：多数 uuid 通过形参变量引用而非字面量出现，
    只做正则只能拿到少数直写字面量。因此有 __NUXT__ 时优先用 Nuxt 解析结果；
    纯文本/退化卡片再用正则兜底（正则仍是第一层廉价提取）。
    """
    out: list[str] = []
    for m in re.finditer(r"""["']?uuid["']?\s*[:=]\s*["']?(inn_[a-z0-9]+)""", text or ""):
        if m.group(1) not in out:
            out.append(m.group(1))
    if "__NUXT__" in (text or ""):
        try:
            jobs = _legacy().parse_list_page(text)
        except Exception:  # noqa: BLE001 - 正则结果仍可兜底
            jobs = []
        for j in jobs:
            jid = str(j.get("job_id") or "")
            if jid and jid not in out:
                out.append(jid)
        # 保持与页面出现顺序一致：直接以解析结果顺序为准
        if jobs:
            ordered: list[str] = []
            for j in jobs:
                jid = str(j.get("job_id") or "")
                if jid and jid not in ordered:
                    ordered.append(jid)
            return ordered
    return out


def parse_shixiseng_list(page_html: str) -> list[dict[str, Any]]:
    """列表页解析（优先 Nuxt，退化到可见卡片）。坏页面返回 []。"""
    return _legacy().parse_list_page(page_html)


def parse_shixiseng_detail(page_html: str, base: dict[str, Any]) -> dict[str, Any]:
    """详情页解析并与 base 合并；缺字段回退 base，不抛异常。"""
    if not isinstance(base, dict) or not base.get("job_id"):
        raise ParseError("base 缺少 job_id")
    return _legacy().parse_detail_page(page_html, base)


def parse_shixiseng_list_and_uuids(page_html: str) -> dict[str, Any]:
    """一次返回解析后的卡片与原文 uuid 列表，便于核对正则与 Nuxt 结果一致。"""
    return {"jobs": parse_shixiseng_list(page_html), "uuids": extract_shixiseng_uuids(page_html)}


# ---------------------------------------------------------------------------
# 中国公共招聘网
# ---------------------------------------------------------------------------
def _attr_int(soup: BeautifulSoup, node_id: str) -> int | None:
    node = soup.find(id=node_id)
    if not node:
        return None
    raw = node.get("value")
    s = str(raw).strip() if raw is not None else ""
    return int(s) if s.isdigit() else None


def parse_mohrss_page(page_html: str) -> dict[str, Any]:
    """解析公共招聘网列表页。

    返回 {"records": list[dict], "totalcount": int|None, "totalpages": int|None, "page_size": int}。
    真实页面用 &#034; 实体编码 JSON 属性，BeautifulSoup 会还原；缺节点/坏 JSON 抛 ParseError。
    """
    if not page_html or not isinstance(page_html, str):
        raise ParseError("空响应")
    soup = BeautifulSoup(page_html, "html.parser")
    holder = soup.find(id="findjoblist")
    if holder is None:
        raise ParseError("缺 findjoblist 节点")
    raw = holder.get("value")
    if not raw:
        raise ParseError("findjoblist.value 为空")
    try:
        records = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ParseError(f"findjoblist 不是合法 JSON: {exc}") from exc
    if not isinstance(records, list):
        raise ParseError("findjoblist 不是 JSON 数组")
    return {
        "records": records,
        "totalcount": _attr_int(soup, "totalcount"),
        "totalpages": _attr_int(soup, "totalpages"),
        "page_size": len(records),
    }


def parse_mohrss_pages(pages: list[str]) -> list[dict[str, Any]]:
    """批量解析多页并合并记录（按出现顺序）；任一页坏则抛 ParseError。"""
    merged: list[dict[str, Any]] = []
    for i, page in enumerate(pages, 1):
        try:
            merged.extend(parse_mohrss_page(page)["records"])
        except ParseError as exc:
            raise ParseError(f"第 {i} 页解析失败: {exc}") from exc
    return merged


parse_mohrss = parse_mohrss_page


# ---------------------------------------------------------------------------
# 考研国家线
# ---------------------------------------------------------------------------
def _extract_js_var(text: str, name: str) -> str | None:
    m = re.search(rf"var\s+{re.escape(name)}\s*=\s*", text or "")
    return text[m.end():] if m else None


def _decode_json_var(text: str, name: str) -> Any:
    rest = _extract_js_var(text, name)
    if rest is None:
        raise ParseError(f"缺 JS 变量 {name}")
    rest = rest.lstrip()
    try:
        obj, _end = json.JSONDecoder().raw_decode(rest)
    except json.JSONDecodeError as exc:
        raise ParseError(f"{name} 不是合法 JSON: {exc}") from exc
    return obj


def parse_kaoyan_lines(page_html: str) -> list[dict[str, Any]]:
    """解析研招网 lnfsx 的 tyhxList，按 year 对齐总分与单科线。

    - yearList 出现顺序为 2026→2022；总分 `gjx.typea/typeb` 按年份升序 2022→2026。
    - `dkx` 自带 year 字段，按 year 建立映射；绝不能按索引硬配。
    返回每个学科每年的 dict: subject,year,total_a,total_b,typeaone,typeatwo,typebone,typebtwo。
    """
    text = page_html or ""
    year_rest = _extract_js_var(text, "yearList")
    if year_rest is None:
        raise ParseError("缺 yearList")
    years_available = sorted({int(y) for y in re.findall(r"year\s*:\s*['\"](\d{4})['\"]", year_rest[:5000])})
    if not years_available:
        raise ParseError("yearList 中未解析到年份")
    tyhx = _decode_json_var(text, "tyhxList")
    if not isinstance(tyhx, list) or not tyhx:
        raise ParseError("tyhxList 为空或不是数组")
    out: list[dict[str, Any]] = []
    for item in tyhx:
        if not isinstance(item, dict):
            continue
        subject = str(item.get("name") or "").strip()
        if not subject:
            continue
        gjx = item.get("gjx") or {}
        typea = gjx.get("typea")
        typeb = gjx.get("typeb")
        if not isinstance(typea, list) or not isinstance(typeb, list):
            raise ParseError(f"{subject} 缺 gjx.typea/typeb")
        by_year: dict[int, dict[str, Any]] = {}
        for d in item.get("dkx") or []:
            try:
                by_year[int(str(d.get("year")))] = d
            except (TypeError, ValueError):
                continue
        # 交叉学科等新设学科只有 4 年；其 dkx 的 year 列表才是该学科总分数组对应的年份。
        # 不能用全局 yearList 长度硬配，也不能按 dkx 的降序索引直接取值。
        dkx_years = sorted(by_year)
        if len(typea) == len(years_available) and len(typeb) == len(years_available):
            subject_years = years_available
        elif len(typea) == len(dkx_years) and len(typeb) == len(dkx_years):
            subject_years = dkx_years
        else:
            raise ParseError(
                f"{subject} 总分数组长度 {len(typea)}/{len(typeb)} 与 yearList {len(years_available)}、dkx {len(dkx_years)} 均不一致，不能按索引猜测"
            )
        total_map = dict(zip(subject_years, zip(typea, typeb)))
        for year in subject_years:
            ta, tb = total_map[year]
            dk = by_year.get(year, {})
            out.append({
                "subject": subject, "year": year,
                "total_a": ta, "total_b": tb,
                "typeaone": dk.get("typeaone"), "typeatwo": dk.get("typeatwo"),
                "typebone": dk.get("typebone"), "typebtwo": dk.get("typebtwo"),
            })
    if not out:
        raise ParseError("tyhxList 未解析出任何学科")
    return out


def parse_kaoyan(page_html: str) -> list[dict[str, Any]]:
    return parse_kaoyan_lines(page_html)


def kaoyan_total_vector(rows: list[dict[str, Any]], subject: str = "哲学", series: str = "total_a") -> list[int]:
    """辅助：按 year 升序返回某学科总分序列（测试用）。"""
    return [int(r[series]) for r in sorted([x for x in rows if x["subject"] == subject], key=lambda x: x["year"])]


# ---------------------------------------------------------------------------
# 薪资
# ---------------------------------------------------------------------------
def parse_salary(text: str) -> tuple[int | None, int | None, str]:
    """返回 (下限, 上限, 单位)。面议/无数字 -> (None,None,unit)。"""
    return _legacy().parse_salary_text(text)
