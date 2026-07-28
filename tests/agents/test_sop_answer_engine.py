"""Tests for the deterministic SOP knowledge-base retrieval engine.

The engine bridges messy user wording to the closest source-backed SOP route
without inventing content and without any network call. These tests assert:
  * every canonical anchor still routes where the engine claims (no drift),
  * messy paraphrases that fall through the keyword classifier still resolve to a
    relevant, step-by-step SOP match flagged for staff confirmation,
  * genuinely unmatched text returns a safe "not found" result,
  * no real passcode ever appears in a match,
  * equipment issues carry a do-not-repair/dismantle caution,
  * staff-only routes are hidden from the student audience.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from app.agents.autocpr_site_manager import answer_question
from app.agents.autocpr_site_manager import sop_answer_engine as engine
from app.agents.autocpr_site_manager import ai_orchestrator as ai

PKG = Path(__file__).resolve().parents[2] / "app" / "agents" / "autocpr_site_manager"


def _secret_values():
    """Real internal secret values, pulled from the committed refs (never
    hardcoded) so the non-leak checks have something concrete to guard."""
    vals = set(ai.sensitive_values())
    refs = json.loads((PKG / "sop_operational_refs.json").read_text(encoding="utf-8"))
    for ref in refs.get("references", []):
        for item in ref.get("items", []):
            if (item.get("sensitivity") or "").lower() != "internal":
                continue
            for m in re.findall(r"[A-Za-z0-9]{4,}", str(item.get("value") or "")):
                if any(ch.isdigit() for ch in m):
                    vals.add(m)
    return {v for v in vals if len(v) >= 4}


SECRETS = _secret_values()


def _blob(match: dict) -> str:
    return json.dumps(match, ensure_ascii=False)


# ---- anchors stay honest ---------------------------------------------------
def test_subissue_anchors_route_to_their_subissue():
    for subissue, anchor in engine._SUBISSUE_ANCHORS.items():
        a = answer_question(anchor)
        assert a.scenario == "smart_manikin_troubleshooting", (anchor, a.scenario)
        assert a.smart_manikin_subissue == subissue, (anchor, a.smart_manikin_subissue)


def test_scenario_anchors_route_to_their_scenario():
    seen = set()
    for route in engine._routes():
        if route.kind != "scenario" or route.scenario in seen:
            continue
        seen.add(route.scenario)
        a = answer_question(route.anchor)
        assert a.scenario == route.scenario, (route.anchor, a.scenario)


def test_general_subissue_anchors_route_to_scenario_and_subtype():
    for subissue, scenario, anchor, _terms in engine._GENERAL_SUBISSUE_ANCHORS:
        a = answer_question(anchor)
        assert a.scenario == scenario, (anchor, a.scenario)
        assert a.issue_subtype == subissue, (anchor, a.issue_subtype)


def test_every_scenario_has_a_route():
    """Every SOP chapter (scenario with keywords) must be retrievable — no
    category may be left unwired."""
    routed = {r.scenario for r in engine._routes()}
    for scenario, keywords in engine._scenarios._RULES:
        if scenario == "unknown" or not keywords:
            continue
        assert scenario in routed, scenario


# ---- full chapter sweep: every SOP category answers realistic wording ------
# (query, accepted matched_issue values). A scenario's sub-issue counts as a
# correct — more specific — match for that chapter.
_CATEGORY_SWEEP = [
    # §11 safety
    ("someone got hurt in class", {"safety_or_emergency"}),
    ("smells like gas in the room", {"safety_or_emergency"}),
    ("有人晕倒了", {"safety_or_emergency"}),
    # §3 electricity
    ("power outage", {"electricity_outage"}),
    ("the lights went out in the room", {"electricity_outage"}),
    ("插座没电", {"electricity_outage"}),
    ("power came back then went out again still no power", {"electricity_outage", "fix_failed"}),
    # §4 internet
    ("no wifi in the classroom", {"internet_outage"}),
    ("everything went offline", {"internet_outage"}),
    ("上不去网", {"internet_outage"}),
    # §5 access
    ("door won't open", {"venue_access_issue", "passcode_needed", "code_failed"}),
    ("what is the door code", {"passcode_needed", "venue_access_issue"}),
    ("the keypad code didn't work", {"code_failed", "venue_access_issue"}),
    ("stuck outside the building", {"venue_access_issue", "passcode_needed"}),
    ("被锁在外面了", {"venue_access_issue", "passcode_needed"}),
    # student quick check
    ("what should students check before class", {"student_site_check"}),
    # §6 weekly inspection
    ("weekly site inspection checklist", {"smart_manikin_site_inspection"}),
    ("what should be on the table", {"smart_manikin_site_inspection"}),
    ("巡检要拍什么照片", {"smart_manikin_site_inspection"}),
    # §6 device sub-issues
    ("ipad black screen", {"ipad_pad_power_or_open"}),
    ("the little screen thing is frozen", {"ipad_pad_power_or_open"}),
    ("dummy won't link to the app", {"bluetooth_connection"}),
    ("蓝牙连不上", {"bluetooth_connection", "smart_manikin_troubleshooting"}),
    ("connected but training shows no data", {"training_no_data", "smart_manikin_troubleshooting"}),
    ("app restarted and lost progress", {"black_screen_app_restart", "smart_manikin_troubleshooting"}),
    ("browser is blocking the camera", {"camera_browser_permission", "smart_manikin_troubleshooting"}),
    ("timer reset back to 45 minutes", {"timer_logout_reset", "smart_manikin_troubleshooting"}),
    ("where do i send the completion photo", {"completion_photo", "smart_manikin_troubleshooting", "completion_or_certificate_issue"}),
    # §7 class cannot start
    ("students arrived but class cannot start", {"class_cannot_start"}),
    ("can't get the session going", {"class_cannot_start"}),
    ("开不了课", {"class_cannot_start"}),
    # §8 instructor
    ("instructor didn't show", {"instructor_no_show"}),
    ("the trainer never came", {"instructor_no_show"}),
    ("老师人呢", {"instructor_no_show"}),
    # §9 check-in
    ("student can't check in", {"student_checkin_issue", "not_on_roster"}),
    ("name not on the list", {"student_checkin_issue", "not_on_roster"}),
    ("student picked the wrong course", {"wrong_course", "student_checkin_issue"}),
    ("学生不在名单上", {"not_on_roster", "student_checkin_issue"}),
    # §10 completion / certificate
    ("certificate not received", {"certificate_issue", "completion_or_certificate_issue"}),
    ("the diploma never arrived", {"certificate_issue", "completion_or_certificate_issue"}),
    ("证书还没到", {"certificate_issue", "completion_or_certificate_issue"}),
    # §12 incident report
    ("how do i write an incident report", {"incident_report"}),
    ("need to write up what happened", {"incident_report"}),
    ("摄像头离线了要怎么记录", {"incident_report"}),
    # §13 escalation / refund
    ("customer wants money back", {"escalation_guidance"}),
    ("refund policy", {"escalation_guidance"}),
    ("who should i call about this", {"escalation_guidance"}),
    ("学员要退钱", {"escalation_guidance"}),
    # §14 post-incident review
    ("weekly review after the incident", {"improvement_optimization", "incident_report"}),
    # §15 site opening / expansion
    ("where to open center", {"site_opening_reference"}),
    ("best place to open a new center", {"site_opening_reference", "zip_site_evaluation"}),
    ("how do i pick a city for a new center", {"site_opening_reference", "zip_site_evaluation"}),
    ("开分店流程", {"site_opening_reference"}),
    ("new site assessment form", {"smart_manikin_new_site_assessment"}),
    ("need to scout a new site", {"smart_manikin_new_site_assessment", "site_opening_reference"}),
    ("is this zip good for a site", {"zip_site_evaluation", "site_opening_reference"}),
    ("aha bls or red cross", {"course_type_recommendation"}),
    ("which class should we offer here", {"course_type_recommendation"}),
    ("what does opportunity score mean", {"dashboard_metric_explanation"}),
    ("这个分数什么意思", {"dashboard_metric_explanation"}),
    ("mileage reimbursement", {"business_trip_process"}),
    ("can i get gas money for driving", {"business_trip_process"}),
    ("出差怎么报销", {"business_trip_process"}),
    ("what are my daily tasks at the site", {"site_operations_general", "smart_manikin_site_inspection"}),
    ("im new here where do i start", {"sop_training"}),
    ("新员工怎么入职", {"sop_training"}),
]


def test_all_chapter_categories_route_correctly():
    fails = []
    for q, accept in _CATEGORY_SWEEP:
        m = engine.compose_sop_match(q)
        ok = m["found"] and m["matched_issue"] in accept and (m["steps"] or m["summary"])
        if not ok:
            fails.append((q, m["found"], m["via"], m["matched_issue"]))
    assert not fails, fails


# ---- messy wording resolves to a relevant SOP match ------------------------
def test_messy_wording_finds_relevant_sop_match():
    cases = {
        "i cant get the practice session going": "class_cannot_start",
        "学生开始不了课程": "class_cannot_start",
        "nothing is on the desk where it should be": "smart_manikin_site_inspection",
        "the dummy wont link up to the app": "bluetooth_connection",
        # chapters that previously had no paraphrase vocabulary
        "the trainer didn't come today": "instructor_no_show",
        "who should i call about this": "escalation_guidance",
        "can i get gas money for driving to the site": "business_trip_process",
    }
    for q, expect in cases.items():
        m = engine.compose_sop_match(q)
        assert m["found"], q
        assert m["matched_issue"] == expect, (q, m["matched_issue"])
        assert len(m["steps"]) >= 3, q
        # Paraphrase matches are low-confidence and must ask for staff confirmation.
        assert m["confidence"] == "low", q
        assert m["needs_human_review"] is True, q
        assert m["note"], q


def test_collapsed_person_is_a_deterministic_safety_match_not_a_paraphrase_guess():
    """A collapsed person is a life-safety report, not a fuzzy paraphrase.

    The life-safety gate in ``scenarios.classify`` routes it outright,
    so it is deliberately excluded from the low-confidence paraphrase sweep above:
    a person on the floor must not be answered with a hedged "possible match".
    """
    m = engine.compose_sop_match("someone collapsed in the classroom")
    assert m["found"]
    assert m["matched_issue"] == "safety_or_emergency"
    assert len(m["steps"]) >= 3
    # Stronger than the paraphrase cases: routed deterministically, still reviewed.
    assert m["confidence"] != "low"
    assert m["needs_human_review"] is True


def test_ipad_paraphrase_returns_power_steps():
    m = engine.compose_sop_match("the tablet screen is totally dark and nothing happens")
    assert m["found"]
    blob = " ".join(m["steps"]).lower()
    assert "charg" in blob or "power" in blob
    assert "unplug the tablet charging cable" not in blob


def test_sop_match_keeps_source_chunks_accessible_but_not_as_main_steps():
    m = engine.compose_sop_match("ipad no battery")
    assert m["found"]
    assert m["evidence_requested"]
    assert "raw_retrieved_chunks" in m
    main = " ".join(m["steps"]).lower()
    raw = " ".join(chunk.get("value", "") for chunk in m["raw_retrieved_chunks"]).lower()
    assert "unplug the tablet charging cable" not in main
    # Source-recorded context can still be inspected in the collapsed details.
    assert "source records no ipad battery" in raw or "unplug the tablet charging cable" in raw


def test_unmatched_text_is_not_found_safely():
    m = engine.compose_sop_match("zzxqq gibberish nonsense 12093 wharrgarbl")
    assert m["found"] is False
    assert m["steps"] == []
    assert m["needs_human_review"] is True
    assert m["note"]


def test_reference_chapters_resolve_instead_of_not_found():
    # Chapters whose guidance has no step list (onboarding / site opening /
    # dashboard / course type) must still resolve with their lead + next
    # actions — never "could not find this in the SOP".
    cases = {
        "im new here where do i start": "sop_training",
        "thinking about opening another location": "site_opening_reference",
        "which class should we offer here": "course_type_recommendation",
    }
    for q, expect in cases.items():
        m = engine.compose_sop_match(q)
        assert m["found"], q
        assert m["matched_issue"] == expect, (q, m["matched_issue"])
        assert m["summary"], q
        assert m["steps"], q


def test_general_subtype_hint_is_honored():
    # A validated AI subtype hint for a general (non-Smart-Manikin) sub-issue
    # must route to that focused SOP block instead of being dropped.
    m = engine.compose_sop_match(
        "student says this is not the class they signed up for",
        subtype_hint="wrong_course",
    )
    assert m["found"]
    assert m["via"] == "ai_hint"
    assert m["matched_issue"] == "wrong_course"
    assert m["steps"]
    assert m["needs_human_review"] is True


def test_fix_failed_hint_disambiguates_by_scenario_hint():
    m = engine.compose_sop_match(
        "we tried everything and it is still not back",
        scenario_hint="internet_outage",
        subtype_hint="fix_failed",
    )
    assert m["found"]
    assert m["via"] == "ai_hint"
    assert m["matched_issue"] == "fix_failed"
    blob = _blob(m).lower()
    assert "internet" in blob or "network" in blob or "wi-fi" in blob


def test_strong_query_passes_through_deterministically():
    m = engine.compose_sop_match("power outage")
    assert m["found"]
    assert m["via"] == "deterministic"
    assert m["matched_issue"] == "electricity_outage"


# ---- guardrails ------------------------------------------------------------
def test_match_never_leaks_a_passcode():
    assert SECRETS, "expected at least one internal secret to guard against"
    for q in ("the door is locked and I cannot get in", "door code", "wifi password",
              "the little screen thing is frozen", "camera seems off"):
        blob = _blob(engine.compose_sop_match(q, staff_access_token=None))
        for secret in SECRETS:
            assert secret not in blob, (q, secret)


def test_equipment_issue_carries_do_not_repair():
    m = engine.compose_sop_match("ipad no battery")
    dont = " ".join(m["do_not"]).lower()
    assert "repair" in dont or "dismantle" in dont or "reset" in dont


def test_reference_image_carries_reference_only_caution():
    # Any surfaced image must carry the reference-only / do-not-repair caution.
    for q in ("平板没电", "the tablet screen is dark"):
        m = engine.compose_sop_match(q)
        for img in m.get("image_references", []):
            assert "caution" in img and img["caution"], q
            low = img["caution"].lower()
            assert "reference only" in low or "参考" in img["caution"]


def test_student_audience_hides_staff_only_inspection_route():
    # The staff Full Site Inspection workflow is staff-only; a student asking a
    # table question must not be routed into it by retrieval.
    hit = engine.retrieve_route("what should be on the table", audience="student")
    if hit is not None:
        route, _ = hit
        assert route.audience != "staff"
    # And no secret leaks for a student-context match.
    m = engine.compose_sop_match("what should be on the table", audience="student")
    blob = _blob(m)
    for secret in SECRETS:
        assert secret not in blob


# ---- weakness heuristic ----------------------------------------------------
def test_sop_assist_recommended_flags_weak_answers_only():
    assert engine.sop_assist_recommended(answer_question("camera seems off")) is True
    assert engine.sop_assist_recommended(answer_question("power outage")) is False


# ---- ICPIS master SOP wiring ------------------------------------------------
def test_icpis_quick_index_phrases_resolve_to_their_route():
    """Every §19 quick-index phrase (except the deliberately unmapped access /
    readiness rows) must resolve to its mapped route via the KB engine."""
    from app.agents.autocpr_site_manager.icpis_sop import section as icpis_section

    rows = icpis_section("troubleshooting_index") or []
    assert rows, "expected the ICPIS troubleshooting index to be present"
    checked = 0
    for row in rows:
        target = engine._ICPIS_ROUTE_TO_ENGINE.get(str(row.get("route") or ""))
        if not target:
            continue
        kind, key = target
        m = engine.compose_sop_match(str(row["user_says"]))
        assert m["found"], row["user_says"]
        # The matched issue must be the mapped route itself, or a more specific
        # sub-issue of the mapped scenario. The doc groups "no training data"
        # under its §9 Bluetooth section; our dedicated training_no_data route
        # is the same section's documented fix, so it counts as a match.
        acceptable = {key}
        if key == "bluetooth_connection":
            acceptable.add("training_no_data")
        if key == "smart_manikin_site_inspection":
            # Damaged-equipment wording ("manikin broken") may route to the
            # device flow — same do-not-repair + photograph + escalate handling
            # from the same master SOP, so it is a correct resolution.
            acceptable.add("smart_manikin_troubleshooting")
        a = answer_question(str(row["user_says"]))
        got = {m["matched_issue"], a.scenario, a.smart_manikin_subissue, a.issue_subtype}
        assert acceptable & got, (row["user_says"], key, m["matched_issue"], a.scenario)
        checked += 1
    assert checked >= 15, f"only {checked} quick-index rows were verified"


def test_escalation_matrix_reference_surfaces_for_escalation_queries():
    a = answer_question("when do i escalate to a supervisor")
    assert a.scenario == "escalation_guidance"
    ids = [getattr(r, "id", "") for r in a.operational_references]
    assert "escalation_matrix_reference" in ids, ids
    matrix = next(r for r in a.operational_references if r.id == "escalation_matrix_reference")
    labels = [item.label for item in matrix.items]
    assert any("Refund" in l for l in labels), labels
