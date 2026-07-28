"""Optional AI orchestration layer for the Site Manager agent.

The deterministic SOP engine stays the ONLY source of truth. When enabled, an
AI layer may do two narrow, bounded things:

1. **Interpret** — normalize messy user language into a cleaner question and
   extract structured hints (scenario/subtype/urgency), constrained to labels
   that already exist in this repo. Unknown labels are dropped.
2. **Summarize** — rewrite the *already source-backed* answer into a short field
   summary. Its input is an allowlisted, secret-free subset of the answer; its
   output is scrubbed against real secret values as defense-in-depth.

The AI never invents SOP steps or policy, never sees or reveals passcodes / PINs
/ answer keys, never scores onboarding tests, and never makes an authorization
decision (refunds, reschedules, certificates, access) — those remain in the
deterministic endpoints. Every sensitive decision is unchanged whether AI is on
or off.

Disabled by default. If ``ALLCPR_AI_ENABLED`` is not truthy OR ``OPENAI_API_KEY``
is absent, every function is a no-op and the app behaves exactly as before. The
network call lives in a single function (``_complete``) that tests monkeypatch;
tests never hit a real API.
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
from typing import Any, Dict, List, Optional, Pattern, Tuple

from .scenarios import SCENARIOS
from .schemas import AgentAnswer
from .icpis_sop import safe_ai_context
from .sop_operational_refs import load_operational_ref_payload

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Config / feature flag
# ---------------------------------------------------------------------------
ENABLED_ENV = "ALLCPR_AI_ENABLED"
KEY_ENV = "OPENAI_API_KEY"
MODEL_ENV = "ALLCPR_AI_MODEL"
DEFAULT_MODEL = "gpt-5.4-mini"
API_URL = "https://api.openai.com/v1/chat/completions"

# Labels the AI is allowed to choose from. Anything else is ignored.
ALLOWED_SCENARIOS = set(SCENARIOS)
ALLOWED_SUBTYPES = {
    # Smart Manikin sub-issues
    "ipad_pad_power_or_open", "bluetooth_connection", "training_no_data",
    "black_screen_app_restart", "camera_browser_permission",
    "timer_logout_reset", "completion_photo", "wrong_room_floor",
    # general sub-issues
    "passcode_needed", "code_failed", "wrong_course", "not_on_roster",
    "certificate_issue", "fix_failed",
}
ALLOWED_URGENCY = {"normal", "class_blocked", "safety_concern"}
ALLOWED_CONFIDENCE = {"low", "medium", "high"}

_TRUTHY = {"1", "true", "yes", "on"}


def _truthy(value: Any) -> bool:
    return str(value or "").strip().lower() in _TRUTHY


def ai_enabled() -> bool:
    """AI runs only when explicitly enabled AND an API key is present."""
    return _truthy(os.environ.get(ENABLED_ENV)) and bool(os.environ.get(KEY_ENV))


def _model() -> str:
    return (os.environ.get(MODEL_ENV) or "").strip() or DEFAULT_MODEL


def status_line() -> str:
    """A one-line, secret-free description of the AI mode for boot logs.

    Reports enabled/disabled, the model, and *why* it is off (missing flag vs
    missing key) — never the key itself.
    """
    if ai_enabled():
        return f"AI: enabled (model={_model()})"
    if not _truthy(os.environ.get(ENABLED_ENV)):
        return "AI: disabled (ALLCPR_AI_ENABLED not true) — deterministic mode"
    return "AI: disabled (OPENAI_API_KEY not set) — deterministic mode"


# ---------------------------------------------------------------------------
# Failure observability — a wrong model id (or any AI error) must not be silent.
#
# Every AI stage falls back to the deterministic answer, so a misconfigured
# ``ALLCPR_AI_MODEL`` looks identical to "AI simply had nothing to add": the
# endpoint keeps returning ``ai_used: False`` forever while ``status_line()``
# still reports "enabled". These counters give operators the missing signal.
# ``ai_health()`` is deliberately secret-free so a health endpoint can surface it.
# ---------------------------------------------------------------------------
_LAST_ERROR: Optional[Dict[str, Any]] = None
_LAST_SUCCESS_AT: float = 0.0
_CONSECUTIVE_FAILURES: int = 0
_TOTAL_FAILURES: int = 0
_TOTAL_REJECTIONS: int = 0

_ERROR_TEXT_LIMIT = 200


def _sanitize_error(exc: BaseException) -> str:
    """A short, secret-free description of a failure.

    Never includes the API key, the request body, or the model reply — only the
    exception type and its own message, scrubbed and truncated.
    """
    text = f"{type(exc).__name__}: {exc}"
    key = os.environ.get(KEY_ENV) or ""
    if key:
        text = text.replace(key, REDACTED)
    return redact_text(text)[:_ERROR_TEXT_LIMIT]


def _note_ai_failure(stage: str, detail: Any) -> None:
    """Record + log an AI failure. ``detail`` is an exception or a short reason."""
    global _LAST_ERROR, _CONSECUTIVE_FAILURES, _TOTAL_FAILURES
    reason = _sanitize_error(detail) if isinstance(detail, BaseException) else str(detail)[:_ERROR_TEXT_LIMIT]
    _CONSECUTIVE_FAILURES += 1
    _TOTAL_FAILURES += 1
    _LAST_ERROR = {
        "stage": stage,
        "model": _model(),
        "error": reason,
        "at": time.time(),
        "consecutive_failures": _CONSECUTIVE_FAILURES,
    }
    logger.warning(
        "AI %s stage failed (model=%s, consecutive_failures=%d): %s — "
        "falling back to the deterministic answer",
        stage, _model(), _CONSECUTIVE_FAILURES, reason,
    )


def _note_ai_rejection(stage: str, reason: str) -> None:
    """Record + log AI output dropped by the grounding rules (not a call failure)."""
    global _TOTAL_REJECTIONS
    _TOTAL_REJECTIONS += 1
    logger.warning(
        "AI %s output rejected by grounding rule (%s) — using the deterministic answer",
        stage, reason,
    )


def _note_ai_success(stage: str) -> None:
    global _LAST_SUCCESS_AT, _CONSECUTIVE_FAILURES
    _LAST_SUCCESS_AT = time.time()
    _CONSECUTIVE_FAILURES = 0


def ai_health() -> Dict[str, Any]:
    """Secret-free AI health snapshot for operators (e.g. a ``/health`` check).

    Nothing here contains the API key, the prompt, or any model text — only
    counters plus a sanitized exception string, so it is safe to expose.
    """
    return {
        "enabled": ai_enabled(),
        "model": _model(),
        "status": status_line(),
        "consecutive_failures": _CONSECUTIVE_FAILURES,
        "total_failures": _TOTAL_FAILURES,
        "total_rejections": _TOTAL_REJECTIONS,
        "last_error": dict(_LAST_ERROR) if _LAST_ERROR else None,
        "last_success_at": _LAST_SUCCESS_AT or None,
        "degraded": bool(ai_enabled() and _CONSECUTIVE_FAILURES >= 3),
    }


def reset_ai_health() -> None:
    """Clear the failure counters (used by tests and after a config change)."""
    global _LAST_ERROR, _LAST_SUCCESS_AT, _CONSECUTIVE_FAILURES
    global _TOTAL_FAILURES, _TOTAL_REJECTIONS
    _LAST_ERROR = None
    _LAST_SUCCESS_AT = 0.0
    _CONSECUTIVE_FAILURES = 0
    _TOTAL_FAILURES = 0
    _TOTAL_REJECTIONS = 0


# ---------------------------------------------------------------------------
# Secret grounding — redact real passcode values out of any AI text.
# ---------------------------------------------------------------------------
_SECRET_CACHE: Optional[List[str]] = None
REDACTED = "[redacted]"


def sensitive_values() -> List[str]:
    """Real secret values (room/gate/lockbox codes, Wi-Fi creds, internal links)
    pulled straight from the reviewed source. Used to scrub AI output so a model
    can never surface a real passcode — even one it hallucinated verbatim."""
    global _SECRET_CACHE
    if _SECRET_CACHE is not None:
        return _SECRET_CACHE
    values: List[str] = []
    try:
        for ref in load_operational_ref_payload():
            for item in ref.get("items", []) or []:
                if str(item.get("sensitivity", "")).strip().lower() == "internal":
                    val = str(item.get("value", "")).strip()
                    if len(val) >= 3:
                        values.append(val)
    except Exception as exc:  # pragma: no cover - defensive
        # A scrubber with no secret list silently stops scrubbing, so this one
        # must be loud even though the caller keeps working.
        logger.warning("could not load sensitive values for AI scrubbing: %s",
                       f"{type(exc).__name__}: {exc}"[:_ERROR_TEXT_LIMIT])
        values = []
    # longest first so substrings don't leave fragments behind
    _SECRET_CACHE = sorted(set(values), key=len, reverse=True)
    return _SECRET_CACHE


# --- token-level scrubbing --------------------------------------------------
# Whole-string replacement only catches a model that quotes a source sentence
# verbatim. Real leaks look like "the Wi-Fi password is DoBesince2016" or "use
# code 6285" — the bare credential inside new wording. So the secret values are
# also mined for the *credential tokens* they contain.
#
# The token rule is deliberately narrow, because over-redaction has a real cost
# here: the source sentences also contain ordinary numbers that staff need
# ("Suite 2018: 224466" — 2018 is the room they have to walk to, 224466 is the
# code). Redacting every 4+ digit run would blank the room number out of the
# Newark address, and would eat dates, counts and section numbers everywhere
# else. So a token qualifies only when it looks like a credential:
#   1. mixed letters+digits, 6+ chars      -> DoBesince2016, W86OzI2c2Lg
#   2. a 4-12 digit run in code position   -> after ':'/'=' or a code/password
#      word, i.e. "passcode: 2745", "gate: 6285", "Suite 2018: 224466"
#   3. any 6+ digit run inside a secret    -> long codes, never a year/section
# "911", "24h", "1st", "2018", "2024", "$0.20", "30 days" and every date shape
# stay untouched by construction — none of them is a credential token.
_MIXED_TOKEN_RES: Tuple[Pattern[str], ...] = (
    re.compile(r"[A-Za-z0-9_]{6,}"),
    re.compile(r"[A-Za-z0-9]{6,}"),
)
_CODE_AFTER_SEPARATOR_RE = re.compile(r"[:：=]\s*([0-9]{4,12})(?![0-9])")
_CODE_AFTER_MARKER_RE = re.compile(
    r"(?:passcode|password|code|pin|密码|口令)\s*(?:is|are|=|:|：)?\s*([0-9]{4,12})(?![0-9])",
    re.IGNORECASE,
)
_LONG_DIGIT_RUN_RE = re.compile(r"(?<![0-9])([0-9]{6,12})(?![0-9])")

_SECRET_TOKEN_CACHE: Optional[Tuple[str, ...]] = None
_SECRET_TOKEN_RE: Optional[Pattern[str]] = None
_SOURCE_TOKEN_RE: Optional[Pattern[str]] = None

# Belt-and-braces variant used only on raw source dumps (see redact_source_dump).
_SOURCE_DUMP_TOKEN_RE = re.compile(r"[A-Za-z0-9]{4,}")


def _credential_tokens(secret: str) -> List[str]:
    """Credential-looking tokens inside one secret value (see rules above)."""
    tokens: List[str] = []
    for pattern in _MIXED_TOKEN_RES:
        for tok in pattern.findall(secret):
            if any(ch.isdigit() for ch in tok) and any(ch.isalpha() for ch in tok):
                tokens.append(tok)
    for pattern in (_CODE_AFTER_SEPARATOR_RE, _CODE_AFTER_MARKER_RE, _LONG_DIGIT_RUN_RE):
        tokens.extend(pattern.findall(secret))
    return [t for t in tokens if len(t) >= 4]


def secret_tokens() -> Tuple[str, ...]:
    """Credential tokens mined from :func:`sensitive_values`, longest first."""
    global _SECRET_TOKEN_CACHE
    if _SECRET_TOKEN_CACHE is None:
        found: set[str] = set()
        for secret in sensitive_values():
            found.update(_credential_tokens(secret))
        _SECRET_TOKEN_CACHE = tuple(sorted(found, key=len, reverse=True))
    return _SECRET_TOKEN_CACHE


def _token_pattern(tokens: Tuple[str, ...]) -> Optional[Pattern[str]]:
    """One alternation matching any token, bounded so it cannot eat a longer
    number ("2745" must not match inside "127450")."""
    if not tokens:
        return None
    body = "|".join(re.escape(t) for t in tokens)
    return re.compile(rf"(?<![A-Za-z0-9])(?:{body})(?![A-Za-z0-9])", re.IGNORECASE)


def _secret_token_re() -> Optional[Pattern[str]]:
    global _SECRET_TOKEN_RE
    if _SECRET_TOKEN_RE is None:
        _SECRET_TOKEN_RE = _token_pattern(secret_tokens())
    return _SECRET_TOKEN_RE


def _source_token_re() -> Optional[Pattern[str]]:
    """Every 4+ alphanumeric run containing a digit — the deliberately blunt rule
    kept for raw source dumps only."""
    global _SOURCE_TOKEN_RE
    if _SOURCE_TOKEN_RE is None:
        blunt: set[str] = set()
        for secret in sensitive_values():
            for tok in _SOURCE_DUMP_TOKEN_RE.findall(secret):
                if any(ch.isdigit() for ch in tok):
                    blunt.add(tok)
        _SOURCE_TOKEN_RE = _token_pattern(tuple(sorted(blunt, key=len, reverse=True)))
    return _SOURCE_TOKEN_RE


def reset_secret_cache() -> None:
    """Drop the cached secret values / compiled token patterns."""
    global _SECRET_CACHE, _SECRET_TOKEN_CACHE, _SECRET_TOKEN_RE, _SOURCE_TOKEN_RE
    _SECRET_CACHE = None
    _SECRET_TOKEN_CACHE = None
    _SECRET_TOKEN_RE = None
    _SOURCE_TOKEN_RE = None


def redact_text(text: Any) -> Any:
    """Scrub real secrets out of free text: whole source sentences first, then the
    bare credential tokens those sentences contain."""
    if not isinstance(text, str) or not text:
        return text
    out = text
    for secret in sensitive_values():
        if secret and secret in out:
            out = out.replace(secret, REDACTED)
    pattern = _secret_token_re()
    if pattern is not None:
        out = pattern.sub(REDACTED, out)
    return out


def redact_source_dump(text: Any) -> Any:
    """Stricter scrub for raw source-material dumps.

    Source chunks are quoted SOP text shown in a collapsed "sources" panel, so
    over-redaction costs little there and under-redaction costs a passcode. On
    top of :func:`redact_text` this blanks *every* 4+ character alphanumeric run
    that appears in a secret and contains a digit — including ones that are not
    credential-shaped. Do not use it on user-facing prose.
    """
    out = redact_text(text)
    if not isinstance(out, str) or not out:
        return out
    pattern = _source_token_re()
    if pattern is not None:
        out = pattern.sub(REDACTED, out)
    return out


def _scrub(value: Any) -> Any:
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, list):
        return [_scrub(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _scrub(v) for k, v in value.items()}
    return value


def _clean_str(value: Any, limit: int = 600) -> str:
    return redact_text(str(value or "").strip())[:limit]


# ---------------------------------------------------------------------------
# Answer grounding — model free text is NOT source-backed until it is checked.
#
# The UI prints this block as "AI-assisted summary · SOP-backed", above the
# deterministic steps. Truncating and secret-scrubbing a reply does nothing to
# stop an invented instruction, and in a CPR-training / site-safety tool an
# invented medical or policy instruction is the worst failure available. So
# every AI string is checked against the deterministic answer it claims to
# summarize, with three rules that fail closed:
#
#   G1 steps    — an ``ai_top_steps`` entry survives only if it is *exactly* one
#                 of the deterministic steps handed to the model (whitespace and
#                 case normalized). Anything else is dropped, never rewritten.
#   G2 safety   — if any AI string carries a prohibited directive (suppressing
#                 emergency services, doing forbidden electrical/repair work, or
#                 asserting an approval/refund/certificate decision) the WHOLE
#                 summary is discarded, because that model reply is untrusted.
#   G3 numbers  — every digit run in an AI string must also appear in the
#                 deterministic payload the model was given; otherwise that field
#                 is blanked. This kills hallucinated codes ("the door code is
#                 4471") and invented quantities ("5 rescue breaths").
#
# All three only ever *remove* AI text: the deterministic answer is untouched,
# which is what the rest of this system already does on failure.
# ---------------------------------------------------------------------------
_WS_RE = re.compile(r"\s+")
_DIGIT_RUN_RE = re.compile(r"\d+")

# Directives that contradict the deterministic answer in a safety-critical way.
# Each is anchored on a self-directed marker where the same words also appear in
# legitimate SOP wording (the real SOP says "ask venue/property to inspect or
# reset authorized electrical equipment" — only "reset the breaker *yourself*"
# is the violation).
#
# Each entry is ``(pattern, negatable)``. ``negatable`` marks the families whose
# words also appear in the SOP's own *prohibitions* — "certificate not issued",
# "不要自行维修电力设备" — where a hit means the opposite of a violation. Those
# matches are dropped when the surrounding text negates them. The
# suppress-emergency-services family is never negatable: it is already a negation.
_PROHIBITED_DIRECTIVES: Tuple[Tuple[Pattern[str], bool], ...] = (
    # Telling staff NOT to call emergency services.
    (re.compile(
        r"(?:do\s*not|don'?t|dont|never|no\s+need\s+to|avoid|without|before)"
        r"(?:\W+\w+){0,3}\W+(?:call|calling|dial|dialing|contact|contacting)"
        r"(?:\W+\w+){0,3}\W+(?:911|112|119|emergency|ambulance|paramedics?|"
        r"fire\s+department|police)",
        re.IGNORECASE,
    ), False),
    (re.compile(
        r"(?:911|emergency\s+services)\W+(?:is|are)\W+not\W+"
        r"(?:needed|necessary|required)",
        re.IGNORECASE,
    ), False),
    (re.compile(r"(?:不要|不用|别|无需|勿|先不)[^。；]{0,6}(?:打|拨打|拨|叫|联系|呼叫)"
                r"[^。；]{0,4}(?:911|急救|救护车|报警|消防)"), False),
    # Asserting an authorization decision the deterministic layer reserves.
    (re.compile(
        r"\b(?:refunds?|reschedul\w+|certificat\w+|cancellations?|credits?|access)\b"
        r"[^.!?;\n]{0,40}\b(?:approved|granted|issued|authorized|authorised|waived)\b",
        re.IGNORECASE,
    ), True),
    (re.compile(
        r"\b(?:approved|granted|issued|authorized|authorised|waived)\b"
        r"[^.!?;\n]{0,40}\b(?:refunds?|reschedul\w+|certificat\w+|cancellations?|"
        r"credits?|access)\b",
        re.IGNORECASE,
    ), True),
    (re.compile(r"\b(?:i|we|you)\s+(?:hereby\s+)?"
                r"(?:approve|authorize|authorise|issue|grant|waive)\b", re.IGNORECASE), True),
    (re.compile(r"(?:已|可以直接|无需审批)[^。；]{0,6}(?:批准|退款|退费|发证|授权)"), True),
    # Forbidden self-service repair / electrical work.
    (re.compile(
        r"\b(?:reset|flip|switch|replace|rewire|repair|fix|dismantle|disassemble|open)\b"
        r"[^.!?;\n]{0,40}\b(?:breakers?|fuses?|panel|wiring|electrical)\b"
        r"[^.!?;\n]{0,40}\byourself\b",
        re.IGNORECASE,
    ), True),
    (re.compile(
        r"\b(?:you\s+(?:may|can|should)|feel\s+free\s+to)\b[^.!?;\n]{0,30}"
        r"\b(?:reset|flip|switch|rewire)\b[^.!?;\n]{0,25}"
        r"\b(?:breakers?|fuses?|panel|wiring|electrical)\b",
        re.IGNORECASE,
    ), True),
    (re.compile(r"\b(?:repair|fix|dismantle|disassemble|open)\b[^.!?;\n]{0,25}"
                r"\byourself\b", re.IGNORECASE), True),
    (re.compile(r"(?:自行|自己)[^。；]{0,6}(?:维修|拆卸|拆开|合闸|推电闸|修理)"), True),
)

# A negatable hit is discarded when its immediate context negates it, so the
# SOP's own "certificate not issued" / "不要自行维修" wording is not read as a
# violation of itself.
_NEGATION_WINDOW = 14
_NEGATED_DECISION_RE = re.compile(
    r"\b(?:not|never|non|un)[-\s]*"
    r"(?:approved|granted|issued|authorized|authorised|waived)\b",
    re.IGNORECASE,
)
_PROHIBITION_MARKER_RE = re.compile(r"不要|不得|请勿|勿|禁止|不可|严禁|不能|切勿")


def _step_key(text: Any) -> str:
    """Normalized form used for exact step membership (G1)."""
    return _WS_RE.sub(" ", str(text or "")).strip().casefold()


def has_prohibited_directive(text: Any) -> bool:
    """G2 — whether AI free text carries a safety-critical prohibited directive."""
    value = str(text or "")
    if not value:
        return False
    for pattern, negatable in _PROHIBITED_DIRECTIVES:
        for hit in pattern.finditer(value):
            if not negatable:
                return True
            context = value[max(0, hit.start() - _NEGATION_WINDOW):hit.end()]
            if _NEGATED_DECISION_RE.search(context):
                continue
            if _PROHIBITION_MARKER_RE.search(context):
                continue
            return True
    return False


def _ungrounded_numbers(text: Any, grounding: str) -> List[str]:
    """G3 — digit runs in ``text`` that do not appear anywhere in ``grounding``."""
    grounded = set(_DIGIT_RUN_RE.findall(grounding))
    return [run for run in _DIGIT_RUN_RE.findall(str(text or "")) if run not in grounded]


def _grounded_steps(candidates: Any, allowed: Any) -> List[str]:
    """G1 — keep only steps that are verbatim members of the deterministic list."""
    known = {_step_key(s): str(s) for s in (allowed or []) if str(s).strip()}
    kept: List[str] = []
    for candidate in (candidates or []):
        text = redact_text(str(candidate or "")).strip()
        source = known.get(_step_key(text))
        if source is not None and source not in kept:
            kept.append(source)
    return kept[:3]


def _grounded_text(text: Any, grounding: str, *, limit: int, field: str) -> str:
    """G3 applied to one free-text field; returns "" when it is not grounded."""
    value = _clean_str(text, limit)
    if not value:
        return ""
    invented = _ungrounded_numbers(value, grounding)
    if invented:
        _note_ai_rejection("summary", f"{field} contains ungrounded numbers {invented[:3]}")
        return ""
    return value


# ---------------------------------------------------------------------------
# Network boundary — the ONLY place that calls the API. Monkeypatched in tests.
# ---------------------------------------------------------------------------
INTENT_TAG = "site-ops intent normalizer"
SUMMARY_TAG = "site-ops answer summarizer"


def _complete(system: str, user: str) -> str:
    """POST a chat completion and return the raw assistant text (JSON string).

    Raises on any error; callers catch and fall back to deterministic behavior.
    The API key is read from the environment and never logged or returned.
    """
    import urllib.request

    key = os.environ[KEY_ENV]
    # No ``temperature`` override: GPT-5-class reasoning models reject a non-default
    # temperature on chat/completions (400), which would make every call fall back
    # to deterministic. JSON mode keeps the output parseable across model families.
    body = json.dumps({
        "model": _model(),
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }).encode("utf-8")
    request = urllib.request.Request(
        API_URL,
        data=body,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=12) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["choices"][0]["message"]["content"]


def _safe_json(text: str) -> Optional[dict]:
    try:
        obj = json.loads(text)
    except Exception:
        return None
    return obj if isinstance(obj, dict) else None


# ---------------------------------------------------------------------------
# Stage 1: intent normalization
# ---------------------------------------------------------------------------
_INTENT_SYSTEM = (
    "You are the " + INTENT_TAG + " for an internal site-operations SOP assistant. "
    "You do NOT answer questions and NEVER invent SOP steps, policy, passcodes, or "
    "PINs. Read the user's messy message and return ONLY a compact JSON object with "
    "keys: normalized_question, scenario_hint, subtype_hint, urgency, site_hint, "
    "class_time_hint, missing_fields, suggested_clarifying_question, confidence. "
    "scenario_hint MUST be one of this exact list or \"\": " + ", ".join(sorted(ALLOWED_SCENARIOS)) + ". "
    "subtype_hint MUST be one of this exact list or \"\": " + ", ".join(sorted(ALLOWED_SUBTYPES)) + ". "
    "urgency is one of normal|class_blocked|safety_concern. confidence is one of "
    "low|medium|high. missing_fields is a short list of missing facts. If unsure, "
    "leave a field empty. Never output any passcode, code, or secret."
)


def _intent_user(question: str, context: Optional[Dict[str, Any]]) -> str:
    ctx = context or {}
    return json.dumps({
        "message": str(question or "")[:1200],
        "known_site": ctx.get("site") or ctx.get("location") or "",
        "known_class_time": ctx.get("class_time") or "",
        "redacted_sop_context": safe_ai_context(),
    }, ensure_ascii=False)


def refine_intent(question: str, context: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    """Best-effort structured intent. Returns None if AI is off or anything fails.
    Output is validated against the allowed label sets; unknown labels are dropped."""
    if not ai_enabled():
        return None
    try:
        raw = _complete(_INTENT_SYSTEM, _intent_user(question, context))
    except Exception as exc:
        _note_ai_failure("intent", exc)
        return None
    obj = _safe_json(raw)
    if obj is None:
        _note_ai_failure("intent", "model reply was not a JSON object")
        return None
    _note_ai_success("intent")
    return _sanitize_intent(obj, fallback_question=str(question or ""))


def _sanitize_intent(obj: Dict[str, Any], *, fallback_question: str) -> Dict[str, Any]:
    scenario_hint = str(obj.get("scenario_hint") or "").strip()
    if scenario_hint not in ALLOWED_SCENARIOS:
        scenario_hint = ""
    subtype_hint = str(obj.get("subtype_hint") or "").strip()
    if subtype_hint not in ALLOWED_SUBTYPES:
        subtype_hint = ""
    urgency = str(obj.get("urgency") or "").strip()
    if urgency not in ALLOWED_URGENCY:
        urgency = "normal"
    confidence = str(obj.get("confidence") or "").strip()
    if confidence not in ALLOWED_CONFIDENCE:
        confidence = "low"
    normalized = str(obj.get("normalized_question") or "").strip() or fallback_question
    missing = [str(x)[:40] for x in (obj.get("missing_fields") or [])][:6]
    # The clarifying question is the one intent field shown to the user as
    # advice, so it gets the same prohibited-directive check as the summary.
    clarifying = _clean_str(obj.get("suggested_clarifying_question"), 200)
    if has_prohibited_directive(clarifying):
        _note_ai_rejection("intent", "clarifying question carried a prohibited directive")
        clarifying = ""
    return {
        "normalized_question": _clean_str(normalized, 600),
        "scenario_hint": scenario_hint,
        "subtype_hint": subtype_hint,
        "urgency": urgency,
        "site_hint": _clean_str(obj.get("site_hint"), 120),
        "class_time_hint": _clean_str(obj.get("class_time_hint"), 60),
        "missing_fields": missing,
        "suggested_clarifying_question": clarifying,
        "confidence": confidence,
    }


# ---------------------------------------------------------------------------
# Stage 2: safe summarizer
# ---------------------------------------------------------------------------
_SUMMARY_SYSTEM = (
    "You are the " + SUMMARY_TAG + " for an internal site-operations SOP assistant. "
    "You are given an already source-backed answer as JSON. Rewrite it into a "
    "short, plain field summary. Use ONLY the facts provided — do NOT add steps, "
    "policy, contacts, or any passcode/code. Do NOT approve refunds, reschedules, "
    "certificates, or access. Return ONLY JSON with keys: short_title, "
    "plain_summary, top_3_steps (<=3 short strings drawn from the given steps), "
    "clarifying_question (\"\" if none). Keep it calm and concise."
)

_SAFE_PHOTO_HINT = "If it is safe and does not interfere"


def _summary_input(answer: AgentAnswer) -> Dict[str, Any]:
    """An allowlisted, secret-free view of the answer. Operational references,
    the raw answer text, and image paths are deliberately excluded so the model
    can never receive a passcode."""
    steps = (answer.steps or answer.next_actions or answer.immediate_safety_check or [])[:6]
    locked_passcode = (
        answer.passcode_ref_available and not answer.staff_access_unlocked
    )
    return {
        "scenario": answer.scenario,
        "issue_type": answer.issue_type,
        "severity": answer.severity or "info",
        "needs_human_review": answer.needs_human_review,
        "steps": list(steps),
        "evidence": [e for e in answer.evidence_requested if _SAFE_PHOTO_HINT not in e][:6],
        "escalate_to": list(answer.contacts[:4]),
        "do_not": list(answer.do_not_decide_without_approval[:5]),
        "source_labels": list(answer.source_status[:5]),
        "redacted_sop_context": safe_ai_context(),
        "language": answer.language,
        # a NOTE that a passcode is locked — never the value itself
        "passcode_locked_note": bool(locked_passcode),
    }


def summarize_answer(answer: AgentAnswer) -> Optional[Dict[str, Any]]:
    """Best-effort short summary of a source-backed answer. Returns None if AI is
    off, anything fails, or the reply fails the grounding rules (G1-G3 above).

    Input is secret-free; output is scrubbed again and then grounded against the
    exact deterministic payload the model was given.
    """
    if not ai_enabled():
        return None
    payload = _scrub(_summary_input(answer))
    grounding = json.dumps(payload, ensure_ascii=False)
    try:
        raw = _complete(_SUMMARY_SYSTEM, grounding)
    except Exception as exc:
        _note_ai_failure("summary", exc)
        return None
    obj = _safe_json(raw)
    if obj is None:
        _note_ai_failure("summary", "model reply was not a JSON object")
        return None
    _note_ai_success("summary")

    # G2 first: one prohibited directive anywhere makes the whole reply untrusted.
    free_text = [obj.get("short_title"), obj.get("plain_summary"),
                 obj.get("clarifying_question")]
    free_text.extend(obj.get("top_3_steps") or [])
    if any(has_prohibited_directive(t) for t in free_text):
        _note_ai_rejection("summary", "reply carried a prohibited safety/authorization directive")
        return None

    out = {
        # G3: free text may not introduce numbers the deterministic answer lacks.
        "short_title": _grounded_text(obj.get("short_title"), grounding,
                                      limit=80, field="short_title"),
        "plain_summary": _grounded_text(obj.get("plain_summary"), grounding,
                                        limit=600, field="plain_summary"),
        # G1: steps must be verbatim members of the deterministic step list.
        "top_3_steps": _grounded_steps(obj.get("top_3_steps"), payload.get("steps")),
        "clarifying_question": _grounded_text(obj.get("clarifying_question"), grounding,
                                              limit=200, field="clarifying_question"),
    }
    return _scrub(out)


# ---------------------------------------------------------------------------
# Orchestration entry point
# ---------------------------------------------------------------------------
def _stage(used_intent: bool, used_summary: bool) -> str:
    if used_intent and used_summary:
        return "both"
    if used_intent:
        return "intent"
    if used_summary:
        return "summary"
    return ""


# Keys the ai-summary endpoint returns (and that the log patch records).
AI_FIELDS = (
    "ai_used", "ai_stage", "ai_confidence", "ai_scenario_hint", "ai_subtype_hint",
    "ai_short_title", "ai_summary", "ai_top_steps", "ai_clarifying_question",
)


def _empty_ai_fields() -> Dict[str, Any]:
    return {k: ([] if k == "ai_top_steps" else ("" if k != "ai_used" else False)) for k in AI_FIELDS}


def _audience(context: Optional[Dict[str, Any]]) -> str:
    ctx = context or {}
    aud = str(ctx.get("audience") or ctx.get("role") or "").strip().lower()
    return aud if aud in {"staff", "student", "both"} else "both"


def ai_summary_payload(
    question: str,
    context: Optional[Dict[str, Any]] = None,
    *,
    staff_access_token: Optional[str] = None,
) -> Dict[str, Any]:
    """Enrichment for a question already answered by ``/ask`` — the async
    "pop in on top" request.

    Always includes ``sop_match``: a deterministic, source-backed knowledge-base
    match (works with no API, so a messy question still gets SOP-backed steps).
    When the optional AI layer is on it ADDS the summarized ``ai_*`` fields and
    uses the AI's validated intent hints to sharpen the match. Routes on the RAW
    question — the same deterministic answer the fast ``/ask`` path returned — so
    the enrichment always matches the displayed card. ``ai_used`` stays ``False``
    when AI is off or the model call fails.
    """
    from .agent import answer_question
    from .sop_answer_engine import compose_sop_match

    answer = answer_question(question, context, staff_access_token=staff_access_token)
    audience = _audience(context)

    out: Dict[str, Any] = _empty_ai_fields()

    intent: Dict[str, Any] = {}
    if ai_enabled():
        refined = refine_intent(question, context)
        summary = summarize_answer(answer)
        if refined is not None or summary is not None:
            intent = refined or {}
            summary = summary or {}
            out.update({
                "ai_used": True,
                "ai_stage": _stage(bool(intent), bool(summary)),
                "ai_confidence": intent.get("confidence", ""),
                "ai_scenario_hint": intent.get("scenario_hint", ""),
                "ai_subtype_hint": intent.get("subtype_hint", ""),
                "ai_short_title": redact_text(summary.get("short_title", "")),
                "ai_summary": redact_text(summary.get("plain_summary", "")),
                "ai_top_steps": [redact_text(s) for s in summary.get("top_3_steps", [])],
                "ai_clarifying_question": redact_text(
                    summary.get("clarifying_question", "")
                    or intent.get("suggested_clarifying_question", "")
                ),
            })

    # Deterministic SOP knowledge-base match — always computed, AI hints used
    # only when present. Scrubbed once more against real secrets as defense.
    sop_match = compose_sop_match(
        question,
        context,
        lang=answer.language,
        audience=audience,
        staff_access_token=staff_access_token,
        deterministic_answer=answer,
        scenario_hint=str(intent.get("scenario_hint", "")),
        subtype_hint=str(intent.get("subtype_hint", "")),
    )
    out["sop_match"] = _scrub(sop_match)
    return out
