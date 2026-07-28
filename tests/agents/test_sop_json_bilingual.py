"""Bilingual integrity of the Smart Manikin site-inspection SOP data file.

``smart_manikin_inspection._sec`` returns ``block.get(lang)`` verbatim, so any
``zh`` entry that still holds English text is served straight to Chinese-speaking
staff under a Chinese heading. These tests walk the JSON generically — every new
section is covered automatically — and lock in three invariants:

* every ``zh`` string carries Chinese characters,
* every ``en`` / ``zh`` pair has the same number of entries,
* no ``zh`` string is a byte-for-byte copy of its ``en`` counterpart.
"""
from __future__ import annotations

import json
from typing import Any, Dict, Iterator, List, Tuple

import pytest

from app.agents.autocpr_site_manager.smart_manikin_inspection import SOP_PATH

# Unified CJK blocks (BMP + supplementary ideographic planes) used by Simplified
# Chinese. Punctuation-only strings such as "（可选）" do not count as Chinese.
_CJK_RANGES = (
    (0x3400, 0x4DBF),
    (0x4E00, 0x9FFF),
    (0xF900, 0xFAFF),
    (0x20000, 0x2A6DF),
    (0x2A700, 0x2EBEF),
    (0x2F800, 0x2FA1F),
)


def _has_cjk(text: str) -> bool:
    return any(
        any(low <= ord(ch) <= high for low, high in _CJK_RANGES) for ch in text
    )


@pytest.fixture(scope="module")
def sop() -> Dict[str, Any]:
    return json.loads(SOP_PATH.read_text(encoding="utf-8"))


def _walk(node: Any, path: str = "") -> Iterator[Tuple[str, Dict[str, Any]]]:
    """Yield (dotted path, mapping) for every mapping in the document."""
    if isinstance(node, dict):
        yield path or "<root>", node
        for key, value in node.items():
            yield from _walk(value, f"{path}.{key}" if path else key)
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from _walk(value, f"{path}[{index}]")


def _list_pairs(sop: Dict[str, Any]) -> List[Tuple[str, List[str], List[str]]]:
    """Every ``{"en": [...], "zh": [...]}`` block in the document."""
    pairs = []
    for path, block in _walk(sop):
        if isinstance(block.get("en"), list) or isinstance(block.get("zh"), list):
            pairs.append((path, block.get("en") or [], block.get("zh") or []))
    return pairs


def _scalar_pairs(sop: Dict[str, Any]) -> List[Tuple[str, str, str]]:
    """Every ``<name>_en`` / ``<name>_zh`` string pair in the document."""
    pairs = []
    for path, block in _walk(sop):
        for key, value in block.items():
            if not key.endswith("_en") or not isinstance(value, str):
                continue
            zh_key = f"{key[:-3]}_zh"
            zh_value = block.get(zh_key)
            if isinstance(zh_value, str):
                prefix = "" if path == "<root>" else f"{path}."
                pairs.append((f"{prefix}{key[:-3]}", value, zh_value))
    return pairs


def test_sop_has_bilingual_blocks_to_check(sop):
    # Guards the generic walk itself: if it ever stops finding blocks, the
    # assertions below would pass vacuously.
    assert len(_list_pairs(sop)) >= 10
    assert len(_scalar_pairs(sop)) >= 5


def test_every_zh_list_entry_is_chinese(sop):
    offenders = [
        (path, index, entry)
        for path, _en, zh in _list_pairs(sop)
        for index, entry in enumerate(zh)
        if not _has_cjk(entry)
    ]
    assert not offenders, f"zh entries without Chinese characters: {offenders}"


def test_every_zh_scalar_is_chinese(sop):
    offenders = [
        (path, zh) for path, _en, zh in _scalar_pairs(sop) if not _has_cjk(zh)
    ]
    assert not offenders, f"*_zh values without Chinese characters: {offenders}"


def test_en_and_zh_lists_have_equal_length(sop):
    mismatched = [
        (path, len(en), len(zh))
        for path, en, zh in _list_pairs(sop)
        if len(en) != len(zh)
    ]
    assert not mismatched, f"en/zh length mismatch (path, en, zh): {mismatched}"


def test_no_zh_entry_is_a_copy_of_its_en_counterpart(sop):
    copies = [
        (path, index, entry)
        for path, en, zh in _list_pairs(sop)
        for index, entry in enumerate(zh)
        if index < len(en) and entry == en[index]
    ]
    copies += [
        (path, None, zh) for path, en, zh in _scalar_pairs(sop) if zh == en
    ]
    assert not copies, f"zh values identical to en: {copies}"


def test_sop_json_has_no_emoji(sop):
    raw = SOP_PATH.read_text(encoding="utf-8")
    emoji = sorted(
        {
            ch
            for ch in raw
            if 0x1F000 <= ord(ch) <= 0x1FAFF or 0x2600 <= ord(ch) <= 0x27BF
        }
    )
    assert not emoji, f"emoji found in SOP data: {emoji}"
