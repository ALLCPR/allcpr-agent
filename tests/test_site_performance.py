"""Tests for the site-performance rollup and its staff-gated Field Guide card."""
from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest

from app.agents.autocpr_site_manager import site_performance as perf
from app.agents.autocpr_site_manager.field_reference import build_field_reference

NOW = datetime(2026, 7, 7, tzinfo=timezone.utc)

_ROWS = [
    {"site": "Newark, CA", "score": 0.9, "completed_at": "2026-07-02T16:00:00Z"},
    {"site": "Newark, CA", "score": 1.0, "completed_at": "2026-07-06T19:00:00Z"},
    {"site": "Newark, CA", "score": 0.8, "completed_at": "2026-06-11T15:00:00Z"},
    {"site": "Santa Clara, CA", "score": 0.95, "completed_at": "2026-06-20T15:00:00Z"},
    {"site": "", "score": 0.5, "completed_at": "2026-07-01T00:00:00Z"},   # no site -> ignored
]


@pytest.fixture
def sm_data(monkeypatch, tmp_path):
    path = tmp_path / "completions.json"
    path.write_text(json.dumps(_ROWS), encoding="utf-8")
    monkeypatch.setenv("ALLCPR_SM_COMPLETIONS_PATH", str(path))
    return path


def test_rollup_counts_this_and_prev_month(sm_data):
    data = perf.site_performance(NOW)
    assert data["has_data"] is True
    assert data["current_month"] == "2026-07" and data["prev_month"] == "2026-06"
    newark = next(s for s in data["sites"] if s["site"] == "Newark, CA")
    assert newark["this_month"] == 2      # Jul 2 + Jul 6
    assert newark["prev_month"] == 1      # Jun 11
    assert newark["total"] == 3
    assert newark["avg_score_pct"] == 90  # (0.9+1.0+0.8)/3 = 0.9
    assert newark["on_track"] is False    # 2 < 31 breakeven


def test_blank_site_rows_are_dropped(sm_data):
    data = perf.site_performance(NOW)
    assert all(s["site"] for s in data["sites"])
    assert {s["site"] for s in data["sites"]} == {"Newark, CA", "Santa Clara, CA"}


def test_field_guide_includes_staff_gated_performance_card(sm_data):
    staff = build_field_reference("en", staff_unlocked=True, now=NOW)
    ids = [s["id"] for s in staff["sections"]]
    assert "site_performance" in ids
    card = next(s for s in staff["sections"] if s["id"] == "site_performance")
    assert card["sensitivity"] == "staff"
    assert card["table"]["columns"][0] == "Site"
    assert any("31" in row[-1] for row in card["table"]["rows"])  # vs-breakeven cell

    pub = build_field_reference("en", staff_unlocked=False, now=NOW)
    assert "site_performance" not in [s["id"] for s in pub["sections"]]
    # hidden staff sections now include compensation, access pointer, and performance
    assert pub["staff_locked_count"] >= 3


def test_no_data_omits_the_card(monkeypatch, tmp_path):
    empty = tmp_path / "empty.json"
    empty.write_text("[]", encoding="utf-8")
    monkeypatch.setenv("ALLCPR_SM_COMPLETIONS_PATH", str(empty))
    assert perf.site_performance(NOW)["has_data"] is False
    staff = build_field_reference("en", staff_unlocked=True, now=NOW)
    assert "site_performance" not in [s["id"] for s in staff["sections"]]


def test_localization_of_performance_card(sm_data):
    zh = build_field_reference("zh", staff_unlocked=True, now=NOW)
    card = next(s for s in zh["sections"] if s["id"] == "site_performance")
    assert card["title"] == "分点运营表现（实时）"
    assert card["table"]["columns"][0] == "分点"
    assert any("达标" in row[-1] or "未达" in row[-1] for row in card["table"]["rows"])
