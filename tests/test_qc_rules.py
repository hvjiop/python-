"""B-02 编码规则回归：真实腐蚀样例 + 正常文本不误杀。"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.pipeline.qc_rules import (
    corruption_hits, has_corruption, repair_text, residual_corruption,
)

FIX = Path(__file__).resolve().parent / "fixtures"
SAMPLES = json.loads((FIX / "corrupted_text_samples.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("sample", [s for s in SAMPLES if s["sample_id"].startswith("real_")], ids=lambda s: s["sample_id"])
def test_real_corruption_samples_repaired_to_expected(sample):
    before = sample["original"]
    assert has_corruption(before) or "ldquo;" in before or "rdquo;" in before
    repaired, stats = repair_text(before)
    assert repaired == sample["expected_repaired"]
    assert stats["total_tokens"] >= 1
    assert not has_corruption(repaired)
    assert all(v == 0 for v in residual_corruption(repaired).values())


def test_mixed_real_tokens_are_all_decoded():
    sample = next(s for s in SAMPLES if s["sample_id"] == "mixed_tokens")
    repaired, stats = repair_text(sample["original"])
    assert repaired == sample["expected_repaired"]
    assert stats["total_tokens"] == 5
    assert "，" in repaired and "：" in repaired and "~" in repaired
    assert "“基础”" in repaired and "\n" in repaired
    assert "xff1a;" not in repaired and "ldquo;" not in repaired and "x5c;n" not in repaired
    assert stats["by_type"] == {"x5c_newline_tab": 1, "hex4": 1, "hex2": 1, "named_entity": 2}


@pytest.mark.parametrize("sid", ["normal_a", "normal_b"])
def test_normal_text_is_not_misclassified_or_altered(sid):
    sample = next(s for s in SAMPLES if s["sample_id"] == sid)
    before = sample["original"]
    repaired, stats = repair_text(before)
    assert repaired == before
    assert stats["total_tokens"] == 0
    assert not has_corruption(repaired)
    assert all(v == 0 for v in corruption_hits(before).values())


def test_corruption_hits_counts_real_patterns():
    s = "室内公共区域卫生xff0c;包食宿xff0c;五险一金"
    assert corruption_hits(s)["hex_escape"] == 2
    assert corruption_hits("要求xff1a;x5c;n1、hello ldquo;worldrdquo;")["hex_escape"] == 2
    assert corruption_hits("要求xff1a;x5c;n1、hello ldquo;worldrdquo;")["named_entity_residue"] == 2
    assert corruption_hits("A\ufffdb")["replacement_char"] == 1
    assert corruption_hits("A\x01B")["control_char"] == 1
    assert corruption_hits("a &amp; b")["html_entity"] == 1
    assert corruption_hits("a\\nb")["literal_backslash_escape"] == 1


def test_actual_html_entity_is_decoded_and_recorded():
    repaired, stats = repair_text("要求：&ldquo;熟悉Excel&rdquo; &amp; Python")
    assert repaired == "要求：“熟悉Excel” & Python"
    assert stats["by_type"].get("html_entity_decoded") == 1
    assert not has_corruption(repaired)


def test_replacement_char_is_not_silently_erased():
    # 不可逆替换字符不能靠删除“变干净”，必须留给 QC 报 fatal
    repaired, stats = repair_text("坏字符\ufffd仍存在")
    assert "\ufffd" in repaired


def test_idempotent_repair():
    sample = next(s for s in SAMPLES if s["sample_id"] == "mixed_tokens")
    once, _ = repair_text(sample["original"])
    twice, stats = repair_text(once)
    assert twice == once
    assert stats["total_tokens"] == 0
