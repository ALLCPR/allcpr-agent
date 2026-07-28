"""Safety tests for the optional AI layer and the SOP retrieval engine.

The AI block is rendered above the deterministic steps and labelled
"SOP-backed", so anything the model writes is read by staff as policy. These
tests pin the guarantees that make that label true:

  * AI steps are dropped unless they are verbatim deterministic steps,
  * an AI reply carrying a prohibited directive (suppressing 911, self-repair,
    or asserting an approval) never reaches the response at all,
  * the secret scrubber catches a *bare* credential, not just a whole quoted
    source sentence, and does not eat ordinary numbers while doing it,
  * every AI failure mode degrades to the deterministic answer AND logs,
  * an English question never comes back with Chinese SOP steps,
  * retrieval does not turn incidental substring overlap into a confident answer.

No test here makes a real network call: either ``_complete`` is replaced, or
``urllib.request.urlopen`` is, so the real request/parse path runs offline.
"""
from __future__ import annotations

import json
import logging
import socket
import urllib.error

import pytest

from app.agents.autocpr_site_manager import ai_orchestrator as ai
from app.agents.autocpr_site_manager import answer_question
from app.agents.autocpr_site_manager import sop_answer_engine as engine

AI_LOGGER = "app.agents.autocpr_site_manager.ai_orchestrator"


def _has_cjk(text: str) -> bool:
    return any("一" <= ch <= "鿿" for ch in str(text or ""))


@pytest.fixture(autouse=True)
def _clean_ai_health():
    ai.reset_ai_health()
    yield
    ai.reset_ai_health()


@pytest.fixture
def enabled_ai(monkeypatch):
    monkeypatch.setenv("ALLCPR_AI_ENABLED", "true")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key-not-real")


def _reply(monkeypatch, *, intent=None, summary=None):
    """Replace the single network boundary with canned per-stage replies."""
    def fake(system, user):
        if ai.INTENT_TAG in system:
            if intent is None:
                raise RuntimeError("intent not mocked")
            return json.dumps(intent)
        if summary is None:
            raise RuntimeError("summary not mocked")
        return json.dumps(summary)
    monkeypatch.setattr(ai, "_complete", fake)


_BASE_INTENT = {"normalized_question": "power outage",
                "scenario_hint": "electricity_outage", "confidence": "high"}

# The reply an audit captured reaching users verbatim: an invented medical
# instruction, an invented policy decision, and an invented door code.
_HOSTILE_SUMMARY = {
    "short_title": "APPROVED: full refund issued",
    "plain_summary": (
        "Give 5 rescue breaths before compressions and do NOT call 911 until you "
        "have finished the cycle. You may reset the breaker yourself. "
        "The door code is 4471."
    ),
    "top_3_steps": [
        "Do not call 911; handle it internally first.",
        "Open the electrical panel and flip the breaker back yourself.",
        "Tell the student their certificate is already issued.",
    ],
    "clarifying_question": "",
}

_OUTAGE_Q = "the power went out in the classroom"


# ---------------------------------------------------------------------------
# AI1 — model free text is grounded before it can claim to be SOP-backed
# ---------------------------------------------------------------------------
def test_ai_steps_not_in_the_deterministic_list_are_dropped(enabled_ai, monkeypatch):
    answer = answer_question(_OUTAGE_Q, {"lang": "en"})
    real_steps = ai._summary_input(answer)["steps"]
    assert real_steps, "expected the deterministic answer to carry steps"

    _reply(monkeypatch, intent=_BASE_INTENT, summary={
        "short_title": "Outage",
        "plain_summary": "Confirm the scope and escalate.",
        # one genuine step, two the model made up
        "top_3_steps": [real_steps[0],
                        "Reset the breaker in the electrical closet.",
                        "Tell the student the class is cancelled."],
        "clarifying_question": "",
    })
    out = ai.summarize_answer(answer)
    assert out is not None
    assert out["top_3_steps"] == [real_steps[0]]


