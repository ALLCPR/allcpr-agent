"""SOP knowledge-base retrieval + answer composition ("AI 整理后的 SOP 智能知识库").

Purpose
-------
Users describe a problem in their own messy wording ("the little screen thing is
frozen", "桌上少东西", "camera seems off"). The deterministic keyword classifier
in :mod:`scenarios` only routes exact vocabulary, so paraphrases fall through to
``unknown`` and the user gets no step-by-step help. This module bridges that gap.

How it stays SOP-backed (never invents content)
-----------------------------------------------
It does NOT write new steps. It maps a messy question to the closest existing
SOP *route* (a scenario, a Smart Manikin sub-issue, or a general scenario
sub-issue such as passcode/wrong-course/certificate) and then re-uses the
deterministic :func:`agent.answer_question` engine — via a canonical anchor
phrase that is guaranteed (and unit-tested) to route to that scenario/sub-issue —
to produce the real source-backed answer. Because the answer comes straight back
through ``answer_question``, every guardrail is inherited unchanged: passcodes are
redacted unless a valid staff token is present, source-status is preserved, and
"do not repair/dismantle" cautions stay attached.

Two matching layers, always degrading safely
--------------------------------------------
1. **Lexical** (always on, no API): BM25-style token/phrase overlap against each
   route's known trigger vocabulary. Catches paraphrases that still share words.
2. **AI intent hint** (optional): when the OpenAI intent layer is enabled it
   returns a *validated* ``scenario_hint`` / ``subtype_hint``; those sharpen the
   match for pure semantic paraphrases ("dummy" → manikin). Passed in by the
   caller; this module never calls the network itself.

If neither layer finds a confident match the result is ``found: False`` with a
"could not find this in the SOP — contact staff" note. Low-confidence matches are
flagged ``needs_human_review`` so the UI can say "possible match, confirm with
staff" rather than presenting a guess as authoritative.
"""
from __future__ import annotations

import math
import re
from typing import Any, Dict, List, NamedTuple, Optional, Tuple

from . import scenario_subissues as _gsub
from . import scenarios as _scenarios
from . import smart_manikin_subissues as _sub
from .icpis_sop import section as _icpis_section
from .retriever import tokenize
from .schemas import AgentAnswer

# ---------------------------------------------------------------------------
# Canonical anchor phrases. Each is a phrase that the deterministic classifier
# already routes to the intended scenario / sub-issue. A route is only useful if
# we can re-derive its real SOP answer, and the cleanest way to do that without
# duplicating agent.py is to feed a known-good phrase back through
# ``answer_question``. ``test_sop_answer_engine`` asserts every anchor still
# routes where we claim, so drift is caught.
# ---------------------------------------------------------------------------
_SUBISSUE_ANCHORS: Dict[str, str] = {
    _sub.IPAD_PAD_POWER_OR_OPEN: "ipad black screen",
    _sub.BLUETOOTH_CONNECTION: "bluetooth won't connect",
    _sub.TRAINING_NO_DATA: "training no data",
    _sub.BLACK_SCREEN_APP_RESTART: "app restart lost progress",
    _sub.CAMERA_BROWSER_PERMISSION: "camera permission denied",
    _sub.TIMER_LOGOUT_RESET: "timer reset",
    _sub.COMPLETION_PHOTO: "completion photo",
    _sub.WRONG_ROOM_FLOOR: "manikin room/floor issue",
}

