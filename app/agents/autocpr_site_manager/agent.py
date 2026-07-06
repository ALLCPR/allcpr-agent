"""AutoCPR Site Management Specialist agent (deterministic 管点 MVP).

Pipeline per request:
1. classify the scenario (deterministic keyword rules) — ``scenarios.classify``
2. retrieve supporting KB chunks for provenance — ``SiteManagerRetriever``
3. build a structured site-operations incident answer from a fixed, source-aware
   guidance block — ``prompts.SCENARIO_GUIDANCE``
4. decide severity, confidence, evidence requests, contacts, and human review.

There is **no LLM and no paid API** here. Answers are assembled from the in-repo
SOP/KB only. Company decisions (reschedule/refund/policy/price), device root
causes, and anything not in the source files are surfaced with the exact phrases
``needs official SOP source`` / ``data not provided`` /
``needs engineer/vendor confirmation`` and routed to human review. The agent
records attachment *descriptions* only — it does not analyze image content.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from . import prompts
from .retriever import SiteManagerRetriever
from .scenarios import classify, requires_review
from .schemas import AgentAnswer, RetrievedChunk
from .scenario_subissues import (
    ROUTE_LABELS,
    detect_subissue,
    focused_guidance as scenario_focused_guidance,
    policy_approval_required as scenario_policy_approval_required,
)
from .smart_manikin_subissues import (
    detect_smart_manikin_subissue,
    documented_fix_available,
    focused_guidance,
    is_documented_fix_failed_requested,
)
from . import smart_manikin_inspection
from .sop_media_index import find_relevant_sop_media
from .sop_operational_refs import find_operational_references
from . import secure_access_media
from . import staff_access


def _unique_sources(chunks: List[RetrievedChunk]) -> List[str]:
    seen: List[str] = []
    for c in chunks:
        if c.source not in seen:
            seen.append(c.source)
    return seen


def _glist(block: Dict[str, Any], key: str) -> List[str]:
    return list(block.get(key, []) or [])


_LABELS: Dict[str, Dict[str, str]] = {
    "en": {
        "issue_type": "Issue type:",
        "severity": "Severity:",
        "immediate_safety_check": "Immediate safety check",
        "scenario": "Scenario:",
        "guidance": "Guidance:",
        "steps": "Step-by-step handling",
        "information_to_collect": "Information to collect",
        "evidence_requested": "Evidence to upload",
        "contacts": "Who to contact / escalate to",
        "customer_communication": "Student/customer communication",
        "do_not_decide_without_approval": "Do not decide without approval",
        "attachments": "Attachments:",
        "next_actions": "Next actions",
        "human_review": "Human review:",
        "sources": "Sources used:",
        "source_status": "Source status:",
        "sources_missing": "No direct KB match; using general operations guidance.",
        "review_required": (
            "Human review required — cost/contract/safety/customer decisions or uncertain "
            "information may be involved. Do not make external promises or decisions before "
            "supervisor confirmation."
        ),
        "review_not_required": (
            "Information reference only; no mandatory human review. Escalate if a decision "
            "or policy issue appears."
        ),
    },
    "zh": {
        "issue_type": "问题类型：",
        "severity": "严重程度：",
        "immediate_safety_check": "立即安全检查",
        "scenario": "场景分类：",
        "guidance": "处理建议：",
        "steps": "处理步骤",
        "information_to_collect": "需收集信息",
        "evidence_requested": "需上传/保存证据",
        "contacts": "联系与升级",
        "customer_communication": "学员/客户沟通",
        "do_not_decide_without_approval": "未经批准不得决定",
        "attachments": "附件：",
        "next_actions": "下一步",
        "human_review": "需人工复核：",
        "sources": "引用来源：",
        "source_status": "来源状态：",
        "sources_missing": "无直接命中；按通用运营建议处理。",
        "review_required": "需人工复核 — 涉及成本/合同/安全/客户决定或不确定信息，请在主管确认前不要据此对外承诺或自行决定。",
        "review_not_required": "信息性参考；涉及决定/政策时仍需上报。",
    },
}


def _source_status_display(statuses: List[str], lang: str) -> str:
    if lang != "zh":
        return "; ".join(statuses)
    displayed = []
    for status in statuses:
        if status == prompts.SS_GENERAL:
            displayed.append(f"{status} / 非官方 SOP 的通用运营建议")
        else:
            displayed.append(status)
    return "; ".join(displayed)


def _summarize_attachments(context: Optional[Dict[str, Any]], lang: str) -> str:
    """Return a non-analytic acknowledgement string for any attachments, else ''."""
    if not context:
        return ""
    atts = context.get("attachments")
    if not atts or not isinstance(atts, list):
        return ""
    descs = []
    for a in atts:
        if isinstance(a, dict):
            label = a.get("description") or a.get("filename") or a.get("type") or "attachment"
            descs.append(str(label))
    count = len(descs)
    listed = "; ".join(descs[:6])
    ack = prompts.ATTACHMENT_ACK_EN if lang == "en" else prompts.ATTACHMENT_ACK
    if not listed:
        return ack
    if lang == "en":
        return f"{ack} ({count}: {listed})"
    return f"{ack}（共 {count} 个：{listed}）"


def _section(title: str, body: Any) -> str:
    """Render one titled section; ``body`` may be a str or a list of strings."""
    if not body:
        return ""
    if isinstance(body, list):
        # number step lists, bullet everything else (caller picks via title)
        lines = "\n".join(f"- {item}" for item in body)
        return f"{title}\n{lines}"
    sep = " " if title.endswith(":") else ""
    if not title.endswith((":", "：")):
        sep = " "
    return f"{title}{sep}{body}"


def _answer_summary(lang: str, issue_type: str, severity: str, review: bool, scenario: str = "") -> str:
    if scenario == "business_trip_process":
        if lang == "zh":
            return "这是差旅/里程报销参考。按 SOP 里程规则和 Ramp 提交流程处理；任何报销是否批准仍需按审批流程确认。"
        return "This is a business-trip / mileage reimbursement reference. Use the SOP mileage rule and Ramp submission flow; approval still decides whether a claim is reimbursed."
    if scenario == "smart_manikin_new_site_assessment":
        if lang == "zh":
            return "这是新站点评估参考。按阶段收集资料、完成现场考察与分析表，涉及租约、成本、装修、设备、安全或开业决定时必须管理层审批。"
        return "This is a new-site assessment reference. Collect the staged evidence, complete field assessment and analysis, and keep lease/cost/renovation/equipment/safety/opening decisions on the management approval path."
    if lang == "zh":
        severity_label = {
            "critical": "紧急",
            "high": "高",
            "medium": "中",
            "low": "低",
            "info": "信息",
        }.get(severity, severity)
        if review:
            return f"这是{severity_label}优先级现场事件（{issue_type}）。先确认安全，记录现场情况，联系相关负责人；未经人工批准不要自行决定取消、改期、退款或补偿。"
        return f"这是{issue_type}相关问题。先确认现场情况，按来源支持的步骤处理，并在涉及政策或客户决定时上报。"
    if review:
        return f"Treat this as a {severity}-priority site incident ({issue_type}). Check safety first, document the issue, contact the right owner, and do not decide cancellation, reschedule, refund, or compensation without human approval."
    return f"This is a {issue_type} question. Confirm the facts, follow the source-supported steps, and escalate if a policy or customer decision appears."


class SiteManagerAgent:
    """Deterministic 管点 agent over the local SOP/KB.

    Pass a custom ``retriever`` for tests; otherwise one is built lazily from the
    packaged markdown KB.
    """

    def __init__(self, retriever: Optional[SiteManagerRetriever] = None) -> None:
        self._retriever = retriever or SiteManagerRetriever()

    def answer(
        self,
        question: str,
        context: Optional[Dict[str, Any]] = None,
        *,
        staff_access_token: Optional[str] = None,
    ) -> AgentAnswer:
        question = question or ""
        lang = prompts.detect_language(question, context)
        scenario = classify(question, context)
        guidance = prompts.guidance_for(scenario, lang)
        chunks = self._retriever.search(question, top_k=4)

        # ---- human review decision ----------------------------------------
        review = requires_review(scenario)
        if prompts.has_escalation_trigger(question):
            review = True
        if prompts.has_missing_data_trigger(question):
            review = True
        if not chunks and scenario in {
            "zip_site_evaluation",
            "dashboard_metric_explanation",
            "site_opening_reference",
        }:
            review = True

        # ---- confidence ----------------------------------------------------
        if scenario == "unknown":
            confidence = "low"
        elif review:
            confidence = "medium"
        else:
            confidence = "high"

        # ---- structured fields (from source-aware guidance) ----------------
        issue_type = str(guidance.get("issue_type", scenario))
        severity = str(guidance.get("severity", "medium"))
        immediate_safety_check = _glist(guidance, "immediate_safety_check")
        steps = _glist(guidance, "steps")
        information_to_collect = _glist(guidance, "information_to_collect")
        evidence_requested = _glist(guidance, "evidence_requested")
        contacts = _glist(guidance, "contacts")
        customer_communication = _glist(guidance, "customer_communication")
        do_not_decide = _glist(guidance, "do_not_decide_without_approval")
        next_actions = _glist(guidance, "next_actions")
        source_status = _glist(guidance, "source_status")
        lead_text = str(guidance.get("lead", ""))
        sources = _unique_sources(chunks)
        operational_references = find_operational_references(question, scenario, context, limit=3)
        if scenario == smart_manikin_inspection.SCENARIO:
            # The inspection SOP drives its own source-backed references.
            operational_references = smart_manikin_inspection.inspection_operational_references(
                question, lang
            )
        # Redact source-backed internal passcodes unless a valid staff token is
        # presented. Redaction happens backend-side (never frontend-only) so the
        # API response itself carries no secret values in the default mode.
        staff_unlocked = staff_access.verify_token(staff_access_token)
        operational_references, passcode_ref_available, passcode_revealed = (
            staff_access.redact_references(
                operational_references, unlocked=staff_unlocked, lang=lang
            )
        )
        smart_manikin_subissue = ""
        documented_fix_failed_requested = False
        has_documented_fix = False
        issue_subtype = ""
        route_detail = ""
        policy_approval_required = False
        if scenario == "smart_manikin_troubleshooting":
            smart_manikin_subissue = detect_smart_manikin_subissue(question)
            documented_fix_failed_requested = is_documented_fix_failed_requested(question)
            has_documented_fix = documented_fix_available(smart_manikin_subissue)
            focused = focused_guidance(
                smart_manikin_subissue,
                lang,
                documented_fix_failed_requested,
            )
            if focused:
                lead_text = str(focused.get("lead", lead_text))
                steps = list(focused.get("steps", steps) or [])
                information_to_collect = list(
                    focused.get("information_to_collect", information_to_collect) or []
                )
                evidence_requested = list(
                    focused.get("evidence_requested", evidence_requested) or []
                )
                contacts = list(focused.get("contacts", contacts) or [])
                do_not_decide = list(
                    focused.get("do_not_decide_without_approval", do_not_decide) or []
                )
                next_actions = list(focused.get("next_actions", next_actions) or [])
        elif scenario == smart_manikin_inspection.SCENARIO:
            # Route narrow inspection questions (frequency / before photos / site
            # checklist / equipment / after photos / report / upload / do-not-repair)
            # to a focused answer instead of the full overview block.
            issue_subtype = smart_manikin_inspection.detect_inspection_subtype(question)
            route_detail = smart_manikin_inspection.ROUTE_DETAIL
            inspection_focused = smart_manikin_inspection.focused_guidance(issue_subtype, lang)
            if inspection_focused:
                lead_text = str(inspection_focused.get("lead", lead_text))
                steps = list(inspection_focused.get("steps", steps) or [])
                information_to_collect = list(
                    inspection_focused.get("information_to_collect", information_to_collect) or []
                )
                evidence_requested = list(
                    inspection_focused.get("evidence_requested", evidence_requested) or []
                )
                contacts = list(inspection_focused.get("contacts", contacts) or [])
                do_not_decide = list(
                    inspection_focused.get("do_not_decide_without_approval", do_not_decide) or []
                )
                next_actions = list(inspection_focused.get("next_actions", next_actions) or [])
        else:
            # General (non-Smart-Manikin) sub-issue routing: narrow access /
            # check-in / completion / outage queries get a focused block instead
            # of the full generic scenario bucket.
            issue_subtype = detect_subissue(scenario, question)
            general_focused = scenario_focused_guidance(scenario, issue_subtype, lang)
            if general_focused:
                lead_text = str(general_focused.get("lead", lead_text))
                steps = list(general_focused.get("steps", steps) or [])
                information_to_collect = list(
                    general_focused.get("information_to_collect", information_to_collect) or []
                )
                evidence_requested = list(
                    general_focused.get("evidence_requested", evidence_requested) or []
                )
                contacts = list(general_focused.get("contacts", contacts) or [])
                do_not_decide = list(
                    general_focused.get("do_not_decide_without_approval", do_not_decide) or []
                )
                next_actions = list(general_focused.get("next_actions", next_actions) or [])
                route_detail = ROUTE_LABELS.get(scenario, "")
            policy_approval_required = scenario_policy_approval_required(scenario, issue_subtype)

        # Media matching runs after sub-issue detection so the top image
        # illustrates the detected problem, not just the broad scenario.
        sop_images = find_relevant_sop_media(
            question, scenario, top_k=3,
            subissue=smart_manikin_subissue or issue_subtype,
        )

        # ICPIS §21 access/wayfinding photos: staff-gated, and only on routes
        # where they help someone get in (access issues and the device flow's
        # wrong-room/floor wayfinding case).
        access_media_refs: List[Dict[str, Any]] = []
        if scenario == "venue_access_issue" or smart_manikin_subissue == "wrong_room_floor":
            access_media_refs = secure_access_media.access_media(
                question, context, unlocked=staff_unlocked
            )

        attach_ack = _summarize_attachments(context, lang)
        answer_summary = _answer_summary(lang, issue_type, severity, review, scenario)

        # ---- compose the human-readable answer -----------------------------
        labels = _LABELS[lang]
        review_line = labels["review_required"] if review else labels["review_not_required"]
        sources_text = ", ".join(sources) if sources else labels["sources_missing"]
        source_status_text = _source_status_display(source_status, lang)

        parts = [
            _section(labels["issue_type"], issue_type),
            _section(labels["severity"], severity),
            _section(labels["immediate_safety_check"], immediate_safety_check),
            _section(labels["scenario"], scenario),
            _section(labels["guidance"], lead_text),
            _section(labels["steps"], steps),
            _section(labels["information_to_collect"], information_to_collect),
            _section(labels["evidence_requested"], evidence_requested),
            _section(labels["contacts"], contacts),
            _section(labels["customer_communication"], customer_communication),
            _section(labels["do_not_decide_without_approval"], do_not_decide),
            _section(labels["attachments"], attach_ack),
            _section(labels["next_actions"], next_actions),
            _section(labels["human_review"], review_line),
            _section(labels["sources"], sources_text),
            _section(labels["source_status"], source_status_text),
        ]
        answer_text = "\n\n".join(p for p in parts if p).strip()

        return AgentAnswer(
            answer=answer_text,
            scenario=scenario,
            confidence=confidence,
            sources=sources,
            needs_human_review=review,
            next_actions=next_actions,
            language=lang,
            issue_type=issue_type,
            severity=severity,
            immediate_safety_check=immediate_safety_check,
            steps=steps,
            information_to_collect=information_to_collect,
            evidence_requested=evidence_requested,
            contacts=contacts,
            customer_communication=customer_communication,
            do_not_decide_without_approval=do_not_decide,
            source_status=source_status,
            attachments_note=attach_ack,
            answer_summary=answer_summary,
            guidance_lead=lead_text,
            sop_images=sop_images,
            operational_references=operational_references,
            smart_manikin_subissue=smart_manikin_subissue,
            documented_fix_available=has_documented_fix,
            documented_fix_failed_requested=documented_fix_failed_requested,
            issue_subtype=issue_subtype,
            route_detail=route_detail,
            policy_approval_required=policy_approval_required,
            staff_access_unlocked=staff_unlocked,
            passcode_ref_available=passcode_ref_available,
            passcode_revealed=passcode_revealed,
            access_media=access_media_refs,
        )


# Lazily-built module singleton so importing the package stays cheap and app
# startup is never blocked by index construction.
_AGENT: Optional[SiteManagerAgent] = None


def get_agent() -> SiteManagerAgent:
    global _AGENT
    if _AGENT is None:
        _AGENT = SiteManagerAgent()
    return _AGENT


def answer_question(
    question: str,
    context: Optional[Dict[str, Any]] = None,
    *,
    staff_access_token: Optional[str] = None,
) -> AgentAnswer:
    """Convenience entry point used by the API endpoint and tests."""
    return get_agent().answer(question, context, staff_access_token=staff_access_token)