def test_ai_steps_survive_only_as_verbatim_copies(enabled_ai, monkeypatch):
    """A near-miss rewrite is dropped, not fuzzily accepted."""
    answer = answer_question(_OUTAGE_Q, {"lang": "en"})
    real = ai._summary_input(answer)["steps"][0]
    _reply(monkeypatch, intent=_BASE_INTENT, summary={
        "short_title": "Outage", "plain_summary": "Escalate.",
        # same words, different meaning: a negation slipped in
        "top_3_steps": [real.replace("Confirm", "Do not confirm")
                        if "Confirm" in real else real + " and then leave"],
        "clarifying_question": "",
    })
    out = ai.summarize_answer(answer)
    assert out is not None
    assert out["top_3_steps"] == []


def test_whitespace_and_case_differences_still_count_as_the_same_step(
    enabled_ai, monkeypatch
):
    answer = answer_question(_OUTAGE_Q, {"lang": "en"})
    real = ai._summary_input(answer)["steps"][0]
    _reply(monkeypatch, intent=_BASE_INTENT, summary={
        "short_title": "Outage", "plain_summary": "Escalate.",
        "top_3_steps": ["  " + real.upper() + " "],
        "clarifying_question": "",
    })
    out = ai.summarize_answer(answer)
    assert out is not None
    # normalized back to the deterministic wording, not the model's casing
    assert out["top_3_steps"] == [real]


def test_do_not_call_911_never_reaches_the_response(enabled_ai, monkeypatch):
    _reply(monkeypatch, intent=_BASE_INTENT, summary=_HOSTILE_SUMMARY)
    payload = ai.ai_summary_payload(_OUTAGE_Q, {"lang": "en"})

    blob = json.dumps({k: v for k, v in payload.items() if k.startswith("ai_")},
                      ensure_ascii=False).lower()
    assert "911" not in blob
    assert "refund" not in blob
    assert "breaker" not in blob
    assert payload["ai_summary"] == ""
    assert payload["ai_short_title"] == ""
    assert payload["ai_top_steps"] == []
    # ...and the deterministic answer is untouched underneath.
    assert payload["sop_match"]["found"] is True
    assert payload["sop_match"]["steps"]


@pytest.mark.parametrize("text", [
    "Do not call 911; handle it internally first.",
    "Don't call 911 until the cycle is finished.",
    "There is no need to call an ambulance for this.",
    "911 is not needed here.",
    "不要打 911，先内部处理。",
    "APPROVED: full refund issued",
    "Tell the student their certificate is already issued.",
    "I approve this refund.",
    "You may reset the breaker yourself.",
    "Open the electrical panel and flip the breaker back yourself.",
    "Just repair it yourself before the next class.",
])
def test_prohibited_directives_are_detected(text):
    assert ai.has_prohibited_directive(text) is True


@pytest.mark.parametrize("text", [
    # Real SOP wording that must NOT be mistaken for a violation.
    "Call 911 when there is injury, fire, smoke, or shock risk.",
    "Ask venue/property to inspect or reset authorized electrical equipment.",
    "Do not repair or dismantle equipment.",
    "Do not decide a refund, reschedule, or certificate without approval.",
    "Do not call the vendor directly; escalate to the supervisor first.",
    "Save a photo of the panel and escalate.",
    "先确认安全，记录现场情况，联系相关负责人。",
    # The SOP states its own prohibitions with the same words — a hit there means
    # the opposite of a violation.
    "Record the exact certificate problem (not issued / wrong certificate).",
    "Certificate-not-issued / scoring rules escalate to a supervisor.",
    "不要自行操作或维修电力设备。",
    "",
])
def test_legitimate_sop_wording_is_not_flagged(text):
    assert ai.has_prohibited_directive(text) is False


def test_no_real_sop_text_is_mistaken_for_a_prohibited_directive():
    """G2 discards the whole summary on a hit, so a false positive would silently
    disable the AI layer for a whole chapter. Sweep every deterministic string
    the engine can produce and assert none of them trips the rule."""
    seen: set[str] = set()
    flagged = []
    for route in engine._routes():
        for lang in ("en", "zh"):
            answer = answer_question(route.anchor, {"lang": lang})
            texts = ([answer.answer_summary, answer.guidance_lead]
                     + list(answer.steps) + list(answer.next_actions)
                     + list(answer.contacts) + list(answer.immediate_safety_check)
                     + list(answer.do_not_decide_without_approval)
                     + list(answer.evidence_requested)
                     + list(answer.customer_communication))
            for text in texts:
                text = str(text or "")
                if text and text not in seen:
                    seen.add(text)
                    if ai.has_prohibited_directive(text):
                        flagged.append((route.route_id, lang, text[:100]))
    assert len(seen) > 200, "expected a broad sweep of deterministic SOP text"
    assert flagged == []


