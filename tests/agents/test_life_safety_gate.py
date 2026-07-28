"""Life-safety routing guarantees for the site-operations agent.

This company trains people to respond to cardiac arrest. If a site representative
types "a student collapsed and is not breathing" into the assistant, the one
thing it must never do is shrug. Before the gate in ``scenarios.is_medical_emergency``
existed, that exact sentence classified as ``unknown``: severity "low", zero
steps, and the string "911" nowhere in the response.

These tests are intentionally blunt and behavioural — they assert on the answer a
human would actually read, not on internal routing details, so they keep holding
if the guidance blocks are rewritten.
"""
from __future__ import annotations

import pytest

from app.agents.autocpr_site_manager import answer_question
from app.agents.autocpr_site_manager.scenarios import classify, is_medical_emergency

# Wording real staff use under stress: fragments, no punctuation, both languages.
EMERGENCY_QUESTIONS = [
    # breathing / circulation
    "A student collapsed and is not breathing",
    "A student stopped breathing",
    "student cannot breathe",
    "the student has no pulse",
    # cardiac / neuro
    "Student had a heart attack in class",
    "Student having a cardiac arrest right now",
    "student had a stroke",
    "student is having a seizure",
    "a student is complaining of chest pain",
    # responsiveness / trauma
    "student is unresponsive",
    "student fell and hit their head",
    "student broke their arm",
    "someone needs medical help",
    # airway / allergy
    "student is choking",
    "student is having an allergic reaction",
    # atmosphere / summoning help
    "I smell gas in the building",
    "there is a burning smell in the room",
    "call an ambulance",
    # Chinese
    "学员心脏骤停了",
    "学员不省人事",
    "学员呼吸停止了",
    "学员噎住了",
    "需要叫救护车",
    "学员中风了",
    "有人抽搐",
    "闻到烟味了",
    "学员骨折了",
    "有人晕过去了",
]

# Ordinary operational questions that must NOT be escalated to an emergency.
# "the iPad died" is the trap: device-battery wording that reads like a casualty.
NON_EMERGENCY_QUESTIONS = [
    "the ipad died",
    "iPad 没电了",
    "the tablet is dead",
    "power is out at the site",
    "门打不开",
    "the wifi is down",
    "student not on roster",
    "the manikin needs repair",
    "how do I submit mileage",
    "what order do I inspect the site in",
]


@pytest.mark.parametrize("question", EMERGENCY_QUESTIONS)
def test_emergency_wording_routes_to_safety(question):
    assert is_medical_emergency(question) is True, question
    assert classify(question) == "safety_or_emergency", question


@pytest.mark.parametrize("question", EMERGENCY_QUESTIONS)
def test_emergency_answer_is_critical_and_actionable(question):
    """The four properties that matter to a person standing over a casualty."""
    answer = answer_question(question)
    assert answer.severity == "critical", question
    assert answer.needs_human_review is True, question
    assert answer.immediate_safety_check, question
    assert answer.steps, question
    # The single most important string in the whole application.
    assert "911" in answer.answer, question


@pytest.mark.parametrize("question", NON_EMERGENCY_QUESTIONS)
def test_ordinary_operations_are_not_escalated(question):
    assert is_medical_emergency(question) is False, question
    assert classify(question) != "safety_or_emergency", question


def test_emergency_outranks_a_co_occurring_operational_keyword():
    """A cardiac arrest during a power cut is still a cardiac arrest.

    The keyword rules are first-match-wins and ordered, so without the gate the
    outage/access vocabulary in these sentences would claim them.
    """
    compound = [
        "the power is out and a student collapsed and is not breathing",
        "door code is not working and someone is choking outside",
        "wifi is down, student having a seizure, what do I do",
        "停电了，学员心脏骤停",
    ]
    for question in compound:
        answer = answer_question(question)
        assert answer.scenario == "safety_or_emergency", question
        assert answer.severity == "critical", question
        assert "911" in answer.answer, question


def test_emergency_gate_is_language_symmetric():
    """The same emergency must not be critical in English and ignored in Chinese."""
    pairs = [
        ("a student stopped breathing", "学员呼吸停止了"),
        ("student is choking", "学员噎住了"),
        ("call an ambulance", "需要叫救护车"),
    ]
    for en, zh in pairs:
        en_answer = answer_question(en)
        zh_answer = answer_question(zh)
        assert en_answer.scenario == zh_answer.scenario == "safety_or_emergency"
        assert en_answer.severity == zh_answer.severity == "critical"
        assert en_answer.immediate_safety_check and zh_answer.immediate_safety_check


# ---- keyword reachability invariant -----------------------------------------
def test_every_declared_keyword_reaches_its_own_scenario():
    """No rule may declare a keyword that another rule silently steals.

    Matching is ordered and substring-based, so adding a broad keyword to an
    early rule can make a later rule's keyword unreachable — the guidance still
    exists in the data but no question can ever route to it. Two real cases were
    found this way: "camera blocked" was captured by the venue-access rule
    (``lock`` is inside ``blocked``) and "摄像头掉线" by the device rule.

    Feeding each declared keyword back through ``classify`` is the cheapest
    possible guard, and it locks rule precedence against future keyword edits.
    """
    from app.agents.autocpr_site_manager.scenarios import _RULES

    shadowed = [
        (keyword, owner, classify(keyword))
        for owner, keywords in _RULES
        for keyword in keywords
        if classify(keyword) != owner
    ]
    assert not shadowed, shadowed