# General (non-Smart-Manikin) scenario sub-issues, wired the same way:
# (subissue, scenario, canonical anchor, trigger vocabulary). The anchor must
# both classify to the scenario AND resolve to the sub-issue via
# ``scenario_subissues.detect_subissue`` so the focused SOP block is re-derived,
# not the generic scenario bucket. Term tuples are reused from the detector so
# the retrieval vocabulary can never drift from what actually routes.
# ``fix_failed`` appears twice on purpose — it exists for both outage scenarios.
_GENERAL_SUBISSUE_ANCHORS: Tuple[Tuple[str, str, str, Tuple[str, ...]], ...] = (
    (_gsub.PASSCODE_NEEDED, "venue_access_issue",
     "what is the door code", _gsub._PASSCODE_TERMS),
    (_gsub.CODE_FAILED, "venue_access_issue",
     "the door code did not work", _gsub._CODE_FAILED_TERMS),
    (_gsub.WRONG_ROOM_FLOOR, "venue_access_issue",
     "wrong floor", _gsub._WRONG_ROOM_TERMS),
    (_gsub.WRONG_COURSE, "student_checkin_issue",
     "student chose wrong course", _gsub._WRONG_COURSE_TERMS),
    (_gsub.NOT_ON_ROSTER, "student_checkin_issue",
     "student not on the roster", _gsub._NOT_ON_ROSTER_TERMS),
    (_gsub.CERTIFICATE_ISSUE, "completion_or_certificate_issue",
     "certificate not received", _gsub._CERTIFICATE_TERMS),
    # fix_failed keeps narrow, scenario-specific vocabulary on purpose: the
    # detector's generic markers ("didn't work", "tried but") would let these
    # routes steal unrelated still-broken queries during lexical retrieval.
    (_gsub.FIX_FAILED, "electricity_outage", "still no power",
     ("still no power", "still no electricity", "power still out",
      "power not back", "还是没电", "电还是没")),
    (_gsub.FIX_FAILED, "internet_outage", "still no internet",
     ("still no internet", "still no wifi", "still no wi-fi",
      "still no network", "internet not back", "还是没网", "网还是")),
)

# Extra plain-language vocabulary the source term lists do not spell out, so a
# lexical match can still fire on common paraphrases. These are HINT terms only —
# they never add SOP content, they just help pick an existing route.
_EXTRA_ROUTE_TERMS: Dict[str, Tuple[str, ...]] = {
    _sub.BLUETOOTH_CONNECTION: (
        "dummy won't link", "won't link", "wont link", "link up", "not linking",
        "pair", "pairing", "won't pair", "connect to app", "connect to the app",
        "device won't connect", "设备连不上", "连不上手机", "连接不上",
    ),
    _sub.IPAD_PAD_POWER_OR_OPEN: (
        "apple logo", "stuck on logo", "frozen screen", "screen frozen",
        "little screen", "screen thing", "won't respond", "unresponsive",
        "屏幕卡住", "卡在", "死机",
    ),
    "class_cannot_start": (
        "can't start class", "cannot start class", "can't start the class",
        "cannot start the practice", "can't get the session going",
        "practice session", "start the session", "student can't start",
        "student cannot start", "学生开始不了", "开始不了课程", "开不了课",
    ),
    "smart_manikin_site_inspection": (
        "what should be on the table", "what's on the desk", "on the desk",
        "on the table", "missing from the table", "table missing",
        "nothing on the desk", "desk missing", "桌上少东西", "桌上应该有什么",
        "少东西", "缺东西", "table looks wrong", "desk looks wrong",
        "equipment placement", "bvm missing", "breathing bag missing",
        "breathing bag thing missing", "i don't see the breathing bag",
        "pocket mask missing",
    ),
    "smart_manikin_troubleshooting": (
        "camera", "camera off", "camera not working", "camera broken",
        "webcam", "摄像头", "摄像头坏", "摄像头不工作",
    ),
    # --- chapter-coverage vocabulary: every SOP chapter below gets paraphrase
    # terms so a reworded question still lands on its route lexically, without
    # needing the AI intent pass. HINT terms only — they pick an existing route.
    "electricity_outage": (
        "lights went out", "lights are out", "lights are off", "lights off",
        "no lights", "room went dark", "went dark", "electricity gone",
        "灯全灭了", "灯不亮", "灯灭了", "屋里黑了",
    ),
    "internet_outage": (
        "no connection", "connection down", "connection dropped", "went offline",
        "internet offline", "wifi offline", "no signal", "web down",
        "network gone", "没信号", "断线", "上不去网",
    ),
    "venue_access_issue": (
        "stuck outside", "waiting outside", "standing outside", "locked outside",
        "can't get inside", "cant get inside", "nobody can get in",
        "被锁在外面", "锁在外面", "进不了门", "门口进不去",
    ),
    "instructor_no_show": (
        "teacher missing", "teacher is missing", "instructor missing",
        "no one is teaching", "nobody is teaching", "no one to teach",
        "teacher never came", "instructor never came", "trainer didn't come",
        "trainer did not come", "trainer not here", "trainer is late",
        "where is the teacher", "where's the teacher",
        "老师人呢", "老师失联", "找不到老师", "教练人呢", "老师怎么还没来",
    ),
    "student_checkin_issue": (
        "can't sign in", "cant sign in", "sign in not working",
        "sign-in not working", "student list", "list of students",
        "check them in", "checking students in",
        "签到有问题", "学生列表", "无法签到", "打不了卡",
    ),
    "completion_or_certificate_issue": (
        "diploma", "cert didn't arrive", "cert did not arrive",
        "certificate hasn't arrived", "waiting for the certificate",
        "waiting for certificate", "completion card", "card not issued",
        "证书还没到", "还没收到证", "结业证", "合格证",
    ),
    "safety_or_emergency": (
        "someone collapsed", "person collapsed", "collapsed", "accident",
        "ambulance", "call an ambulance", "smells like gas", "gas smell",
        "smoke smell", "smell smoke", "有人晕倒", "出事故", "叫救护车",
        "救护车", "闻到煤气", "闻到烟味",
    ),
    "incident_report": (
        "document what happened", "write up what happened", "write-up",
        "file a report", "how do i report", "how to report", "paper trail",
        "记录发生了什么", "怎么写事件", "留档", "备案",
    ),
    "escalation_guidance": (
        "who do i call", "who should i call", "who do i contact",
        "who should i contact", "who to call", "which person to contact",
        "报给谁", "该找谁", "问谁", "汇报给谁", "找哪个负责人",
    ),
    "business_trip_process": (
        "gas money", "hotel", "hotel booking", "book a hotel", "flight",
        "airfare", "travel costs", "travel cost", "per diem", "reimburse",
        "reimbursement", "expense report", "出差住宿", "油费", "机票",
        "住宿报销", "报销单",
    ),
    "site_opening_reference": (
        "new branch", "open a branch", "another location", "second location",
        "expand to a new", "开分店", "开分点", "扩张新点",
    ),
    "smart_manikin_new_site_assessment": (
        "evaluate a new location", "scout a location", "scout a new site",
        "check out a new site", "assess a location", "location assessment",
        "考察新场地", "评估新地点",
    ),
    "student_site_check": (
        "students check", "student check", "quick check before class",
        "quick pre-class check", "学生检查", "课前快速检查",
    ),
    "dashboard_metric_explanation": (
        "what does this number mean", "what do these numbers mean",
        "score meaning", "报表", "数据看板", "分数什么意思",
    ),
    "site_operations_general": (
        "daily tasks", "day to day", "day-to-day", "routine tasks",
        "my responsibilities", "what do i do", "日常工作", "日常职责",
    ),
    "sop_training": (
        "how does this work", "new here", "i'm new", "im new", "just started",
        "first day", "training manual", "handbook", "guide me",
        "新员工", "第一天上班", "入职",
    ),
    "course_type_recommendation": (
        "which class should", "what class should", "recommend a course",
        "which certification", "开什么课", "推荐什么课",
    ),
}