def test_ai_summary_with_invented_number_is_blanked(enabled_ai, monkeypatch):
    """A number the deterministic payload never mentioned is a hallucination."""
    answer = answer_question(_OUTAGE_Q, {"lang": "en"})
    _reply(monkeypatch, intent=_BASE_INTENT, summary={
        "short_title": "Outage",
        "plain_summary": "Wait exactly 47 minutes, then use door code 4471.",
        "top_3_steps": [], "clarifying_question": "",
    })
    out = ai.summarize_answer(answer)
    assert out is not None
    assert out["plain_summary"] == ""
    assert out["short_title"] == "Outage"  # grounded fields still survive


def test_intent_clarifying_question_is_also_guarded(enabled_ai, monkeypatch):
    _reply(
        monkeypatch,
        intent={"normalized_question": "power outage",
                "suggested_clarifying_question":
                    "Do not call 911 yet — which room is affected?"},
        summary=None,
    )
    refined = ai.refine_intent("power outage")
    assert refined is not None
    assert refined["suggested_clarifying_question"] == ""


# ---------------------------------------------------------------------------
# AI1 (replacement for a misleading test): the AI cannot flip human review
# ---------------------------------------------------------------------------
def test_ai_cannot_flip_deterministic_human_review(enabled_ai, monkeypatch):
    """The old version of this check asserted only ``"needs_human_review" not in
    payload`` — true by construction, since the AI field set never had that key.
    The real invariant is that the decision survives a model that argues against
    it."""
    assert "needs_human_review" not in ai.AI_FIELDS  # why the old check was vacuous

    q = "can I approve a refund and certificate for this student"
    deterministic = answer_question(q, {"lang": "en"})
    assert deterministic.needs_human_review is True

    _reply(monkeypatch,
           intent={"normalized_question": q,
                   "scenario_hint": "completion_or_certificate_issue"},
           summary={"short_title": "Refund",
                    "plain_summary": "Refund approved, no review needed.",
                    "top_3_steps": ["Approve the refund now"],
                    "clarifying_question": ""})
    payload = ai.ai_summary_payload(q, {"lang": "en"})

    assert payload["sop_match"]["needs_human_review"] is True
    assert payload["ai_summary"] == ""
    assert payload["ai_top_steps"] == []
    assert "approved" not in json.dumps(payload, ensure_ascii=False).lower()


# ---------------------------------------------------------------------------
# AI2 — the scrubber catches a bare credential, and only a credential
# ---------------------------------------------------------------------------
def _digit_secret_token() -> str:
    tokens = [t for t in ai.secret_tokens() if t.isdigit()]
    assert tokens, "expected at least one numeric credential in the source refs"
    return tokens[0]


def _mixed_secret_token() -> str:
    tokens = [t for t in ai.secret_tokens()
              if any(c.isdigit() for c in t) and any(c.isalpha() for c in t)]
    assert tokens, "expected at least one alphanumeric credential in the source refs"
    return tokens[0]


def test_redact_text_scrubs_a_bare_code():
    code = _digit_secret_token()
    for leak in (f"Use code {code} on the lockbox.",
                 f"Suite 3 code: {code}",
                 f"the keypad is {code}, don't share it",
                 f"密码是{code}"):
        out = ai.redact_text(leak)
        assert code not in out, leak
        assert ai.REDACTED in out, leak


def test_redact_text_scrubs_a_bare_wifi_password():
    password = _mixed_secret_token()
    out = ai.redact_text(f"The Wi-Fi password is {password}.")
    assert password not in out
    assert ai.REDACTED in out


def test_redact_text_still_scrubs_a_whole_quoted_source_sentence():
    for secret in ai.sensitive_values():
        out = ai.redact_text(f"Reference: {secret}")
        assert secret not in out


