"""Tests for the Field Guide reference (module + endpoint).

Covers: the SOP + operations reference is assembled and localized, staff-only
sections (compensation detail, site-access pointer) are gated behind the staff
token, and no access code, Wi-Fi password, PIN, or handover credential is ever
emitted — even in the fully-unlocked staff view.
"""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

import web_app
from app.agents.autocpr_site_manager.field_reference import build_field_reference

# Real secrets from the reviewed sources that must never appear in the guide.
_FORBIDDEN = ["2745", "224466", "6285", "DoBesince2016", "DoBeUSA", "ab123cd456", "Gosvea2024"]


@pytest.fixture(autouse=True)
def _no_completion_data(monkeypatch, tmp_path):
    """Neutralize the computed site-performance card so these tests validate only
    the static Field Guide sections + gating. The card is covered separately in
    test_site_performance.py."""
    empty = tmp_path / "no_completions.json"
    empty.write_text("[]", encoding="utf-8")
    monkeypatch.setenv("ALLCPR_SM_COMPLETIONS_PATH", str(empty))


def _blob(payload) -> str:
    return json.dumps(payload, ensure_ascii=False)


def test_public_build_hides_staff_sections_and_counts_them():
    pub = build_field_reference("en", staff_unlocked=False)
    ids = [s["id"] for s in pub["sections"]]
    assert "core_rules" in ids
    assert "device_troubleshooting" in ids
    assert "kpi_incentives" not in ids       # staff-only: compensation detail
    assert "site_access" not in ids          # staff-only: access pointer
    assert pub["staff_locked_count"] == 2
    assert pub["staff_unlocked"] is False


def test_staff_build_includes_staff_sections():
    staff = build_field_reference("en", staff_unlocked=True)
    ids = [s["id"] for s in staff["sections"]]
    assert "kpi_incentives" in ids
    assert "site_access" in ids
    assert staff["staff_locked_count"] == 0


def test_escalation_matrix_table_is_sourced_from_the_sop():
    pub = build_field_reference("en")
    dt = next(s for s in pub["sections"] if s["id"] == "device_troubleshooting")
    table = dt["table"]
    assert table["columns"] and len(table["rows"]) >= 5
    # every row has the four escalation-matrix columns
    assert all(len(row) == len(table["columns"]) for row in table["rows"])
    flat = _blob(table)
    assert "power" in flat.lower()  # e.g. iPad/tablet power row


def test_localization_switches_language():
    zh = build_field_reference("zh", staff_unlocked=True)
    assert zh["lang"] == "zh"
    core = next(s for s in zh["sections"] if s["id"] == "core_rules")
    assert core["title"] == "现场核心规则"
    en = build_field_reference("en")
    core_en = next(s for s in en["sections"] if s["id"] == "core_rules")
    assert core_en["title"] == "Core field rules"


def test_no_secret_ever_appears_even_when_unlocked():
    blob = _blob(build_field_reference("en", staff_unlocked=True))
    blob_zh = _blob(build_field_reference("zh", staff_unlocked=True))
    for secret in _FORBIDDEN:
        assert secret not in blob, f"leaked {secret} (en)"
        assert secret not in blob_zh, f"leaked {secret} (zh)"


# --- endpoint -------------------------------------------------------------
def test_endpoint_open_mode_returns_all_sections_when_no_pin():
    # No staff PIN configured -> local open mode -> staff sections visible.
    client = TestClient(web_app.app)
    resp = client.get("/api/field-reference?lang=en")
    assert resp.status_code == 200
    data = resp.json()
    ids = [s["id"] for s in data["sections"]]
    assert "kpi_incentives" in ids and "site_access" in ids
    assert data["staff_locked_count"] == 0


def test_endpoint_gates_staff_sections_when_pin_set_and_no_token(monkeypatch):
    monkeypatch.setenv("ALLCPR_STAFF_ACCESS_PIN", "1234")
    client = TestClient(web_app.app)
    data = client.get("/api/field-reference").json()
    ids = [s["id"] for s in data["sections"]]
    assert "kpi_incentives" not in ids and "site_access" not in ids
    assert data["staff_locked_count"] == 2


def test_endpoint_reveals_staff_sections_with_valid_token(monkeypatch):
    monkeypatch.setenv("ALLCPR_STAFF_ACCESS_PIN", "1234")
    client = TestClient(web_app.app)
    token = client.post("/api/staff-access/unlock", json={"pin": "1234"}).json()["token"]
    data = client.get(
        "/api/field-reference", headers={"X-Staff-Access-Token": token}
    ).json()
    ids = [s["id"] for s in data["sections"]]
    assert "kpi_incentives" in ids and "site_access" in ids


def test_endpoint_never_leaks_a_secret(monkeypatch):
    monkeypatch.setenv("ALLCPR_STAFF_ACCESS_PIN", "1234")
    client = TestClient(web_app.app)
    token = client.post("/api/staff-access/unlock", json={"pin": "1234"}).json()["token"]
    blob = client.get(
        "/api/field-reference?lang=en", headers={"X-Staff-Access-Token": token}
    ).text
    for secret in _FORBIDDEN:
        assert secret not in blob, f"endpoint leaked {secret}"