# Function words carry no routing signal; counting them in token overlap lets a
# route whose terms happen to contain "how do i" outscore the truly relevant
# route. Filtered from BOTH the route term tokens and the query tokens.
_STOPWORDS = frozenset((
    "a", "an", "the", "i", "im", "is", "are", "was", "be", "been", "it", "its",
    "do", "does", "did", "how", "what", "whats", "when", "where", "which", "who",
    "why", "to", "of", "in", "on", "at", "for", "and", "or", "my", "we", "our",
    "you", "your", "me", "us", "this", "that", "these", "there", "with", "about",
    "should", "would", "could", "can", "cant", "will", "wont", "not", "no",
    "s", "t", "dont", "didnt", "doesnt", "isnt", "have", "has", "had", "get",
    "got", "if", "then", "than", "so", "up", "out", "into", "from", "by",
))


_NON_ALNUM_RE = re.compile(r"[^0-9a-z一-鿿]+")


def _signal_tokens(text: str) -> set[str]:
    return {t for t in tokenize(text) if t not in _STOPWORDS}


# ICPIS SOP §19 "Quick Troubleshooting Index" wiring: the master document's own
# user_says → route table feeds the retrieval vocabulary, so the phrases staff
# were trained on always resolve, and future edits to the structured JSON flow
# in automatically. Maps the ICPIS route slug to an engine route.
# Deliberately unmapped: "staff_only_access_logic" rows (passcode/Wi-Fi-password
# queries are special-cased by the classifier and staff-gated) and
# "student_quick_class_readiness" (its one phrase, "student can't start", is
# already class_cannot_start vocabulary and must not be pulled elsewhere).
_ICPIS_ROUTE_TO_ENGINE: Dict[str, Tuple[str, str]] = {
    "tablet_power": ("subissue", _sub.IPAD_PAD_POWER_OR_OPEN),
    "black_screen_app_load": ("subissue", _sub.BLACK_SCREEN_APP_RESTART),
    "bluetooth_connection": ("subissue", _sub.BLUETOOTH_CONNECTION),
    "camera_browser_permission": ("subissue", _sub.CAMERA_BROWSER_PERMISSION),
    "timer_logout_reset": ("subissue", _sub.TIMER_LOGOUT_RESET),
    "wifi_internet": ("scenario", "internet_outage"),
    "facility_power": ("scenario", "electricity_outage"),
    "access_issue": ("scenario", "venue_access_issue"),
    "table_station_setup": ("scenario", "smart_manikin_site_inspection"),
    "missing_supplies_dirty_damaged": ("scenario", "smart_manikin_site_inspection"),
}