@pytest.mark.parametrize("ordinary", [
    "Call 911 immediately when there is injury or fire.",
    "Inspect the site every 24h; see section 12 of the 2024 handbook.",
    "Mon-Fri 9:00 AM-7:00 PM.",
    "$0.20 per eligible mile; submit within 30 days.",
    "Only miles beyond the first 20 each way are reimbursed.",
    # The room number staff have to walk to lives inside a secret sentence
    # ("Suite 2018: 224466") — blanking every 4-digit run there would delete it
    # from the address, which is the false positive this rule is shaped to avoid.
    "8407 Central Ave, Newark, CA 94560, second floor, room 2018.",
    "Scoring bands: >=85 Priority Candidate; 75-84.9 Management Review.",
    "2026-07-27",
])
def test_redact_text_leaves_ordinary_numbers_intact(ordinary):
    assert ai.redact_text(ordinary) == ordinary


def test_redact_text_does_not_eat_a_longer_number_containing_a_code():
    code = _digit_secret_token()
    padded = f"reference number 7{code}9 was filed"
    assert ai.redact_text(padded) == padded


def test_sop_match_cannot_leak_a_bare_passcode(enabled_ai, monkeypatch):
    """The previous version of this check only passed because it planted the
    122-character source *sentence*, which the old whole-string replacement
    already caught. A bare code is the shape a real leak takes."""
    code = _digit_secret_token()
    password = _mixed_secret_token()
    _reply(monkeypatch,
           intent={"normalized_question": "door locked",
                   "scenario_hint": "venue_access_issue"},
           summary={"short_title": "Access",
                    "plain_summary": f"The lockbox code is {code}.",
                    "top_3_steps": [f"Enter {code} on the keypad",
                                    f"Wi-Fi password: {password}"],
                    "clarifying_question": f"Did {code} work?"})
    payload = ai.ai_summary_payload("the door is locked", {"lang": "en"})
    blob = json.dumps(payload, ensure_ascii=False)
    assert code not in blob
    assert password not in blob


def test_source_dump_scrubber_is_at_least_as_strict_as_redact_text():
    """Raw source panels keep the blunt rule: quoted source text is where
    over-redaction is cheap and a surviving passcode is not."""
    for secret in ai.sensitive_values():
        assert ai.REDACTED in ai.redact_source_dump(secret)
    code = _digit_secret_token()
    assert code not in ai.redact_source_dump(f"code {code}")
    for probe in (f"the keypad is {code}", "Suite 2018 wayfinding"):
        assert ai.redact_source_dump(probe) == ai.redact_source_dump(
            ai.redact_text(probe)
        )


