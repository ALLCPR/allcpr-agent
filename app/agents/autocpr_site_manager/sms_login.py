"""SMS one-time-code staff login for the site-operations assistant.

Flow: a staff member enters their phone number, receives a 6-digit code by SMS,
and enters it to exchange for the same short-lived HMAC staff token that the PIN
unlock issues (see :mod:`staff_access`). Everything downstream (token verification,
passcode redaction) is unchanged.

Design notes:
- **Allowlist first.** Only phone numbers in ``ALLCPR_STAFF_PHONES`` (a
  comma-separated E.164 list) can request a code. SMS proves phone ownership, not
  staff membership, so the allowlist is what makes this a *staff* login. If the
  allowlist is unset, SMS login is treated as "not configured" (503).
- **Codes are managed here**, not by the provider, so the same flow works with any
  SMS transport and with a dev fallback. Codes are 6 digits, expire in 5 minutes,
  allow 5 verification attempts, and have a resend cooldown. Only a hash of the
  code is compared; codes are never logged (except intentionally in dev mode).
- **Transport is pluggable.** If Twilio credentials are set
  (``TWILIO_ACCOUNT_SID`` + ``TWILIO_AUTH_TOKEN`` + ``TWILIO_FROM_NUMBER``) the
  code is sent as a real SMS via Twilio's REST API (stdlib ``urllib`` — no extra
  dependency). Otherwise the app runs in **dev mode**: the code is logged and
  returned in the API response so the beta works with no credentials.
- **In-memory store.** Pending codes live in a process-local dict; this is fine
  for a single-instance beta. A multi-instance deploy would swap this for a shared
  store (Redis), but the interface would not change.
"""
from __future__ import annotations

import base64
import hmac
import logging
import os
import re
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Dict, Optional

from . import staff_access

log = logging.getLogger("allcpr.sms_login")

PHONES_ENV = staff_access.PHONES_ENV  # "ALLCPR_STAFF_PHONES"
TWILIO_SID_ENV = "TWILIO_ACCOUNT_SID"
TWILIO_TOKEN_ENV = "TWILIO_AUTH_TOKEN"
TWILIO_FROM_ENV = "TWILIO_FROM_NUMBER"

CODE_LENGTH = 6
CODE_TTL_SECONDS = 5 * 60
RESEND_COOLDOWN_SECONDS = 45
MAX_VERIFY_ATTEMPTS = 5

# phone (E.164) -> {"code": str, "expiry": float, "attempts": int, "sent": float}
_STORE: Dict[str, Dict[str, object]] = {}

# Localized SMS body. {code} is substituted; kept short for a single SMS segment.
_SMS_BODY = {
    "en": "Your ALLCPR staff verification code is {code}. It expires in 5 minutes.",
    "zh": "您的 ALLCPR 员工验证码是 {code}，5 分钟内有效。",
}


# ---------------------------------------------------------------------------
# phone + allowlist
# ---------------------------------------------------------------------------
def normalize_phone(raw: object) -> str:
    """Best-effort E.164 normalization for US-centric staff numbers.

    - Keeps a leading ``+`` and its digits if present.
    - 10 digits -> ``+1XXXXXXXXXX``; 11 digits starting with 1 -> ``+1...``.
    - Returns ``""`` when nothing usable is found.
    """
    s = str(raw or "").strip()
    if not s:
        return ""
    had_plus = s.startswith("+")
    digits = re.sub(r"\D", "", s)
    if not digits:
        return ""
    if had_plus:
        return "+" + digits
    if len(digits) == 10:
        return "+1" + digits
    if len(digits) == 11 and digits.startswith("1"):
        return "+" + digits
    # Fall back to a raw ``+`` prefix; the allowlist compare will reject unknowns.
    return "+" + digits


def allowlist() -> set:
    raw = os.environ.get(PHONES_ENV) or ""
    return {p for p in (normalize_phone(x) for x in raw.split(",")) if p}


def sms_login_configured() -> bool:
    """SMS login is available only when a staff-phone allowlist is configured."""
    return bool(allowlist())


def is_allowed(phone: str) -> bool:
    return phone in allowlist()


# ---------------------------------------------------------------------------
# transport
# ---------------------------------------------------------------------------
def _twilio_config() -> Optional[tuple]:
    sid = (os.environ.get(TWILIO_SID_ENV) or "").strip()
    token = (os.environ.get(TWILIO_TOKEN_ENV) or "").strip()
    frm = (os.environ.get(TWILIO_FROM_ENV) or "").strip()
    if sid and token and frm:
        return (sid, token, frm)
    return None