def _icpis_index_terms() -> Dict[Tuple[str, str], Tuple[str, ...]]:
    """user_says phrases from the ICPIS quick index, keyed by engine route."""
    grouped: Dict[Tuple[str, str], List[str]] = {}
    for row in (_icpis_section("troubleshooting_index") or []):
        if not isinstance(row, dict):
            continue
        phrase = str(row.get("user_says") or "").strip().lower()
        target = _ICPIS_ROUTE_TO_ENGINE.get(str(row.get("route") or ""))
        if phrase and target:
            grouped.setdefault(target, []).append(phrase)
    return {key: tuple(phrases) for key, phrases in grouped.items()}


class _Route:
    """One retrievable SOP route: a scenario or a Smart Manikin sub-issue."""

    __slots__ = ("route_id", "kind", "scenario", "subissue", "anchor", "terms",
                 "audience", "_term_tokens")

    def __init__(self, route_id: str, kind: str, scenario: str, subissue: str,
                 anchor: str, terms: Tuple[str, ...], audience: str) -> None:
        self.route_id = route_id
        self.kind = kind
        self.scenario = scenario
        self.subissue = subissue
        self.anchor = anchor
        self.terms = terms
        self.audience = audience
        toks: set[str] = set()
        for t in terms:
            toks.update(_signal_tokens(t))
        self._term_tokens = toks


# Scenarios that are staff-only (their SOP workflow assumes a staff/site rep).
_STAFF_ONLY_SCENARIOS = {"smart_manikin_site_inspection"}


def _build_routes() -> List[_Route]:
    routes: List[_Route] = []
    icpis_terms = _icpis_index_terms()

    # Sub-issue routes (Smart Manikin device problems) — most specific, first.
    for subissue, terms in _sub._PATTERNS:
        anchor = _SUBISSUE_ANCHORS.get(subissue)
        if not anchor:
            continue
        extra = _EXTRA_ROUTE_TERMS.get(subissue, ()) + icpis_terms.get(("subissue", subissue), ())
        routes.append(_Route(
            route_id=f"subissue:{subissue}",
            kind="subissue",
            scenario="smart_manikin_troubleshooting",
            subissue=subissue,
            anchor=anchor,
            terms=tuple(terms) + extra,
            audience="both",
        ))

    # General scenario sub-issue routes (access/check-in/completion/outage) —
    # still more specific than their parent scenario, so they come next.
    for subissue, scenario, anchor, terms in _GENERAL_SUBISSUE_ANCHORS:
        audience = "staff" if scenario in _STAFF_ONLY_SCENARIOS else "both"
        routes.append(_Route(
            route_id=f"subissue:{scenario}:{subissue}",
            kind="subissue",
            scenario=scenario,
            subissue=subissue,
            anchor=anchor,
            terms=tuple(terms),
            audience=audience,
        ))

    # Scenario routes — anchor is a keyword that classifies to the scenario.
    for scenario, keywords in _scenarios._RULES:
        if scenario == "unknown" or not keywords:
            continue
        anchor = keywords[0]
        extra = _EXTRA_ROUTE_TERMS.get(scenario, ()) + icpis_terms.get(("scenario", scenario), ())
        audience = "staff" if scenario in _STAFF_ONLY_SCENARIOS else "both"
        routes.append(_Route(
            route_id=f"scenario:{scenario}",
            kind="scenario",
            scenario=scenario,
            subissue="",
            anchor=anchor,
            terms=tuple(keywords) + extra,
            audience=audience,
        ))
    return routes


