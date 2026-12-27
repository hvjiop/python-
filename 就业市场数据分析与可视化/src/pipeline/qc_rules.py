#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B-02｜文本编码 / 时间 / URL / 数值质量规则（纯函数，可离线单元测试）。"""
from __future__ import annotations

import html as htmlmod
import re
from collections import Counter
from typing import Any, Iterable, Mapping

# 归档 mohrss 的真实污染形态：\uFF0C 被脱去反斜杠/前导，遗留成 xff0c; 这类片段；
# x5c;n = 反斜杠转义后的 \n；ldquo;/rdquo; 是脱去 & 的 HTML 命名实体残留。
HEX_ESCAPE_RE = re.compile(r"x([0-9a-fA-F]{4}|[0-9a-fA-F]{2});")
NAMED_ENTITY_RESIDUE_RE = re.compile(r"(?<!&)(?:ldquo|rdquo|lsquo|rsquo|hellip|mdash|ndash|nbsp);")
HTML_ENTITY_RE = re.compile(r"&(?:[A-Za-z][A-Za-z0-9]{1,31}|#\d{1,7}|#x[0-9a-fA-F]{1,6});")
REPLACEMENT_CHAR = "\ufffd"
# 允许真实换行 \n \t，但不允许其它 C0 控制字符
CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
# 字面反斜杠转义（不是真实换行）
LITERAL_BACKSLASH_ESCAPE_RE = re.compile(r"\\[nrt]|\\u[0-9a-fA-F]{4}")

NAMED_WITHOUT_AMP = {
    "ldquo;": "“", "rdquo;": "”", "lsquo;": "‘", "rsquo;": "’",
    "hellip;": "…", "mdash;": "—", "ndash;": "–", "nbsp;": "\u00a0",
}


def hex_escape_hits(text: Any) -> list[str]:
    return HEX_ESCAPE_RE.findall(str(text or ""))


def named_residue_hits(text: Any) -> list[str]:
    return NAMED_ENTITY_RESIDUE_RE.findall(str(text or ""))


def html_entity_hits(text: Any) -> list[str]:
    return HTML_ENTITY_RE.findall(str(text or ""))


def corruption_hits(text: Any) -> dict[str, int]:
    """返回一份文本的编码污染命中数（修复前审计用）。"""
    s = str(text or "")
    return {
        "hex_escape": len(HEX_ESCAPE_RE.findall(s)),
        "named_entity_residue": len(NAMED_ENTITY_RESIDUE_RE.findall(s)),
        "replacement_char": s.count(REPLACEMENT_CHAR),
        "html_entity": len(HTML_ENTITY_RE.findall(s)),
        "literal_backslash_escape": len(LITERAL_BACKSLASH_ESCAPE_RE.findall(s)),
        "control_char": len(CONTROL_CHAR_RE.findall(s)),
    }


def repair_text(value: Any) -> tuple[str, dict[str, Any]]:
    """按可逆、可审计的规则修复归档 mohrss 描述文本，返回 (修复后, 统计)。

    只改写可识别的转义残片，其余字符原样保留；不做 strip、不做 HTML 实体全局解码
    （正常实体的命中会单独记录，交由 QC 判定，不静默处理）。
    """
    s = "" if value is None else str(value)
    stats: Counter[str] = Counter()
    # 1) x5c;n / x5c;r / x5c;t：反斜杠转义后的换行/制表符
    def _ctrl(m: re.Match[str]) -> str:
        stats["x5c_newline_tab"] += 1
        return {"n": "\n", "r": "\n", "t": "\t"}[m.group(1)]
    s = re.sub(r"x5c;([nrt])", _ctrl, s)
    # 2) 其余十六进制转义：x5c; -> 反斜杠；4 位为 Unicode 码点；2 位为 Latin-1 码点
    def _hex(m: re.Match[str]) -> str:
        token = m.group(1)
        cp = int(token, 16)
        if len(token) == 4:
            if cp > 0x10FFFF or 0xD800 <= cp <= 0xDFFF:
                return m.group(0)  # 不改无法表示的非法码点，留给 QC 报残留
            stats["hex4"] += 1
            return chr(cp)
        if cp <= 0xFF:
            stats["hex2"] += 1
            return chr(cp)
        return m.group(0)
    s = HEX_ESCAPE_RE.sub(_hex, s)
    # 3) 脱去 & 的命名实体残留
    def _named(m: re.Match[str]) -> str:
        token = m.group(0)
        if token in NAMED_WITHOUT_AMP:
            stats["named_entity"] += 1
            return NAMED_WITHOUT_AMP[token]
        return token
    s = NAMED_ENTITY_RESIDUE_RE.sub(_named, s)
    # 4) 真实 HTML 实体做解码（归档样本未命中；保留规则以便未来修复）
    if HTML_ENTITY_RE.search(s):
        before = s
        s = htmlmod.unescape(s)
        if s != before:
            stats["html_entity_decoded"] += 1
    return s, {"total_tokens": int(sum(stats.values())), "by_type": dict(stats)}


def residual_corruption(value: Any) -> dict[str, int]:
    """修复后 QC 用的严格残留检测。"""
    s = str(value or "")
    return {
        "hex_escape": len(HEX_ESCAPE_RE.findall(s)),
        "named_entity_residue": len(NAMED_ENTITY_RESIDUE_RE.findall(s)),
        "replacement_char": s.count(REPLACEMENT_CHAR),
        "html_entity": len(HTML_ENTITY_RE.findall(s)),
        "literal_backslash_escape": len(LITERAL_BACKSLASH_ESCAPE_RE.findall(s)),
        "control_char": len(CONTROL_CHAR_RE.findall(s)),
    }


def has_corruption(value: Any) -> bool:
    return any(residual_corruption(value).values())