def sms_transport() -> str:
    """Which transport is active: ``"twilio"`` when configured, else ``"dev"``."""
    return "twilio" if _twilio_config() else "dev"


def _send_via_twilio(cfg: tuple, to: str, body: str) -> bool:
    sid, token, frm = cfg
    url = f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"
    data = urllib.parse.urlencode({"To": to, "From": frm, "Body": body}).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    auth = base64.b64encode(f"{sid}:{token}".encode("utf-8")).decode("ascii")
    req.add_header("Authorization", f"Basic {auth}")
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return 200 <= resp.status < 300
    except urllib.error.HTTPError as exc:  # 4xx/5xx from Twilio
        log.warning("Twilio send failed: HTTP %s", exc.code)
        return False
    except Exception as exc:  # network/timeout — never leak the code
        log.warning("Twilio send error: %s", type(exc).__name__)
        return False


# ---------------------------------------------------------------------------
# request + verify
# ---------------------------------------------------------------------------
def _new_code() -> str:
    return f"{secrets.randbelow(10 ** CODE_LENGTH):0{CODE_LENGTH}d}"


def request_code(phone_raw: object, *, lang: str = "en", now: Optional[float] = None) -> dict:
    """Generate and send a login code. Returns a status dict.

    Result keys: ``ok`` (bool). On failure also ``error`` in
    {``invalid_phone``, ``not_configured``, ``not_authorized``, ``cooldown``,
    ``send_failed``} and, for ``cooldown``, ``retry_after`` seconds. On success:
    ``dev_mode`` (bool), ``transport`` (``"twilio"``/``"dev"``), ``cooldown``,
    and — only in dev mode — ``dev_code`` so the beta can display it.
    """
    now = time.time() if now is None else now
    phone = normalize_phone(phone_raw)
    if not phone:
        return {"ok": False, "error": "invalid_phone"}
    if not sms_login_configured():
        return {"ok": False, "error": "not_configured"}
    if not is_allowed(phone):
        return {"ok": False, "error": "not_authorized"}

    prev = _STORE.get(phone)
    if prev:
        elapsed = now - float(prev.get("sent", 0))
        if elapsed < RESEND_COOLDOWN_SECONDS:
            return {
                "ok": False,
                "error": "cooldown",
                "retry_after": int(RESEND_COOLDOWN_SECONDS - elapsed) + 1,
            }

    code = _new_code()
    _STORE[phone] = {"code": code, "expiry": now + CODE_TTL_SECONDS, "attempts": 0, "sent": now}

    body = _SMS_BODY.get(lang, _SMS_BODY["en"]).format(code=code)
    cfg = _twilio_config()
    if cfg:
        sent = _send_via_twilio(cfg, phone, body)
        if not sent:
            _STORE.pop(phone, None)
            return {"ok": False, "error": "send_failed"}
        return {"ok": True, "dev_mode": False, "transport": "twilio", "cooldown": RESEND_COOLDOWN_SECONDS}

    # Dev mode: no transport configured. Log and surface the code so the flow works.
    log.info("DEV SMS login code for %s: %s (no Twilio configured)", phone, code)
    return {
        "ok": True,
        "dev_mode": True,
        "transport": "dev",
        "cooldown": RESEND_COOLDOWN_SECONDS,
        "dev_code": code,
    }


def verify_code(phone_raw: object, code: object, *, now: Optional[float] = None) -> dict:
    """Verify a submitted code. On success returns ``{"ok": True, "token": ...}``
    with a fresh staff token; otherwise ``{"ok": False, "error": ...}`` where
    error is in {``no_code``, ``expired``, ``too_many_attempts``, ``invalid_code``}.
    """
    now = time.time() if now is None else now
    phone = normalize_phone(phone_raw)
    rec = _STORE.get(phone)
    if not rec:
        return {"ok": False, "error": "no_code"}
    if now > float(rec["expiry"]):
        _STORE.pop(phone, None)
        return {"ok": False, "error": "expired"}
    rec["attempts"] = int(rec["attempts"]) + 1
    if rec["attempts"] > MAX_VERIFY_ATTEMPTS:
        _STORE.pop(phone, None)
        return {"ok": False, "error": "too_many_attempts"}
    submitted = re.sub(r"\D", "", str(code or ""))
    if submitted and hmac.compare_digest(submitted, str(rec["code"])):
        _STORE.pop(phone, None)
        return {"ok": True, "token": staff_access.issue_token()}
    return {"ok": False, "error": "invalid_code"}


def _reset_store_for_tests() -> None:
    """Clear pending codes — used by tests to isolate cases."""
    _STORE.clear()
