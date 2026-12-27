#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Canonical 数据流水线的公共常量与纯函数。

该模块只依赖标准库，供 raw 归档、修复、组织、QC 与校验脚本复用，
保证哈希、时间、编码、去重键等口径只有一个实现。
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

ROOT = Path(__file__).resolve().parents[2]

RAW = ROOT / "data" / "raw"
RAW_REPAIRED = ROOT / "data" / "raw_repaired"
PROCESSED = ROOT / "data" / "processed"
DOCS = ROOT / "docs"
LOGS = ROOT / "logs"
EVIDENCE = RAW / "evidence"
SHOTS = RAW / "verify_shots"
REPORTS = ROOT / "report" / "verification"

RAW_SCHEMA_VERSION = "raw_v2"
MANIFEST_SCHEMA_VERSION = "raw_manifest_v2"

DT_FORMAT = "%Y-%m-%d %H:%M:%S"
DATE_FORMAT = "%Y-%m-%d"
DT_RE = re.compile(r"^20\d{2}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")
DATE_RE = re.compile(r"^20\d{2}-\d{2}-\d{2}$")

# 统一信封列（raw 与 raw_repaired 使用同一顺序）
ENVELOPE_FIELDS = [
    "record_id", "source", "crawl_batch", "provenance_level",
    "source_url", "source_url_origin", "crawled_at", "crawled_at_origin",
    "record_hash", "schema_version",
]

# 每个 canonical 源文件的原生列（不含信封列），顺序即 CSV 列顺序
NATIVE_FIELDS: dict[str, list[str]] = {
    "shixiseng_2026W1": [
        "uuid", "job_name", "salary_raw", "salary_lo", "salary_hi", "city",
        "education", "week_days", "intern_period", "company", "description",
        "batch", "payload", "loaded_at",
    ],
    "shixiseng_2026-12": [
        "job_title", "company", "salary_raw", "education", "experience", "city",
        "skills", "industry", "publish_date", "job_id", "salary_min", "salary_max",
        "salary_unit", "source", "source_url", "collected_at", "days_per_week",
        "duration", "description",
    ],
    "mohrss_2026W1": [
        "job_id", "company", "job_title", "job_category", "salary_lo", "salary_hi",
        "edu_code", "exp_code", "emp_type", "industry_code", "area_code",
        "area_county", "area_raw", "addr_raw", "desc_raw", "headcount",
        "publish_date", "query_city", "query_code", "batch", "payload", "loaded_at",
    ],
    "history_2026-12": [
        "category", "job_or_school", "recruit_num", "apply_num", "competition_ratio",
        "score_line", "year", "region", "source_label", "source_url", "collected_at", "note",
    ],
}
# 两个 mohrss 批次共享同一套原生列
NATIVE_FIELDS["mohrss_2026W1_strat"] = NATIVE_FIELDS["mohrss_2026W1"]

# canonical 源文件（不含合并 raw_data.csv）的元信息
RAW_FILES: dict[str, dict[str, str]] = {
    "shixiseng_2026W1": {
        "file": "shixiseng_2026W1_raw.csv", "source": "shixiseng",
        "crawl_batch": "2026W1", "provenance": "legacy_archive",
    },
    "shixiseng_2026-12": {
        "file": "shixiseng_2026-12_raw.csv", "source": "shixiseng",
        "crawl_batch": "2026-12", "provenance": "live_capture",
    },
    "mohrss_2026W1": {
        "file": "mohrss_2026W1_raw.csv", "source": "mohrss",
        "crawl_batch": "2026W1", "provenance": "legacy_archive",
    },
    "mohrss_2026W1_strat": {
        "file": "mohrss_2026W1_strat_raw.csv", "source": "mohrss",
        "crawl_batch": "2026W1_strat", "provenance": "legacy_archive",
    },
    "history_2026-12": {
        "file": "history_2026-12_raw.csv", "source": "history",
        "crawl_batch": "2026-12", "provenance": "curated_public_source",
    },
}
MERGED_FILE = "raw_data.csv"
MASTER_MANIFEST = "MANIFEST.json"
CONFIG_FILE = ROOT / "crawl_config.json"