_ROUTES: Optional[List[_Route]] = None


def _routes() -> List[_Route]:
    global _ROUTES
    if _ROUTES is None:
        _ROUTES = _build_routes()
    return _ROUTES


def _phrase_hit(term: str, low: str) -> bool:
    """Whether ``term`` occurs in the lowercased query as a whole word.

    A plain substring test makes "pair" fire inside "repair", which is enough to
    pull "the manikin needs repair" into the Bluetooth route. Boundaries are only
    enforced on the ASCII side of the term: CJK is written without word gaps, so
    a Chinese trigger must still match mid-run.
    """
    n = len(term)
    if n < 3:
        return False
    head_word = term[0].isascii() and term[0].isalnum()
    tail_word = term[-1].isascii() and term[-1].isalnum()
    start = 0
    while True:
        i = low.find(term, start)
        if i < 0:
            return False
        before = low[i - 1] if i > 0 else ""
        after = low[i + n] if i + n < len(low) else ""
        ok_before = not (head_word and before.isascii() and before.isalnum())
        ok_after = not (tail_word and after.isascii() and after.isalnum())
        if ok_before and ok_after:
            return True
        start = i + 1


def _score(route: _Route, query: str, q_tokens: set[str]) -> float:
    """Raw lexical relevance of ``route`` to the query.

    Token overlap gives a base signal; a whole trigger phrase appearing verbatim
    in the query is a much stronger signal, so it is weighted heavily.
    """
    overlap = len(q_tokens & route._term_tokens)
    phrase = 0
    low = query.lower()
    for t in route.terms:
        if _phrase_hit(t.lower(), low):
            phrase += 4
    return overlap + phrase


def _normalized_score(route: _Route, raw: float) -> float:
    """``raw`` corrected for route size.

    Routes carry wildly different vocabularies (the site-inspection chapter has
    313 signal tokens; a sub-issue route has 12). Without normalization the big
    chapter wins on incidental overlap alone, so a precise sub-issue can never
    outrank it. The damping is deliberately gentle — a log, not a division — so a
    broad chapter can still win when it genuinely matches best.
    """
    return raw / (1.0 + math.log10(max(1, len(route._term_tokens))))


class RouteMatch(NamedTuple):
    """Best route for a query plus the evidence for how safe that pick is."""

    route: _Route
    score: float          # size-normalized score of the winner
    raw_score: float      # unnormalized score (the match/no-match gate)
    runner_up: float      # normalized score of the best rival route
    ambiguous: bool       # True when the win was too thin to trust


# Below this relative gap between winner and runner-up the pick is a coin flip,
# so the answer must be presented as "possible match, confirm with staff".
_THIN_MARGIN = 0.15


def _rank_key(route: _Route, normalized: float) -> Tuple[float, int, int, str]:
    """Sort key: score, then the more specific route, then a stable id.

    Ties used to fall to whichever route ``_build_routes`` happened to emit
    first. Making the preference explicit keeps it stable if the build order
    ever changes: a sub-issue beats its parent chapter, and a tighter vocabulary
    beats a broader one.
    """
    return (normalized, 1 if route.kind == "subissue" else 0,
            -len(route._term_tokens), route.route_id)


def retrieve_route_match(query: str, *, audience: str = "both") -> Optional[RouteMatch]:
    """Best-matching route with its ranking evidence, or ``None`` if nothing
    meaningfully overlaps. Staff-only routes are hidden from student audience."""
    q_tokens = _signal_tokens(query or "")
    if not q_tokens:
        return None
    scored: List[Tuple[Tuple[float, int, int, str], _Route, float, float]] = []
    for route in _routes():
        if audience == "student" and route.audience == "staff":
            continue
        raw = _score(route, query, q_tokens)
        if raw <= 0:
            continue
        normalized = _normalized_score(route, raw)
        scored.append((_rank_key(route, normalized), route, raw, normalized))
    if not scored:
        return None
    scored.sort(key=lambda row: row[0], reverse=True)
    _, best_route, best_raw, best_norm = scored[0]
    # Require at least a phrase hit or two overlapping tokens to count as a match —
    # a single common token ("the", tokenized away already, or "on") is too weak.
    # The gate stays on the raw score so normalization cannot silently change
    # what counts as a match at all, only which route wins.
    if best_raw < 2:
        return None
    runner_up = 0.0
    for _key, route, _raw, normalized in scored[1:]:
        if route.scenario == best_route.scenario and route.subissue == best_route.subissue:
            continue  # the same SOP block reached twice is not a rival
        runner_up = normalized
        break
    margin = (best_norm - runner_up) / best_norm if best_norm > 0 else 0.0
    return RouteMatch(best_route, best_norm, best_raw, runner_up, margin < _THIN_MARGIN)


