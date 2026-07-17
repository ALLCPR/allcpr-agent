"""Tests for SMS one-time-code staff login (app.agents.autocpr_site_manager.sms_login)."""
from __future__ import annotations

import pytest

from app.agents.autocpr_site_manager import sms_login, staff_access

ALLOW = "+14085551234"


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    # Isolate each test: fresh code store, a known allowlist, no Twilio (dev mode).
    sms_login._reset_store_for_tests()
    monkeypatch.setenv(staff_access.PHONES_ENV, "408-555-1234, +1 650 555 9999")
    monkeypatch.delenv(sms_login.TWILIO_SID_ENV, raising=False)
    monkeypatch.delenv(sms_login.TWILIO_TOKEN_ENV, raising=False)
    monkeypatch.delenv(sms_login.TWILIO_FROM_ENV, raising=False)
    monkeypatch.delenv(staff_access.PIN_ENV, raising=False)
    monkeypatch.delenv(staff_access.SECRET_ENV, raising=False)
    yield
    sms_login._reset_store_for_tests()


def test_normalize_phone_variants():
    assert sms_login.normalize_phone("(408) 555-1234") == "+14085551234"
    assert sms_login.normalize_phone("4085551234") == "+14085551234"
    assert sms_login.normalize_phone("14085551234") == "+14085551234"
    assert sms_login.normalize_phone("+44 7911 123456") == "+447911123456"
    assert sms_login.normalize_phone("") == ""
    assert sms_login.normalize_phone(None) == ""


def test_allowlist_and_configured():
    assert sms_login.sms_login_configured() is True
    assert sms_login.is_allowed("+14085551234")
    assert sms_login.is_allowed("+16505559999")
    assert not sms_login.is_allowed("+14150000000")


def test_not_configured(monkeypatch):
    monkeypatch.delenv(staff_access.PHONES_ENV, raising=False)
    assert sms_login.sms_login_configured() is False
    r = sms_login.request_code("408-555-1234")
    assert r == {"ok": False, "error": "not_configured"}


def test_request_code_dev_mode_returns_code():
    r = sms_login.request_code("408-555-1234", lang="en")
    assert r["ok"] and r["dev_mode"] is True and r["transport"] == "dev"
    assert len(r["dev_code"]) == sms_login.CODE_LENGTH and r["dev_code"].isdigit()


def test_request_code_rejects_unlisted_and_invalid():
    assert sms_login.request_code("415-000-0000")["error"] == "not_authorized"
    assert sms_login.request_code("")["error"] == "invalid_phone"


def test_verify_success_issues_valid_token():
    code = sms_login.request_code("408-555-1234")["dev_code"]
    v = sms_login.verify_code("408-555-1234", code)
    assert v["ok"] is True
    assert staff_access.verify_token(v["token"]) is True


def test_verify_wrong_then_right():
    code = sms_login.request_code("408-555-1234")["dev_code"]
    assert sms_login.verify_code("408-555-1234", "000000" if code != "000000" else "111111")["error"] == "invalid_code"
    assert sms_login.verify_code("408-555-1234", code)["ok"] is True


def test_verify_no_code():
    assert sms_login.verify_code("408-555-1234", "123456")["error"] == "no_code"


def test_code_expiry():
    r = sms_login.request_code("408-555-1234", now=1000.0)
    code = r["dev_code"]
    late = 1000.0 + sms_login.CODE_TTL_SECONDS + 1
    assert sms_login.verify_code("408-555-1234", code, now=late)["error"] == "expired"


def test_max_attempts_lockout():
    code = sms_login.request_code("408-555-1234")["dev_code"]
    wrong = "999999" if code != "999999" else "888888"
    for _ in range(sms_login.MAX_VERIFY_ATTEMPTS):
        assert sms_login.verify_code("408-555-1234", wrong)["error"] == "invalid_code"
    # One more attempt is locked out even with the correct code.
    assert sms_login.verify_code("408-555-1234", code)["error"] == "too_many_attempts"


def test_resend_cooldown():
    sms_login.request_code("408-555-1234", now=1000.0)
    cool = sms_login.request_code("408-555-1234", now=1000.0 + 5)
    assert cool["error"] == "cooldown" and cool["retry_after"] >= 1
    # After the cooldown window a new code can be sent.
    ok = sms_login.request_code("408-555-1234", now=1000.0 + sms_login.RESEND_COOLDOWN_SECONDS + 1)
    assert ok["ok"] is True


def test_twilio_transport_selected_and_used(monkeypatch):
    monkeypatch.setenv(sms_login.TWILIO_SID_ENV, "ACxxx")
    monkeypatch.setenv(sms_login.TWILIO_TOKEN_ENV, "tok")
    monkeypatch.setenv(sms_login.TWILIO_FROM_ENV, "+15005550006")
    assert sms_login.sms_transport() == "twilio"
    sent = {}

    def fake_send(cfg, to, body):
        sent["to"] = to
        sent["body"] = body
        return True

    monkeypatch.setattr(sms_login, "_send_via_twilio", fake_send)
    r = sms_login.request_code("408-555-1234")
    assert r["ok"] is True and r["dev_mode"] is False and r["transport"] == "twilio"
    assert "dev_code" not in r  # code never leaked when a real transport is used
    assert sent["to"] == "+14085551234" and "ALLCPR" in sent["body"]


def test_twilio_send_failure_reports_error(monkeypatch):
    monkeypatch.setenv(sms_login.TWILIO_SID_ENV, "ACxxx")
    monkeypatch.setenv(sms_login.TWILIO_TOKEN_ENV, "tok")
    monkeypatch.setenv(sms_login.TWILIO_FROM_ENV, "+15005550006")
    monkeypatch.setattr(sms_login, "_send_via_twilio", lambda *a, **k: False)
    assert sms_login.request_code("408-555-1234")["error"] == "send_failed"