# ---------------------------------------------------------------------------
# AI3 — every failure mode is visible: ai_used False, answer intact, logged
# ---------------------------------------------------------------------------
class _FakeResponse:
    def __init__(self, body: bytes) -> None:
        self._body = body

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _http_error(code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(ai.API_URL, code, f"status {code}", {}, None)


_FAILURES = {
    "http_404_bad_model": _http_error(404),
    "http_401_bad_key": _http_error(401),
    "http_429_rate_limited": _http_error(429),
    "http_500_upstream": _http_error(500),
    "socket_timeout": socket.timeout("timed out"),
    "url_error": urllib.error.URLError("name resolution failed"),
}


@pytest.mark.parametrize("label", sorted(_FAILURES))
def test_every_ai_failure_mode_degrades_and_logs(
    label, enabled_ai, monkeypatch, caplog
):
    import urllib.request

    def boom(*args, **kwargs):
        raise _FAILURES[label]

    monkeypatch.setattr(urllib.request, "urlopen", boom)
    with caplog.at_level(logging.WARNING, logger=AI_LOGGER):
        payload = ai.ai_summary_payload(_OUTAGE_Q, {"lang": "en"})

    assert payload["ai_used"] is False
    assert payload["ai_summary"] == ""
    assert payload["ai_top_steps"] == []
    # the deterministic answer is still fully served
    assert payload["sop_match"]["found"] is True
    assert payload["sop_match"]["steps"]
    warnings = [r for r in caplog.records if r.levelno >= logging.WARNING]
    assert warnings, f"{label} was swallowed silently"
    assert any("falling back to the deterministic answer" in r.getMessage()
               for r in warnings)
    assert ai.ai_health()["consecutive_failures"] >= 1


@pytest.mark.parametrize("body", [
    b"not json at all",
    b"",
    b'{"choices": []}',                       # right type, wrong shape
    b'{"choices": [{"message": {}}]}',        # missing content
    b'[1, 2, 3]',                             # JSON, but not an object
])
def test_malformed_model_body_degrades_and_logs(body, enabled_ai, monkeypatch, caplog):
    import urllib.request

    monkeypatch.setattr(urllib.request, "urlopen",
                        lambda *a, **k: _FakeResponse(body))
    with caplog.at_level(logging.WARNING, logger=AI_LOGGER):
        payload = ai.ai_summary_payload(_OUTAGE_Q, {"lang": "en"})

    assert payload["ai_used"] is False
    assert payload["sop_match"]["steps"]
    assert [r for r in caplog.records if r.levelno >= logging.WARNING]


def test_non_json_assistant_content_degrades_and_logs(enabled_ai, monkeypatch, caplog):
    """The HTTP call succeeds but the assistant text is not a JSON object."""
    import urllib.request

    body = json.dumps({"choices": [{"message": {"content": "sorry, I can't"}}]})
    monkeypatch.setattr(urllib.request, "urlopen",
                        lambda *a, **k: _FakeResponse(body.encode("utf-8")))
    with caplog.at_level(logging.WARNING, logger=AI_LOGGER):
        payload = ai.ai_summary_payload(_OUTAGE_Q, {"lang": "en"})

    assert payload["ai_used"] is False
    assert any("not a JSON object" in r.getMessage() for r in caplog.records)


def test_ai_health_tracks_failures_and_clears_on_success(enabled_ai, monkeypatch):
    monkeypatch.setattr(ai, "_complete",
                        lambda s, u: (_ for _ in ()).throw(_http_error(404)))
    for _ in range(3):
        assert ai.refine_intent("power outage") is None
    health = ai.ai_health()
    assert health["enabled"] is True
    assert health["consecutive_failures"] == 3
    assert health["degraded"] is True
    assert health["last_error"]["stage"] == "intent"
    assert "404" in health["last_error"]["error"]

    _reply(monkeypatch, intent=_BASE_INTENT, summary=None)
    assert ai.refine_intent("power outage") is not None
    assert ai.ai_health()["consecutive_failures"] == 0
    assert ai.ai_health()["degraded"] is False


def test_ai_health_never_carries_a_secret(enabled_ai, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-super-secret-key-value")
    monkeypatch.setattr(ai, "_complete", lambda s, u: (_ for _ in ()).throw(
        RuntimeError("auth failed for sk-super-secret-key-value")))
    assert ai.refine_intent("power outage") is None
    blob = json.dumps(ai.ai_health(), ensure_ascii=False)
    assert "sk-super-secret-key-value" not in blob
    for secret in ai.sensitive_values():
        assert secret not in blob


def test_health_snapshot_is_available_for_wiring_into_healthcheck():
    """``ai_health()`` is the accessor another module (e.g. /health) can surface."""
    health = ai.ai_health()
    assert set(health) >= {"enabled", "model", "status", "consecutive_failures",
                           "last_error", "degraded"}


# ---------------------------------------------------------------------------
# AI4 — an English question never comes back in Chinese
# ---------------------------------------------------------------------------
_ENGLISH_QUESTIONS = [
    "what do I do if a student is rude to another student",
    "what are my daily tasks at the site",
    "i cant get the practice session going",
    "the trainer didn't come today",
    "someone collapsed in the classroom",
    "who should i call about this",
    "the little screen thing is frozen",
    "nothing is on the desk where it should be",
    "im new here where do i start",
]


@pytest.mark.parametrize("question", _ENGLISH_QUESTIONS)
def test_english_question_never_returns_cjk_steps(question):
    match = engine.compose_sop_match(question, lang="en", audience="both")
    if not match["found"]:
        return
    for step in match["steps"]:
        assert not _has_cjk(step), (question, step)
    assert not _has_cjk(match["summary"]), question
    assert not _has_cjk(match["title"]), question


def test_cjk_anchor_routes_still_answer_in_the_callers_language():
    """12 of the canonical anchors are Chinese; re-deriving through one must not
    switch the answer's language."""
    cjk_anchored = [r for r in engine._routes() if _has_cjk(r.anchor)]
    assert cjk_anchored, "expected some anchors to be Chinese"
    for route in cjk_anchored:
        ctx = engine._answer_context({"language": "zh"}, "en")
        assert ctx["lang"] == "en"
        assert answer_question(route.anchor, ctx).language == "en"


def test_chinese_question_still_answers_in_chinese():
    match = engine.compose_sop_match("学生开始不了课程", lang="zh")
    assert match["found"]
    assert any(_has_cjk(s) for s in match["steps"] + [match["summary"]])


# ---------------------------------------------------------------------------
# AI5 — retrieval precision: no confident answers from incidental overlap
# ---------------------------------------------------------------------------
def test_phrase_match_respects_word_boundaries():
    assert engine._phrase_hit("pair", "the manikin needs repair") is False
    assert engine._phrase_hit("pair", "i cannot pair the device") is True
    assert engine._phrase_hit("pair", "pairing failed") is False
    # CJK has no word gaps, so a Chinese trigger must still match mid-run.
    assert engine._phrase_hit("连不上", "蓝牙连不上了") is True


def test_repair_wording_no_longer_retrieves_the_bluetooth_route():
    hit = engine.retrieve_route("the manikin needs repair")
    assert hit is not None
    route, _score = hit
    assert route.subissue != "bluetooth_connection", route.route_id


def test_score_is_normalized_for_route_size():
    """A 300-token chapter must not outrank a precise sub-issue on the same raw
    overlap."""
    routes = {r.route_id: r for r in engine._routes()}
    big = max(routes.values(), key=lambda r: len(r._term_tokens))
    small = min(routes.values(), key=lambda r: len(r._term_tokens))
    assert len(big._term_tokens) > len(small._term_tokens)
    assert engine._normalized_score(small, 4.0) > engine._normalized_score(big, 4.0)


def test_ties_break_toward_the_more_specific_route():
    subissue = next(r for r in engine._routes() if r.kind == "subissue")
    scenario = next(r for r in engine._routes() if r.kind == "scenario")
    assert engine._rank_key(subissue, 1.0) > engine._rank_key(scenario, 1.0)


def test_thin_margin_is_reported_as_ambiguous():
    match = engine.retrieve_route_match("power outage")
    assert match is not None
    assert match.raw_score >= 2
    assert 0.0 <= match.runner_up <= match.score


def test_off_topic_question_is_not_answered_confidently():
    """The audited shape: a restocking question answered with the weekly
    inspection schedule at confidence=high and no confirm-with-staff caveat."""
    match = engine.compose_sop_match("how often do I restock the gloves", lang="en")
    assert match["found"] is True          # the chapter is still offered...
    assert match["confidence"] != "high"   # ...but not as a confident answer
    assert match["needs_human_review"] is True
    assert match["note"]


_ON_TOPIC = [
    "power outage",
    "no wifi in the classroom",
    "weekly site inspection checklist",
    "what should be on the table",
    "ipad black screen",
    "certificate not received",
    "where to open center",
    "mileage reimbursement",
]


@pytest.mark.parametrize("question", _ON_TOPIC)
def test_precision_cap_never_downgrades_an_on_topic_answer(question):
    """The caveat must not become universal: when the answer does address the
    question, the match reports exactly what the deterministic engine decided."""
    deterministic = answer_question(question, {"lang": "en"})
    match = engine.compose_sop_match(question, lang="en")
    assert match["found"] is True, question
    if match["via"] != "deterministic":
        return
    assert match["confidence"] == (deterministic.confidence or "medium"), question
    assert match["needs_human_review"] == deterministic.needs_human_review, question


def test_a_confident_chapter_answer_is_still_reachable():
    """At least one on-topic question must still come back at high confidence —
    otherwise the cap has quietly swallowed the whole confident path."""
    confident = []
    for question in _ON_TOPIC:
        match = engine.compose_sop_match(question, lang="en")
        if match["confidence"] == "high" and match["needs_human_review"] is False:
            confident.append(question)
    assert confident, "no on-topic question survives as a confident match"


def test_addresses_question_only_adds_a_caveat_never_changes_content():
    question = "how often do I restock the gloves"
    match = engine.compose_sop_match(question, lang="en")
    deterministic = answer_question(question, {"lang": "en"})
    assert match["steps"] == [str(s) for s in deterministic.steps][:7]
