"""The SOP media index must never publish private venue photos.

``app/web/static/sop_media`` is mounted as plain StaticFiles with no staff gate,
so every file the indexer copies there is readable by anyone who can reach the
site. The committed index is hand-curated and small; a rebuild scans ``SOP/``,
which also contains site-survey and wayfinding shots of entrances, lockboxes,
keypads, cameras and elevators. Those belong to the token-gated ``secure_media``
index instead.

Two guarantees are locked here: an unreadable index degrades to "no images"
rather than silently triggering a rebuild, and a deliberate rebuild skips the
private venue directories.
"""
from __future__ import annotations

import json

from app.agents.autocpr_site_manager import sop_media_index as smi


def test_unreadable_index_returns_no_images_instead_of_rebuilding(tmp_path, monkeypatch, caplog):
    """A truncated index must not fall through to a full rescan of SOP/.

    This was the realistic trigger: nothing calls ``force=True`` in normal
    operation, but a partial write leaves JSON that will not parse, and the old
    code treated that as "rebuild from scratch".
    """
    broken = tmp_path / "sop_media_index.json"
    broken.write_text('[{"id": "truncated"', encoding="utf-8")  # invalid JSON
    monkeypatch.setattr(smi, "INDEX_PATH", broken)

    # If this ever rebuilds, it writes to the index path -- assert it does not.
    before = broken.read_text(encoding="utf-8")
    with caplog.at_level("ERROR"):
        items = smi.build_media_index()

    assert items == []
    assert broken.read_text(encoding="utf-8") == before, "a damaged index was overwritten"
    assert any("unreadable" in r.message or "unreadable" in r.getMessage() for r in caplog.records)


def test_rebuild_skips_private_venue_directories(tmp_path, monkeypatch):
    """A deliberate rebuild must not copy access/wayfinding photos into /static."""
    sop_root = tmp_path / "SOP"
    public = sop_root / "smart_manikin_site_inspection"
    private = sop_root / "Smart Manikin" / "场地漏斗" / "1 Example St"
    instruction = sop_root / "Smart Manikin" / "场地漏斗" / "1 Example St" / "instruction"
    for d in (public, private, instruction):
        d.mkdir(parents=True, exist_ok=True)
    # Any bytes will do - the indexer copies files and derives metadata from
    # paths only; it never decodes or inspects image content.
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    (public / "equipment_placement_diagram.png").write_bytes(png)
    (private / "门口box.jpeg").write_bytes(png)
    (private / "摄像头1.jpeg").write_bytes(png)
    (instruction / "IMG_4094.jpeg").write_bytes(png)

    monkeypatch.setattr(smi, "SOP_ROOT", sop_root)
    monkeypatch.setattr(smi, "MEDIA_ROOT", tmp_path / "static_media")
    monkeypatch.setattr(smi, "INDEX_PATH", tmp_path / "out_index.json")

    items = smi.build_media_index(force=True)

    sources = " ".join(str(getattr(i, "source_file", "")) for i in items)
    assert "门口box" not in sources, "a lockbox photo was published to ungated static media"
    assert "摄像头" not in sources, "a camera photo was published to ungated static media"
    assert "instruction" not in sources, "a wayfinding photo was published"
    # The legitimate public diagram still indexes.
    assert any("equipment_placement_diagram" in str(getattr(i, "source_file", "")) for i in items)

    # Nothing private reached the served directory either.
    copied = list((tmp_path / "static_media").rglob("*"))
    assert not any("门口box" in p.name or "摄像头" in p.name for p in copied)


def test_private_source_detection():
    from pathlib import Path

    assert smi._is_private_source(Path("SOP/Smart Manikin/场地漏斗/x/门口box.jpeg")) is True
    assert smi._is_private_source(Path("SOP/a/instruction/IMG_1.jpeg")) is True
    assert smi._is_private_source(Path("SOP/smart_manikin_site_inspection/diagram.png")) is False


def test_committed_index_is_still_the_curated_one():
    """Guards against a stray rebuild being committed.

    The curated entries use readable slug ids; a scan produces sha-derived ids.
    """
    payload = json.loads(smi.INDEX_PATH.read_text(encoding="utf-8"))
    ids = [item["id"] for item in payload]
    assert "equipment_placement_diagram" in ids
    # A sha-based rebuild would produce 12-char hex ids for everything.
    assert not all(len(i) == 12 and all(c in "0123456789abcdef" for c in i) for i in ids)
