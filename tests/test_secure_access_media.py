"""ICPIS §21 access/wayfinding media must stay behind the staff token gate.

The photos are internal (doors, lockboxes, wayfinding). These tests assert the
hard boundary: no bytes and no references without a valid staff token, no path
traversal, and the images never leak into the public (ungated) media surfaces.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import web_app
from app.agents.autocpr_site_manager import answer_question, secure_access_media


@pytest.fixture()
def staff_client(monkeypatch):
    monkeypatch.setenv("ALLCPR_STAFF_ACCESS_PIN", "1234")
    client = TestClient(web_app.app)
    token = client.post("/api/staff-access/unlock", json={"pin": "1234"}).json()["token"]
    return client, token


def test_index_files_exist_with_captions():
    items = secure_access_media._index()
    assert len(items) == 14
    for item in items:
        assert secure_access_media.resolve_file(item["file"]) is not None, item["file"]
        assert item["title"] and item["caption"] and item["site"] in ("santa_clara", "newark")


def test_endpoint_requires_staff_token(staff_client):
    client, token = staff_client
    name = secure_access_media._index()[0]["file"]

    assert client.get(f"/api/secure-media/{name}").status_code == 401
    assert client.get(f"/api/secure-media/{name}?staff_access_token=bogus").status_code == 401

    ok = client.get(f"/api/secure-media/{name}?staff_access_token={token}")
    assert ok.status_code == 200
    assert ok.headers["content-type"].startswith("image/")
    assert len(ok.content) > 1000

    header_ok = client.get(f"/api/secure-media/{name}", headers={"X-Staff-Access-Token": token})
    assert header_ok.status_code == 200


def test_endpoint_serves_only_indexed_names(staff_client):
    client, token = staff_client
    for bad in ("nope.jpg", "..%2F..%2Fweb_app.py", "../sop_operational_refs.json"):
        resp = client.get(f"/api/secure-media/{bad}?staff_access_token={token}")
        assert resp.status_code == 404, bad


def test_access_media_locked_vs_unlocked(monkeypatch):
    monkeypatch.setenv("ALLCPR_STAFF_ACCESS_PIN", "1234")
    from app.agents.autocpr_site_manager import staff_access

    locked = answer_question("the door won't open at santa clara")
    assert locked.access_media == []

    token = staff_access.issue_token()
    unlocked = answer_question("the door won't open at santa clara", staff_access_token=token)
    assert unlocked.access_media, "expected §21 photos for an unlocked access question"
    sites = {m["site"] for m in unlocked.access_media}
    assert sites == {"santa_clara"}
    for m in unlocked.access_media:
        assert m["url"].startswith("/api/secure-media/")
        assert m["title"] and m["caption"]

    # No site named → staff see both sites' photos.
    both = answer_question("door won't open", staff_access_token=token)
    assert {m["site"] for m in both.access_media} == {"santa_clara", "newark"}

    # Non-access scenarios never carry them.
    other = answer_question("power outage", staff_access_token=token)
    assert other.access_media == []


def test_secure_media_never_in_public_surfaces(monkeypatch):
    monkeypatch.setenv("ALLCPR_STAFF_ACCESS_PIN", "1234")
    a = answer_question("the door won't open at santa clara")
    for img in a.sop_images:
        assert "/api/secure-media/" not in (img.url or "")
    # Static mount must not expose the secure directory.
    client = TestClient(web_app.app)
    name = secure_access_media._index()[0]["file"]
    assert client.get(f"/static/sop_media/{name}").status_code == 404