def retrieve_route(query: str, *, audience: str = "both") -> Optional[Tuple[_Route, float]]:
    """Backwards-compatible view of :func:`retrieve_route_match`."""
    match = retrieve_route_match(query, audience=audience)
    return None if match is None else (match.route, match.score)


def sop_assist_recommended(answer: AgentAnswer) -> bool:
    """Whether the deterministic answer is weak enough that a knowledge-base
    match would add value (messy wording the classifier could not route).

    Reference chapters (site opening / dashboard / course type / onboarding)
    carry their content in the guidance lead rather than in ``steps`` — an
    answer with a lead is real SOP content, not a weak answer.
    """
    return (
        answer.scenario == "unknown"
        or answer.confidence == "low"
        or not (answer.steps or (answer.guidance_lead or "").strip())
    )


# Standard reference-only caution (images/diagrams never authorize a repair).
_CAUTION = {
    "en": "Reference only; do not repair or dismantle equipment.",
    "zh": "仅供参考；请勿维修或拆卸设备。",
}
_NOT_FOUND_NOTE = {
    "en": "I could not find this in the SOP. Please contact staff/supervisor.",
    "zh": "未在 SOP 中找到相关内容，请联系员工/主管。",
}
_LOW_CONF_NOTE = {
    "en": "Possible SOP match — please confirm with staff before acting.",
    "zh": "可能的 SOP 匹配——执行前请与员工确认。",
}
# Shown when the chapter is right but the answer never touches what was asked.
_UNCERTAIN_NOTE = {
    "en": "This is the closest SOP section, but it may not answer your exact "
          "question — please confirm with staff.",
    "zh": "这是最接近的 SOP 章节，但可能没有回答你的具体问题——请与员工确认。",
}


def _answer_context(context: Optional[Dict[str, Any]], lang: str) -> Dict[str, Any]:
    """Caller context with the *user's* language pinned.

    ``compose_sop_match`` re-derives the real SOP answer by feeding a canonical
    anchor phrase back through ``answer_question`` — and 12 of the anchors are
    Chinese, so the language detector read the anchor and answered an English
    question in Chinese. The resolved answer language is authoritative, and
    ``prompts.detect_language`` checks ``lang`` before ``language``/``locale``.
    """
    out = dict(context or {})
    out["lang"] = lang if lang in {"en", "zh"} else "en"
    return out


def _addresses_question(question: str, match: Dict[str, Any]) -> bool:
    """Whether the composed match visibly says anything about what was asked.

    A confident-looking card for a question it never mentions is worse than a
    hedged one: "how often do I restock the gloves" used to return the weekly
    site-inspection answer at ``confidence: high`` with no "confirm with staff"
    caveat, because the deterministic classifier routed it to that chapter on
    one shared keyword. This only ever *adds* the caveat — it never changes
    which SOP content is shown.
    """
    q_tokens = _signal_tokens(question or "")
    if not q_tokens:
        return True
    parts: List[str] = [str(match.get("title") or ""), str(match.get("summary") or "")]
    for key in ("steps", "evidence_requested", "do_not", "escalate_to"):
        parts.extend(str(s) for s in (match.get(key) or []))
    text = " ".join(parts)
    if q_tokens & _signal_tokens(text):
        return True
    # Tokenization splits on punctuation, so "wifi" and "Wi-Fi" never intersect.
    # Compare a punctuation-free form too, for tokens long enough to be specific.
    squashed = _NON_ALNUM_RE.sub("", text.lower())
    return any(len(t) >= 4 and t in squashed for t in q_tokens)