def load_config(path: Path | None = None) -> dict[str, Any]:
    p = path or CONFIG_FILE
    return json.loads(p.read_text(encoding="utf-8"))


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def record_hash(row: Mapping[str, Any], native_fields: Sequence[str]) -> str:
    """对 canonical raw 行做 SHA256。

    哈希对象 = 原生字段（按字段名排序）的 UTF-8 JSON 数组；不包含任何信封列，
    因此补信封/移动文件不会改变 record_hash，可独立复算。
    """
    payload = [[k, "" if row.get(k) is None else str(row.get(k, ""))] for k in sorted(native_fields)]
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fields = list(reader.fieldnames or [])
        rows = [{(k or ""): (v if v is not None else "") for k, v in r.items() if k is not None} for r in reader]
    return fields, rows


def write_csv(path: Path, fields: Sequence[str], rows: Iterable[Mapping[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(fields), extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: "" if r.get(k) is None else r.get(k) for k in fields})


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sval(v: Any) -> str:
    return "" if v is None else str(v).strip()


def normalize_datetime(value: Any) -> tuple[str, bool]:
    """把可解析的时间统一成 ``YYYY-MM-DD HH:MM:SS``；返回 (值, 是否成功)。

    空值返回 ("", True) 由调用方决定 missing 语义。支持 ISO 'T'、/、. 分隔和
    带秒/不带秒的时间。无法解析时原样返回 (s, False)，交给 QC 报错而不是悄悄丢弃。
    """
    s = sval(value)
    if not s:
        return "", True
    t = s.replace("T", " ").strip()
    t = re.sub(r"(?:Z|[+-]00:?00|[+-]08:?00)$", "", t).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y/%m/%d %H:%M:%S",
                "%Y/%m/%d %H:%M", "%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d"):
        try:
            return datetime.strptime(t[:len(datetime.now().strftime(fmt))], fmt).strftime(DT_FORMAT), True
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(t).strftime(DT_FORMAT), True
    except ValueError:
        return s, False


def normalize_date(value: Any) -> tuple[str, bool]:
    s = sval(value)
    if not s:
        return "", True
    t = s.replace("T", " ").strip()
    m = re.match(r"^(20\d{2})[-/.年](\d{1,2})[-/.月](\d{1,2})", t)
    if m:
        try:
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3))).strftime(DATE_FORMAT), True
        except ValueError:
            return s, False
    return s, False


def norm_business_text(value: Any) -> str:
    """业务去重键的文本归一化：NFKC 全半角统一 + casefold + 去空白/标点。"""
    s = unicodedata.normalize("NFKC", sval(value)).casefold()
    s = re.sub(r"[\s\u3000]+", "", s)
    s = re.sub(r"[（）()【】\[\]·•,，.。:：;；!！?？/\\|_\-—–]+", "", s)
    return s


def norm_city(value: Any) -> str:
    """城市归一化：在文本归一化基础上去掉行政区划后缀“市”。"""
    s = norm_business_text(value)
    return re.sub(r"市$", "", s)


def business_key(row: Mapping[str, Any]) -> str:
    """统一业务去重键（B-03 裁决）：source_group + 归一化岗位名 + 公司 + 城市。

    与旧实现唯一差异是城市做 NFKC 并去掉尾缀“市”，因此 mohrss:81850947
    （城市“南京”）与 mohrss:81850945（城市“南京市”）落入同一键。
    """
    group = sval(row.get("source_group")) or sval(row.get("source"))
    return "|".join([
        group,
        norm_business_text(row.get("job_title")),
        norm_business_text(row.get("company")),
        norm_city(row.get("city")),
    ])


VALID_PROVENANCE = {"live_capture", "legacy_archive", "curated_public_source"}


def valid_url(url: Any) -> bool:
    s = sval(url)
    if not s:
        return False
    try:
        from urllib.parse import urlparse
        p = urlparse(s)
        return p.scheme in {"http", "https"} and bool(p.netloc) and ("." in p.netloc) and not any(c.isspace() for c in s)
    except Exception:  # noqa: BLE001
        return False
