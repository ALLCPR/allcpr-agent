"""Field Guide — a bilingual, source-backed on-site reference for the web app.

This assembles the *helpful* reference content staff most often need in the
field into one place, drawn from:

* the ALLCPR Smart Manikin / AUTOCPR ICPIS SOP (core rules, weekly inspection,
  device troubleshooting + escalation matrix, business-trip / mileage policy,
  new-site assessment) — read from the committed ``icpis_sop_structured.json``
  so it stays in sync with the redacted structured source; and
* the reviewed operational documents (Partner Development Specialist KPI, the
  Channel Management Workflow SOP) — curated here as short bilingual summaries.

Safety boundary (matches the rest of this package):

* No secrets are ever emitted here — no access codes, lockbox codes, Wi-Fi
  passwords, staff PINs, or the ATS/Indeed/Zoom/Adobe credentials from the
  handover doc. The site-access section is only a pointer to the gated §21
  directory; the real codes stay behind the staff token / secure-media path.
* Sections carry a ``sensitivity`` of ``"public"`` or ``"staff"``. Staff-only
  sections (compensation detail, the site-access pointer) are dropped unless the
  caller passes a valid staff token — see ``build_field_reference``.

The returned payload is already localized to the requested language so the
frontend can render it directly.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from .icpis_sop import load_icpis_sop
from . import site_performance as _perf

Localized = Dict[str, str]  # {"en": "...", "zh": "..."}


def _L(en: str, zh: str) -> Localized:
    return {"en": en, "zh": zh}


def _pick(value: Any, lang: str) -> Any:
    """Recursively resolve {"en","zh"} pairs to the requested language."""
    if isinstance(value, dict) and set(value.keys()) == {"en", "zh"}:
        return value.get(lang) or value.get("en") or ""
    if isinstance(value, dict):
        return {k: _pick(v, lang) for k, v in value.items()}
    if isinstance(value, list):
        return [_pick(v, lang) for v in value]
    return value


# ---------------------------------------------------------------------------
# Source-backed pulls from the structured SOP (kept in sync with the extraction)
# ---------------------------------------------------------------------------
def _sop_section(name: str) -> Dict[str, Any]:
    section = (load_icpis_sop().get("sections") or {}).get(name)
    return section if isinstance(section, dict) else {}


def _escalation_rows() -> List[List[str]]:
    section = (load_icpis_sop().get("sections") or {}).get("escalation_matrix") or []
    rows: List[List[str]] = []
    for row in section:
        if not isinstance(row, dict):
            continue
        rows.append([
            str(row.get("issue_type", "")),
            str(row.get("staff_can_do", "")),
            str(row.get("staff_must_not_do", "")),
            str(row.get("escalate_when", "")),
        ])
    return rows


def _mileage_lines() -> Dict[str, List[Localized]]:
    """Mileage policy, sourced from the structured business-trip reference."""
    mileage = _sop_section("business_trip_reference").get("mileage") or {}
    rate = str(mileage.get("rate", "$0.20 per eligible mile"))
    deadline = str(mileage.get("deadline", "30 days"))
    return {
        "rate": rate,
        "deadline": deadline,
    }


# ---------------------------------------------------------------------------
# The reference sections (bilingual, raw). Localized + filtered on the way out.
# ---------------------------------------------------------------------------
def _sections_raw() -> List[Dict[str, Any]]:
    mileage = _mileage_lines()
    new_site = _sop_section("new_site_assessment_reference")
    scoring_bands = [str(b) for b in (new_site.get("site_scoring_bands") or [])]
    hard_elim = [str(b) for b in (new_site.get("hard_elimination_conditions") or [])]
    open_test = str(new_site.get("open_site_test_threshold") or "")

    sections: List[Dict[str, Any]] = [
        # 1. Core field rules -------------------------------------------------
        {
            "id": "core_rules",
            "sensitivity": "public",
            "icon": "shield",
            "title": _L("Core field rules", "现场核心规则"),
            "subtitle": _L(
                "Check · clean lightly · document · report — never repair or force.",
                "检查 · 轻清洁 · 记录 · 上报 —— 绝不维修或强行操作。",
            ),
            "source": _L(
                "ALLCPR Smart Manikin ICPIS SOP", "ALLCPR Smart Manikin ICPIS SOP"
            ),
            "groups": [
                {
                    "variant": "do",
                    "heading": _L("Always", "务必"),
                    "items": [
                        _L(
                            "Take before photos before cleaning, moving, fixing, or organizing anything.",
                            "在清洁、移动、修理或整理任何东西之前，先拍巡检前照片。",
                        ),
                        _L(
                            "Do only safe, light cleaning and fixes; keep the manikin and iPad on power.",
                            "只做安全、轻度的清洁和处理；保持假人和 iPad 通电。",
                        ),
                        _L(
                            "Write down every problem you find — even one you fixed on site.",
                            "记录你发现的每一个问题 —— 即使已现场处理。",
                        ),
                        _L(
                            "If anything is unsafe, keep people clear and put safety first.",
                            "如有任何不安全，让人远离，安全第一。",
                        ),
                    ],
                },
                {
                    "variant": "dont",
                    "heading": _L("Never", "切勿"),
                    "items": [
                        _L(
                            "Repair, open, rewire, dismantle, or force equipment, doors, locks, keypads, or lockboxes.",
                            "维修、拆开、重新接线、拆卸或强行操作设备、门、锁、密码锁或 Lockbox。",
                        ),
                        _L(
                            "Guess, reveal, or share access codes, lockbox codes, Wi-Fi passwords, or staff PINs.",
                            "猜测、透露或分享门禁密码、Lockbox 密码、Wi-Fi 密码或员工 PIN。",
                        ),
                        _L(
                            "Use old, staged, or edited photos in a report.",
                            "在报告中使用旧的、摆拍的或修改过的照片。",
                        ),
                        _L(
                            "Promise a restore time, refund, reschedule, or compensation before approval.",
                            "在获批前承诺恢复时间、退款、改期或补偿。",
                        ),
                    ],
                },
                {
                    "variant": "escalate",
                    "heading": _L("Escalate when", "何时上报"),
                    "items": [
                        _L(
                            "Any safety, access, refund, cost, insurance, lease, or legal issue → supervisor / official approval path.",
                            "任何安全、进入、退款、费用、保险、租约或法律问题 → 主管 / 正式审批流程。",
                        ),
                        _L(
                            "Any device that stays broken → save evidence and report to ALLCPR / engineer / vendor.",
                            "任何设备仍无法使用 → 保存证据并上报 ALLCPR / 工程师 / 供应商。",
                        ),
                    ],
                },
            ],
        },
        # 2. Weekly inspection ------------------------------------------------
        {
            "id": "weekly_inspection",
            "sensitivity": "public",
            "icon": "clip",
            "title": _L("Weekly site inspection", "每周分点巡检"),
            "subtitle": _L(
                "Staff / site-rep duty (staff PIN). Students only run the quick check and report.",
                "员工 / 分点代表职责（需员工 PIN）。学生只做快速检查并上报。",
            ),
            "source": _L(
                "ICPIS Inspection SOP · Weekly Site Check Report",
                "ICPIS 巡检 SOP · 每周分点巡检表",
            ),
            "groups": [
                {
                    "variant": "steps",
                    "heading": _L("Order of work", "工作顺序"),
                    "items": [
                        _L(
                            "Before photos: whole room, Smart Manikin area, supplies, entrance/signage.",
                            "巡检前照片：整个房间、Smart Manikin 区域、耗材、入口/路牌。",
                        ),
                        _L(
                            "Compare the station to the standard layout; note anything missing or wrong.",
                            "对照标准摆放检查站点；记录任何缺失或异常。",
                        ),
                        _L(
                            "Clean lightly, empty trash, restock supplies you have.",
                            "轻度清洁、倒垃圾、补充你手上有的耗材。",
                        ),
                        _L(
                            "Check equipment + power (iPad and manikin plugged in), access, camera, Wi-Fi, signage, safety.",
                            "检查设备与供电（iPad 和假人已插电）、门禁、摄像头、Wi-Fi、路牌、安全。",
                        ),
                        _L(
                            "Fix only safe issues and document them.",
                            "只处理安全的问题并记录。",
                        ),
                        _L(
                            "After photos (same angles as the before photos).",
                            "巡检后照片（角度与巡检前一致）。",
                        ),
                        _L(
                            "Complete the Weekly Site Check Report; upload the same day to the site's Drive folder.",
                            "填写每周分点巡检表；当天上传到该分点的 Drive 文件夹。",
                        ),
                    ],
                },
                {
                    "variant": "info",
                    "heading": _L("Weekly status checklist", "本周状态检查项"),
                    "items": [
                        _L("Site is clean", "场地已打扫干净"),
                        _L("Trash removed", "垃圾已清理"),
                        _L("Disinfecting wipes / supplies available", "消毒湿巾 / 耗材充足"),
                        _L("Smart Manikin in place", "Smart Manikin 位置正常"),
                        _L("iPad / tablet present and charging", "iPad / 平板在现场并在充电"),
                        _L("AED pads / BVM / pocket mask present", "AED pads / BVM / Pocket Mask 齐全"),
                        _L("Door / lockbox / access code works", "门禁 / Lockbox / 密码正常"),
                        _L("Camera online and not blocked", "摄像头在线且未被遮挡"),
                        _L("Wi-Fi appears normal", "Wi-Fi 看起来正常"),
                        _L("Signs / instructions are clear", "路牌 / 说明清楚"),
                    ],
                },
                {
                    "variant": "info",
                    "heading": _L("Report records", "报告记录"),
                    "items": [
                        _L(
                            "Issue level: no issue / minor issue / urgent issue.",
                            "问题级别：无问题 / 轻微问题 / 紧急问题。",
                        ),
                        _L(
                            "Issue description, action taken, and whether ALLCPR support is needed.",
                            "问题说明、已采取的处理，以及是否需要 ALLCPR 支持。",
                        ),
                    ],
                },
            ],
        },
        # 3. Device troubleshooting & escalation ------------------------------
        {
            "id": "device_troubleshooting",
            "sensitivity": "public",
            "icon": "tablet",
            "title": _L("Device troubleshooting & escalation", "设备排障与上报"),
            "subtitle": _L(
                "What staff may do, must not do, and when to escalate. No undocumented repairs.",
                "员工可做、不可做，以及何时上报。不做未记录的维修。",
            ),
            "source": _L("ICPIS SOP §7–§14 · Escalation Matrix", "ICPIS SOP §7–§14 · 上报矩阵"),
            "table": {
                "columns": [
                    _L("Issue", "问题"),
                    _L("Staff can do", "员工可做"),
                    _L("Must not do", "不可做"),
                    _L("Escalate when", "何时上报"),
                ],
                # Row cell values are verbatim from the structured SOP (English).
                "rows": _escalation_rows(),
            },
            "groups": [
                {
                    "variant": "info",
                    "heading": _L("Golden rule", "黄金法则"),
                    "items": [
                        _L(
                            "No documented fix means: reload/refresh once if it applies, save evidence (screenshot, time, course step), and escalate to engineer/vendor. Never invent a repair or reset.",
                            "“未记录修复方法”意味着：如适用先刷新一次，保存证据（截图、时间、课程步骤），并上报工程师/供应商。绝不自行编造维修或重置。",
                        ),
                        _L(
                            "Powered-but-unplugged: the PAD can show connected while training gets no data — keep the manikin and PAD powered on a power strip.",
                            "通电但未插电源时：PAD 可能显示已连接但训练界面收不到数据 —— 用电源插排为假人和 PAD 供电。",
                        ),
                    ],
                },
            ],
        },
        # 4. Business trip & mileage -----------------------------------------
        {
            "id": "business_trip",
            "sensitivity": "public",
            "icon": "steps",
            "title": _L("Business trip & mileage", "出差与里程报销"),
            "subtitle": _L(
                "Reference — applies when staff travel for site work.",
                "参考 —— 员工因现场工作出差时适用。",
            ),
            "source": _L("ICPIS SOP §17 · Mileage Reimbursement Policy", "ICPIS SOP §17 · 里程报销政策"),
            "groups": [
                {
                    "variant": "info",
                    "heading": _L("Mileage policy", "里程报销政策"),
                    "items": [
                        _L(
                            "Applies when you travel more than 20 miles one way.",
                            "单程超过 20 英里才适用。",
                        ),
                        _L(
                            "Reimbursed: only the miles beyond the first 20 each way.",
                            "报销范围：仅每程超过前 20 英里的部分。",
                        ),
                        _L(
                            f"Rate: {mileage['rate']}; personal vehicles only.",
                            f"费率：{mileage['rate']}；仅限私人车辆。",
                        ),
                        _L(
                            f"Submit via Ramp within {mileage['deadline']} of travel.",
                            f"出差后 {mileage['deadline']} 内通过 Ramp 提交。",
                        ),
                        _L(
                            "Example: 70 miles one way → 50 + 50 = 100 eligible miles → $20.00.",
                            "示例：单程 70 英里 → 50 + 50 = 100 英里 → $20.00。",
                        ),
                    ],
                },
                {
                    "variant": "steps",
                    "heading": _L("Trip process", "出差流程"),
                    "items": [
                        _L("Trip request (do not book before approval).", "提交出差申请（获批前不要预订）。"),
                        _L("Approval (no self-approval).", "审批（不可自行批准）。"),
                        _L("Pre-trip checklist + itinerary.", "行前清单 + 行程。"),
                        _L("Daily activity log + evidence.", "每日活动记录 + 证据。"),
                        _L("Trip report.", "出差报告。"),
                        _L("Expense package (apply the mileage policy).", "费用包（适用里程政策）。"),
                        _L("Follow-up action list.", "后续行动清单。"),
                    ],
                },
            ],
        },
        # 5. Venue sourcing (Channel Management Workflow SOP) -----------------
        {
            "id": "venue_sourcing",
            "sensitivity": "public",
            "icon": "flag",
            "title": _L("Venue sourcing criteria", "场地物色标准"),
            "subtitle": _L(
                "For finding and vetting a new training venue.",
                "用于寻找和筛选新的培训场地。",
            ),
            "source": _L("Channel Management Workflow SOP", "渠道管理整体工作流程 SOP"),
            "groups": [
                {
                    "variant": "info",
                    "heading": _L("Where to search (by priority)", "搜索渠道（按优先级）"),
                    "items": [
                        _L("Tier 1: LiquidSpace · Peerspace · co-working spaces.", "一级：LiquidSpace · Peerspace · 联合办公空间。"),
                        _L("Tier 2: public library · community center · express hotels (Hampton Inn / Holiday Inn Express).", "二级：公共图书馆 · 社区中心 · 快捷酒店（Hampton Inn / Holiday Inn Express）。"),
                        _L("Tier 3: church · school / adult school.", "三级：教会 · 学校 / 成人学校。"),
                    ],
                },
                {
                    "variant": "do",
                    "heading": _L("Hard requirements", "硬性要求"),
                    "items": [
                        _L("Price ≤ $50/h all-in (ideal ≤ $35/h).", "价格（含全部手续费）≤ $50/小时（理想 ≤ $35/小时）。"),
                        _L("Capacity ≥ 10 people; area ≥ 300 sq ft.", "容量 ≥ 10 人；面积 ≥ 300 平方英尺。"),
                        _L("Must have a TV or projector.", "必须有电视或投影仪。"),
                        _L("Cancellation ≤ 24h (or supports reschedule / future use).", "取消政策 ≤ 24 小时（或支持改期 / 未来使用）。"),
                        _L("Near a main town; ≤ 10 miles from a Costco; easy to find; elevator / clear signage; weekend & evening access.", "靠近主要城镇；距 Costco ≤ 10 英里；容易找到；有电梯 / 清晰指引；可周末和晚间进入。"),
                        _L("Stable Wi-Fi that can play teaching videos.", "有可稳定播放教学视频的 Wi-Fi。"),
                    ],
                },
                {
                    "variant": "info",
                    "heading": _L("Scheduling priority", "排课优先级"),
                    "items": [
                        _L("ARC: prefer 10:00–14:00; day order Sat → Sun → Fri → Tue/Wed/Thu → Mon.", "ARC：优先 10:00–14:00；日期顺序 周六 → 周日 → 周五 → 周二/三/四 → 周一。"),
                        _L("AHA: weekday 18:30–21:30, weekend 15:00–18:00; day order Sat → Tue/Thu → Sun → Wed/Fri → Mon.", "AHA：工作日 18:30–21:30，周末 15:00–18:00；日期顺序 周六 → 周二/四 → 周日 → 周三/五 → 周一。"),
                    ],
                },
                {
                    "variant": "info",
                    "heading": _L("Funnel stages", "漏斗阶段"),
                    "items": [
                        _L("L1 — contacted.", "L1 —— 已联系。"),
                        _L("L2 — replied and interested (price / policy / availability given).", "L2 —— 已回复且有意向（已提供价格 / 政策 / 可用时段）。"),
                        _L("L3 — manager-approved, on standby.", "L3 —— 经理审核通过，待使用。"),
                        _L("L4 — in active use (Enrollware / MIS open, first class scheduled).", "L4 —— 正式使用（Enrollware / MIS 已打开，首课已排）。"),
                    ],
                },
            ],
        },
        # 6. New-site assessment ---------------------------------------------
        {
            "id": "new_site_assessment",
            "sensitivity": "public",
            "icon": "report",
            "title": _L("New-site assessment", "新点评估"),
            "subtitle": _L(
                "Reference — region first, then site; information first, then judgment.",
                "参考 —— 先区域后选点；先信息后判断。",
            ),
            "source": _L("ICPIS SOP §16 · New Site Assessment", "ICPIS SOP §16 · 新点评估"),
            "groups": [
                {
                    "variant": "info",
                    "heading": _L("Scoring bands", "评分区间"),
                    "items": [_L(b, b) for b in scoring_bands],
                },
                {
                    "variant": "info",
                    "heading": _L("Open-site test", "开点测试"),
                    "items": [_L(open_test, open_test)] if open_test else [],
                },
                {
                    "variant": "dont",
                    "heading": _L("Hard elimination — do not proceed", "硬性淘汰 —— 不予推进"),
                    "items": [_L(b, b) for b in hard_elim],
                },
            ],
        },
        # 7. KPI expectations (Partner Development Specialist KPI) ------------
        {
            "id": "kpi_expectations",
            "sensitivity": "public",
            "icon": "pulse",
            "title": _L("Specialist KPI expectations", "专员 KPI 期望"),
            "subtitle": _L(
                "What a partner development specialist is measured on.",
                "合作专员的考核内容。",
            ),
            "source": _L("Partner Development Specialist KPI", "合作专员绩效考核办法"),
            "groups": [
                {
                    "variant": "do",
                    "heading": _L("Weekly basics", "每周基础项"),
                    "items": [
                        _L("Floor cleaned weekly; teaching supplies ready.", "每周清洁地面；教辅用品齐备。"),
                        _L("Network normal; equipment placed correctly.", "网络正常；设备摆放到位。"),
                        _L("Zero student complaints; exam / coaching on time.", "学生投诉为零；教考辅导及时。"),
                    ],
                },
                {
                    "variant": "info",
                    "heading": _L("Weekly targets", "每周目标"),
                    "items": [
                        _L("New enrollments: 25 / week.", "新增报名：25 人 / 周。"),
                        _L("Enterprise training: 1 / week.", "企业培训：1 家 / 周。"),
                    ],
                },
                {
                    "variant": "info",
                    "heading": _L("Monthly targets", "每月目标"),
                    "items": [
                        _L("≥ 2 enterprise clients.", "≥ 2 家企业客户。"),
                        _L("4 community promotions.", "4 次社区宣传。"),
                        _L("1 Open House · 1 CPR experience class · 1 community lecture.", "1 次 Open House · 1 场 CPR 体验课 · 1 场社区讲座。"),
                        _L("20 business visits.", "20 次商务拜访。"),
                    ],
                },
                {
                    "variant": "info",
                    "heading": _L("Work quality", "工作质量"),
                    "items": [
                        _L("Service attitude and response speed.", "服务态度与回复速度。"),
                        _L("AI system use and SaaS operation.", "AI 系统使用与 SaaS 操作。"),
                        _L("File & contract management, finance cooperation, on-site management.", "文件与合同管理、财务配合、培训现场管理。"),
                    ],
                },
            ],
        },
        # 8. KPI grades & incentives (STAFF — compensation detail) -----------
        {
            "id": "kpi_incentives",
            "sensitivity": "staff",
            "icon": "bolt",
            "title": _L("KPI grades & incentives", "绩效等级与激励"),
            "subtitle": _L(
                "Staff only — compensation detail.",
                "仅限员工 —— 薪酬细节。",
            ),
            "source": _L("Partner Development Specialist KPI (staff)", "合作专员绩效考核办法（员工）"),
            "groups": [
                {
                    "variant": "info",
                    "heading": _L("Grade bands", "绩效等级"),
                    "items": [
                        _L("A+ 95–100 → bonus 120%.", "A+ 95–100 → 绩效奖金 120%。"),
                        _L("A 90–94 → bonus 100%.", "A 90–94 → 绩效奖金 100%。"),
                        _L("B 80–89 → bonus 80%.", "B 80–89 → 绩效奖金 80%。"),
                        _L("C 70–79 → bonus 50%.", "C 70–79 → 绩效奖金 50%。"),
                        _L("D 60–69 → improvement plan.", "D 60–69 → 提交改进计划。"),
                        _L("E < 60 → no bonus + role review.", "E < 60 → 不发奖金 + 岗位评估。"),
                    ],
                },
                {
                    "variant": "do",
                    "heading": _L("Incentives", "激励"),
                    "items": [
                        _L("$2 per new CPR student.", "每新增 1 名 CPR 学员 $2。"),
                        _L("$2 per new BLS student.", "每新增 1 名 BLS 学员 $2。"),
                        _L("1% of each enterprise-training contract.", "每签约 1 家企业培训，合同金额的 1%。"),
                        _L("$50 per new long-term community partner.", "每新增 1 个长期社区合作机构 $50。"),
                    ],
                },
                {
                    "variant": "dont",
                    "heading": _L("Penalties", "扣分项"),
                    "items": [
                        _L("Student complaint −5 each.", "客户投诉 −5 / 次。"),
                        _L("Unexcused absence −5; data error −3.", "无故缺席 −5；数据错误 −3。"),
                        _L("Charging outside the process −10.", "未按流程收费 −10。"),
                        _L("Self-charging → performance cancelled and handled per policy.", "私自收费 → 直接取消绩效并按公司制度处理。"),
                    ],
                },
            ],
        },
        # 9. Site access directory (STAFF — pointer only, no codes) ----------
        {
            "id": "site_access",
            "sensitivity": "staff",
            "icon": "lock",
            "title": _L("Site access directory", "分点进入信息"),
            "subtitle": _L(
                "Staff only — the actual codes stay in the gated directory, not here.",
                "仅限员工 —— 真正的密码保存在受控目录中，不在此处。",
            ),
            "source": _L("ICPIS SOP §21 (staff only)", "ICPIS SOP §21（仅限员工）"),
            "groups": [
                {
                    "variant": "info",
                    "heading": _L("How access works", "进入方式说明"),
                    "items": [
                        _L(
                            "Access codes, lockbox codes, and Wi-Fi passwords are staff-only and are never shown here or in public views.",
                            "门禁密码、Lockbox 密码和 Wi-Fi 密码仅限员工，绝不在此处或公开视图中显示。",
                        ),
                        _L(
                            "Use a code only for the matching site / room; never guess or share it outside internal operations.",
                            "密码只用于对应的分点 / 房间；绝不猜测，也不在内部运营之外分享。",
                        ),
                        _L(
                            "Return any borrowed access card or spare key to its lockbox after use.",
                            "使用后将借用的门禁卡或备用钥匙放回其 Lockbox。",
                        ),
                        _L(
                            "If a code does not work, contact the venue / property and escalate — do not improvise.",
                            "如密码无效，联系场地方 / 物业并上报 —— 不要自行处理。",
                        ),
                    ],
                },
            ],
        },
    ]
    return sections


def _site_performance_section(now: Optional[datetime] = None) -> Optional[Dict[str, Any]]:
    """Computed, staff-only 'Site performance (live)' section from Smart Manikin
    completions vs. the settlement-report breakeven. Returns None if no data."""
    data = _perf.site_performance(now)
    if not data.get("has_data") or not data.get("sites"):
        return None

    be = data["breakeven"]
    cur = data["current_month"]
    prev = data["prev_month"]

    def _num(n: Any) -> Localized:
        return _L(str(n), str(n))

    rows: List[List[Localized]] = []
    for s in data["sites"]:
        avg = f"{s['avg_score_pct']}%" if s["avg_score_pct"] is not None else "—"
        vs = f"{s['this_month']}/{be}"
        rows.append([
            _L(s["site"], s["site"]),
            _num(s["this_month"]),
            _num(s["prev_month"]),
            _L(avg, avg),
            _L(f"{vs} · {'on track' if s['on_track'] else 'under'}",
               f"{vs} · {'达标' if s['on_track'] else '未达'}"),
        ])

    return {
        "id": "site_performance",
        "sensitivity": "staff",
        "icon": "pulse",
        "title": _L("Site performance (live)", "分点运营表现（实时）"),
        "subtitle": _L(
            f"Smart Manikin completions vs. the ~{be}/month breakeven. Current month {cur}.",
            f"Smart Manikin 结业人数对比约 {be}/月 保本线。当前月份 {cur}。",
        ),
        "source": _L(
            "Smart Manikin completions + settlement report (核算报告)",
            "Smart Manikin 结业数据 + 核算报告",
        ),
        "groups": [
            {
                "variant": "info",
                "heading": _L("Breakeven basis", "保本基准"),
                "items": [
                    _L(
                        f"~{be} completed students/month to break even.",
                        f"约 {be} 名结业学员/月即可保本。",
                    ),
                    _L(
                        f"${_perf.FIXED_COST_PER_STUDENT}/student fixed cost + "
                        f"${_perf.MONTHLY_RENT}/mo rent + "
                        f"${_perf.MONTHLY_BUILD_AMORTIZATION}/mo build amortization.",
                        f"每名学员固定成本 ${_perf.FIXED_COST_PER_STUDENT} + 每月场租 "
                        f"${_perf.MONTHLY_RENT} + 每月建设摊销 ${_perf.MONTHLY_BUILD_AMORTIZATION}。",
                    ),
                    _L(
                        f"Columns: completions in {cur} (this month) and {prev} (prev month).",
                        f"列：{cur}（本月）与 {prev}（上月）的结业人数。",
                    ),
                ],
            },
        ],
        "table": {
            "columns": [
                _L("Site", "分点"),
                _L("This month", "本月"),
                _L("Prev month", "上月"),
                _L("Avg score", "平均分"),
                _L("Vs breakeven", "对比保本线"),
            ],
            "rows": rows,
        },
    }


def build_field_reference(
    lang: str = "en", *, staff_unlocked: bool = False, now: Optional[datetime] = None
) -> Dict[str, Any]:
    """Return the localized Field Guide payload.

    ``staff_unlocked`` gates the ``sensitivity == "staff"`` sections (compensation
    detail and the site-access pointer). When it is False those sections are
    dropped and only a count of what is hidden is returned, so the UI can show a
    "unlock staff access to view" affordance without leaking their content.
    """
    lang = "zh" if str(lang).lower().startswith("zh") else "en"
    raw = _sections_raw()

    # Insert the computed, staff-only "Site performance (live)" card after the KPI
    # expectations section when completion data is available. It is gated/counted
    # by the same staff filter below.
    perf = _site_performance_section(now)
    if perf is not None:
        insert_at = next(
            (i + 1 for i, s in enumerate(raw) if s.get("id") == "kpi_expectations"),
            len(raw),
        )
        raw.insert(insert_at, perf)

    visible: List[Dict[str, Any]] = []
    hidden = 0
    for section in raw:
        if section.get("sensitivity") == "staff" and not staff_unlocked:
            hidden += 1
            continue
        # Drop any empty groups (e.g. an absent open-site test) before localizing.
        groups = [g for g in section.get("groups", []) if g.get("items")]
        section = {**section, "groups": groups}
        visible.append(_pick(section, lang))

    return {
        "lang": lang,
        "staff_unlocked": bool(staff_unlocked),
        "staff_locked_count": hidden,
        "sections": visible,
    }