def _image_refs(answer: AgentAnswer, lang: str) -> List[Dict[str, str]]:
    refs: List[Dict[str, str]] = []
    caution = _CAUTION["zh" if lang == "zh" else "en"]
    for img in (answer.sop_images or [])[:2]:
        url = getattr(img, "url", "") or getattr(img, "extracted_path", "")
        if not url:
            continue
        refs.append({
            "title": getattr(img, "title", "") or "SOP reference image",
            "path": url,
            # Curated captions so the user knows what the photo shows and when
            # it applies (metadata is source-reviewed, never image analysis).
            "what_it_shows": getattr(img, "what_it_shows", "") or getattr(img, "description", ""),
            "when_to_show": getattr(img, "when_to_show", ""),
            "source_file": getattr(img, "source_file", ""),
            "caution": caution,
        })
    return refs


def _sources(answer: AgentAnswer) -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    for s in (answer.sources or [])[:5]:
        out.append({"label": s, "type": "sop_source"})
    return out


def _is_sensitive_ref_item(item: Any) -> bool:
    sensitivity = str(getattr(item, "sensitivity", "") or "").lower()
    text = f"{getattr(item, 'label', '')} {getattr(item, 'value', '')}".lower()
    if sensitivity in {"internal", "restricted"}:
        return True
    return any(token in text for token in ("passcode", "password", "lockbox", "wi-fi", "wifi", "密码"))


def _raw_source_chunks(answer: AgentAnswer) -> List[Dict[str, str]]:
    # ``redact_source_dump`` is the deliberately blunt scrubber: this panel quotes
    # raw source material, so over-redaction is cheap and a surviving passcode is
    # not. (The precise rule now lives in ``redact_text``, which every other AI
    # string goes through.) Local import avoids widening module coupling.
    from .ai_orchestrator import redact_source_dump

    def scrub(text: str) -> str:
        return str(redact_source_dump(text) or "")

    chunks: List[Dict[str, str]] = []
    for ref in (answer.operational_references or []):
        for item in (getattr(ref, "items", None) or []):
            if _is_sensitive_ref_item(item):
                continue
            value = str(getattr(item, "value", "") or "").strip()
            if not value:
                continue
            chunks.append({
                "label": scrub(str(getattr(item, "label", "") or "Source note")),
                "value": scrub(value),
                "source": scrub(str(getattr(ref, "title", "") or getattr(ref, "id", "") or "")),
                "source_status": str(getattr(ref, "source_status", "") or ""),
            })
            if len(chunks) >= 10:
                return chunks
    return chunks


def _match_from_answer(
    answer: AgentAnswer,
    *,
    confidence: str,
    via: str,
    matched_issue: str,
    audience: str,
    lang: str,
    needs_review: bool,
    note: str,
) -> Dict[str, Any]:
    # Reference chapters keep their content in the guidance lead and
    # next_actions instead of a step list — surface those rather than showing
    # an empty match for a chapter that exists in the SOP.
    summary = (answer.answer_summary or "").strip()
    steps = list(answer.steps or [])
    if not steps:
        lead = (answer.guidance_lead or "").strip()
        if lead:
            summary = lead
        steps = list(answer.next_actions or [])
    return {
        "found": True,
        "mode": "sop_backed",
        "via": via,
        "confidence": confidence,
        "matched_issue": matched_issue,
        "title": answer.issue_type or answer.scenario,
        "summary": summary,
        "steps": [str(s) for s in steps][:7],
        "evidence_requested": [str(s) for s in (answer.evidence_requested or [])][:6],
        "do_not": [str(s) for s in (answer.do_not_decide_without_approval or [])][:5],
        "escalate_to": [str(s) for s in (answer.contacts or [])][:4],
        "sources": _sources(answer),
        "image_references": _image_refs(answer, lang),
        "raw_retrieved_chunks": _raw_source_chunks(answer),
        "needs_human_review": bool(needs_review or answer.needs_human_review),
        "audience": audience,
        "note": note,
    }


def _not_found(lang: str, audience: str) -> Dict[str, Any]:
    return {
        "found": False,
        "mode": "sop_backed",
        "via": "",
        "confidence": "none",
        "matched_issue": "",
        "title": "",
        "summary": "",
        "steps": [],
        "evidence_requested": [],
        "do_not": [],
        "escalate_to": [],
        "sources": [],
        "image_references": [],
        "raw_retrieved_chunks": [],
        "needs_human_review": True,
        "audience": audience,
        "note": _NOT_FOUND_NOTE["zh" if lang == "zh" else "en"],
    }


def compose_sop_match(
    question: str,
    context: Optional[Dict[str, Any]] = None,
    *,
    lang: str = "en",
    audience: str = "both",
    staff_access_token: Optional[str] = None,
    deterministic_answer: Optional[AgentAnswer] = None,
    scenario_hint: str = "",
    subtype_hint: str = "",
) -> Dict[str, Any]:
    """Compose a SOP-backed knowledge-base match for a (possibly messy) question.

    ``deterministic_answer`` is the answer ``/ask`` already produced (pass it to
    avoid re-computing). ``scenario_hint`` / ``subtype_hint`` are the optional,
    already-validated AI intent hints. The answer is always source-backed: it is
    re-derived through :func:`agent.answer_question`, never authored here.
    """
    from .agent import answer_question  # local import avoids a cycle at import time

    answer = deterministic_answer or answer_question(
        question, context, staff_access_token=staff_access_token
    )

    # 1) Deterministic answer is already specific → present it as a high/medium
    #    confidence match (a clean condensed knowledge-base view of the same SOP).
    if not sop_assist_recommended(answer):
        match = _match_from_answer(
            answer,
            confidence=answer.confidence or "medium",
            via="deterministic",
            matched_issue=answer.smart_manikin_subissue or answer.scenario,
            audience=audience,
            lang=answer.language or lang,
            needs_review=False,
            note="",
        )
        # Confidence is only earned when the answer addresses the question and the
        # lexical winner was not a coin flip. Otherwise cap at medium and ask for
        # staff confirmation — the content shown is unchanged either way.
        hit = retrieve_route_match(question, audience=audience)
        if not _addresses_question(question, match) or (hit is not None and hit.ambiguous):
            match["confidence"] = "medium" if match["confidence"] == "high" else match["confidence"]
            match["needs_human_review"] = True
            if not match["note"]:
                note_lang = "zh" if (answer.language or lang) == "zh" else "en"
                match["note"] = _UNCERTAIN_NOTE[note_lang]
        return match

    lang = answer.language or lang

    # 2) Weak/unknown → find the closest existing route.
    route: Optional[_Route] = None
    via = ""

    # 2a) Prefer a validated AI intent hint when present (semantic paraphrases).
    #     Covers Smart Manikin sub-issues AND the general scenario sub-issues
    #     (passcode/code-failed/wrong-course/roster/certificate/fix-failed) so a
    #     validated subtype hint is never silently dropped. When one sub-issue
    #     id exists under several scenarios (wrong_room_floor, fix_failed) the
    #     scenario hint disambiguates; otherwise route order (most specific
    #     first) decides.
    if subtype_hint:
        candidates = [r for r in _routes() if r.subissue == subtype_hint]
        if audience == "student":
            candidates = [r for r in candidates if r.audience != "staff"]
        if len(candidates) > 1 and scenario_hint:
            preferred = [r for r in candidates if r.scenario == scenario_hint]
            if preferred:
                candidates = preferred
        if candidates:
            route = candidates[0]
            via = "ai_hint"
    if route is None and scenario_hint:
        cand = next(
            (r for r in _routes() if r.kind == "scenario" and r.scenario == scenario_hint),
            None,
        )
        if cand and not (audience == "student" and cand.audience == "staff"):
            route = cand
            via = "ai_hint"

    # 2b) Fall back to always-on lexical retrieval.
    if route is None:
        hit = retrieve_route_match(question, audience=audience)
        if hit is not None:
            route = hit.route
            via = "retrieval"

    if route is None:
        return _not_found(lang, audience)

    # Re-derive the real SOP answer for the matched route via its anchor phrase.
    # The anchor is only a routing device, so the caller's language is pinned
    # onto the context first — otherwise a Chinese anchor answers an English
    # question in Chinese. A route with no step list can still carry real chapter
    # content in its guidance lead / next actions (reference chapters) — only
    # give up when the routed answer has nothing at all to show.
    routed = answer_question(
        route.anchor, _answer_context(context, lang), staff_access_token=staff_access_token
    )
    if not (
        routed.steps
        or routed.next_actions
        or (routed.guidance_lead or "").strip()
    ):
        return _not_found(lang, audience)

    return _match_from_answer(
        routed,
        confidence="low",  # matched by paraphrase → always confirm with staff
        via=via,
        matched_issue=route.subissue or route.scenario,
        audience=audience,
        lang=lang,
        needs_review=True,
        note=_LOW_CONF_NOTE["zh" if lang == "zh" else "en"],
    )
