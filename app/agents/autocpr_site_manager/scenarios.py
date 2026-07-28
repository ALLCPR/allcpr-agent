"""Deterministic scenario classification for the AutoCPR Site Manager agent.

The agent is now primarily a 管点 / site-operations incident assistant, so the
label set leads with operational incidents (safety, outages, access, equipment,
class/instructor/check-in/completion) and keeps the site-intelligence labels as
secondary references.

MVP intent detection stays simple, transparent, ordered keyword matching — no
model call, no paid API. Order matters: the first matching rule wins, so the
highest-priority / most specific scenarios are listed first (safety always wins).
All matching is case-insensitive and bilingual (English + 中文).
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

# Canonical scenario labels (also the public contract for the endpoint).
# Primary = site-operations incidents + retained site-intelligence references.
SCENARIOS: List[str] = [
    "site_operations_general",
    "electricity_outage",
    "internet_outage",
    "venue_access_issue",
    "student_site_check",
    "smart_manikin_site_inspection",
    "smart_manikin_troubleshooting",
    "class_cannot_start",
    "instructor_no_show",
    "student_checkin_issue",
    "completion_or_certificate_issue",
    "safety_or_emergency",
    "incident_report",
    "escalation_guidance",
    "site_opening_reference",
    "smart_manikin_new_site_assessment",
    "business_trip_process",
    "dashboard_metric_explanation",
    "zip_site_evaluation",
    "course_type_recommendation",
    "unknown",
    # --- legacy labels kept for backward compatibility ---
    "sop_training",
    "competitor_analysis",
    "enrichment_data_check",
    "missing_data_troubleshooting",
    "improvement_optimization",
]

# Scenarios that always require human review (incidents, policy, uncertain, or
# anything touching cost/contract/safety/customer decisions).
ALWAYS_REVIEW: set = {
    "site_operations_general",
    "electricity_outage",
    "internet_outage",
    "venue_access_issue",
    "smart_manikin_troubleshooting",
    "class_cannot_start",
    "instructor_no_show",
    "student_checkin_issue",
    "completion_or_certificate_issue",
    "safety_or_emergency",
    "incident_report",
    "escalation_guidance",
    "smart_manikin_new_site_assessment",
    "business_trip_process",
    "zip_site_evaluation",
    "course_type_recommendation",
    "missing_data_troubleshooting",
    "unknown",
}

# --- Life-safety gate ---------------------------------------------------------
# The keyword rules below are ordered, substring-matched, and safety leads them —
# but a rule only fires on the literal token it declares. Real emergency wording
# ("a student collapsed and is not breathing") shares no token with "injury" or
# "hurt", so it used to fall through every rule to ``unknown``: severity "low",
# zero steps, and no "call 911" anywhere. In a CPR-training company that is the
# one failure this classifier must never have.
#
# These two lexicons are therefore checked BEFORE anything else, including the
# device/access pre-checks. They describe a person in danger, not a cause, so a
# match is decisive: the caller gets the safety_or_emergency block, which carries
# severity "critical", the immediate-safety checklist, and the 911 contact.
#
# Deliberately excluded: bare "dead"/"died". Those belong to the device flow
# ("the iPad died") and would misroute a battery question into an emergency.
_EMERGENCY_TERMS_EN: Tuple[str, ...] = (
    # breathing / circulation
    "not breathing", "isn't breathing", "isnt breathing", "no longer breathing",
    "stopped breathing", "stops breathing", "can't breathe", "cant breathe",
    "cannot breathe", "trouble breathing", "difficulty breathing",
    "no pulse", "without a pulse", "no heartbeat",
    # cardiac / neuro
    "cardiac arrest", "cardiac event", "heart attack", "chest pain", "stroke",
    "seizure", "seizing", "convulsing", "convulsion",
    # responsiveness
    "unresponsive", "not responsive", "not conscious", "loss of consciousness",
    "won't wake up", "wont wake up", "not waking up", "collapsed", "collapse",
    # airway / allergy / trauma
    "choking", "choked", "suffocating", "anaphylaxis", "anaphylactic",
    "allergic reaction", "epipen", "severe bleeding", "bleeding badly",
    "head injury", "hit their head", "hit his head", "hit her head",
    "broken arm", "broken leg", "broken bone", "fracture", "fractured",
    "overdose",
    # summoning help / atmosphere
    "ambulance", "paramedic", "medical emergency", "medical help",
    "medical attention", "needs a doctor", "smell gas", "smells like gas",
    "gas smell", "smell smoke", "smells like smoke", "smoke smell",
    "burning smell", "smells burning",
)

_EMERGENCY_TERMS_ZH: Tuple[str, ...] = (
    # breathing / circulation
    "没有呼吸", "呼吸停止", "停止呼吸", "不呼吸", "呼吸困难", "喘不上气",
    "没有脉搏", "无脉搏", "没有心跳",
    # cardiac / neuro
    "心脏骤停", "心跳停止", "心脏病发作", "心梗", "胸痛", "胸口痛",
    "中风", "脑卒中", "抽搐", "癫痫", "痉挛",
    # responsiveness
    "不省人事", "失去意识", "没有意识", "叫不醒", "晕过去", "倒下了",
    # airway / allergy / trauma
    "噎住", "噎到", "窒息", "过敏性休克", "严重过敏", "大出血",
    "撞到头", "头部受伤", "骨折",
    # summoning help / atmosphere
    "救护车", "急救车", "医疗急救", "需要医生",
    "闻到煤气", "煤气味", "闻到烟味", "有烟味", "烧焦", "焦味",
)

# Word-boundary matcher for the ASCII lexicon. Plain substring matching would let
# "collapse" hit "collapsed table" (fine) but also let short tokens hide inside
# unrelated words; \b keeps each term an actual word/phrase in the sentence.
_EMERGENCY_RE_EN = re.compile(
    r"\b(?:%s)\b" % "|".join(re.escape(t) for t in _EMERGENCY_TERMS_EN)
)

# Phrase shapes a flat term list cannot cover without combinatorial explosion:
# "broke their arm" / "broke his wrist" / "cut her hand badly". Kept narrow and
# body-part-anchored so ordinary breakage ("broke the iPad", "broke the lockbox")
# stays with the equipment and access routes.
_BODY_PARTS = (
    "arm|leg|wrist|ankle|collarbone|collar bone|rib|ribs|bone|finger|thumb|"
    "nose|jaw|hip|shoulder|knee|skull|neck|back"
)
_EMERGENCY_PATTERNS_EN = (
    re.compile(r"\bbroke\s+(?:their|his|her|my|a|an|the)?\s*(?:%s)\b" % _BODY_PARTS),
    re.compile(r"\b(?:cut|burned|burnt)\s+(?:their|his|her|my)\s+\w+\s+badly\b"),
    re.compile(r"\bpassed\s+out\b"),
    re.compile(r"\bfell\s+(?:down\s+)?(?:the\s+)?stairs\b"),
)


def is_medical_emergency(text: str) -> bool:
    """Whether ``text`` describes a person in immediate physical danger.

    Used as a pre-classification gate so an emergency can never be shadowed by a
    co-occurring operational keyword (a cardiac arrest during a power cut is
    still a cardiac arrest). Chinese terms are matched as substrings because CJK
    has no word boundaries; English terms are matched on word boundaries.
    """
    low = (text or "").lower()
    if _EMERGENCY_RE_EN.search(low):
        return True
    if any(pattern.search(low) for pattern in _EMERGENCY_PATTERNS_EN):
        return True
    return any(term in low for term in _EMERGENCY_TERMS_ZH)


# Ordered (scenario, keywords) rules. First hit wins. Safety is first so it can
# never be shadowed by a co-occurring cause keyword.
_RULES: List[Tuple[str, Tuple[str, ...]]] = [
    ("safety_or_emergency", (
        "安全", "危险", "emergency", "紧急", "evacuate", "疏散", "injury",
        "injured", "受伤", "fire", "火灾", "着火", "smoke", "冒烟", "晕倒",
        "faint", "passed out", "unconscious", "昏迷", "bleeding", "出血",
        "911", "报警", "medical emergency", "急救", "地震", "earthquake",
        "gas leak", "煤气", "hazard", "触电", "electric shock", "unsafe",
        "danger",
        # casual safety wording
        "got hurt", "someone got hurt", "someone hurt", "someone is hurt",
        "hurt", "water leak", "leaking water", "leak", "blood", "electrical hazard",
        "wire exposed", "exposed wire", "trip hazard", "有人受伤", "有人摔倒",
        "受伤了", "漏水", "水漏", "电线危险", "电线裸露", "流血", "安全隐患",
        "有危险", "冒火",
    )),
    ("electricity_outage", (
        "停电", "没电", "断电", "电断了", "跳闸", "power outage", "power's out",
        "power is out", "no power", "lost power", "电力", "电源没了", "电没了",
        "电跳了", "breaker tripped", "blackout", "power goes out",
        "power went out", "power go out", "no electricity", "breaker issue",
        "lights out", "电闸", "power still", "still no power",
        "still no electricity", "还是没电", "电还是没",
        # casual / bilingual
        "power out", "power's off", "power off", "outlet not working",
        "outlet dead", "no outlet", "socket not working", "plug not working",
        "插座没电", "插座坏", "没有电", "断电了", "停电了",
    )),
    ("internet_outage", (
        "没网", "断网", "网络", "网断了", "连不上网", "网卡", "wifi", "wi-fi",
        "internet down", "no internet", "no wifi", "network down",
        "internet outage", "internet is down", "classroom internet is down",
        "网络故障", "上不了网", "网络中断", "loading error", "加载不出来",
        "加载失败", "连接超时", "router", "platform not loading", "no network",
        "平台加载失败", "internet still", "wifi still", "wi-fi still",
        "network still", "platform still", "still no internet", "still no wifi",
        "还是没网", "网还是",
        # casual / bilingual
        "wifi down", "wi-fi down", "wifi broken", "wi-fi broken", "wifi not working",
        "website not loading", "website won't load", "website not opening",
        "site not loading", "platform down", "platform not opening", "can't load",
        "won't load", "page not loading", "网站打不开", "网站打不开了", "网站",
        "wifi坏了", "wi-fi坏了", "网坏了", "平台打不开", "平台打不开了", "打不开网页",
    )),
    ("venue_access_issue", (
        "门打不开", "进不去", "门禁", "access", "door", "key", "钥匙", "lock",
        "锁", "room unavailable", "教室进不去", "打不开门", "lockbox", "gate",
        "大门", "进不了", "无法进入", "can't get in", "cannot enter",
        "locked out", "找不到钥匙", "open the door", "门卡", "刷卡进不去",
        "passcode", "门密码", "房间密码", "door code", "gate code", "keypad",
        "wrong room", "wrong floor", "building entrance", "address mismatch",
        "门禁密码", "锁盒", "楼层不对", "房间不对", "地址不对",
        # casual / incomplete / bilingual access wording
        "door closed", "door won't open", "door wont open", "door does not open",
        "door doesn't open", "can't open door", "cant open door", "open door",
        "front door", "office door", "room locked", "suite locked", "keybox",
        "access code", "password", "what is the code", "what's the code",
        "how do i enter", "how to get in", "access issue", "entry issue",
        "let me in", "door won't unlock", "门锁了", "门关着", "怎么进门", "门口密码",
        "密码是多少", "门锁密码", "进门密码", "进门", "办公室门", "房间打不开",
        "门锁着", "分点进不去", "钥匙盒密码", "keybox password", "lockbox 密码",
        "钥匙盒", "刷卡", "开门",
    )),
    ("student_site_check", (
        "student quick check", "student quick readiness",
        "student quick class readiness", "quick class readiness check",
        "quick readiness check", "student site check", "student readiness check",
        "light user check", "light user report", "quick site report",
        "class readiness report", "readiness quick check",
        "can students do a quick check", "what should students check",
        "student report-only check", "student report only check",
        "学生快速检查", "学员快速检查", "学生站点检查", "学员站点检查",
        "快速课前检查", "快速上课准备检查", "学生可以检查什么",
        "学员可以检查什么", "学生只上报", "学员只上报",
    )),
    # Site Representative weekly inspection. Placed before smart_manikin_trouble-
    # shooting so an inspection question that also mentions "Smart Manikin" routes
    # here. Keywords are inspection-specific (the generic "网络/门禁/摄像头" terms
    # stay shadowed by the earlier outage/access rules on purpose).
    ("smart_manikin_site_inspection", (
        "巡检", "分点巡检", "每周巡检", "每周分点巡检表", "巡检前", "巡检后",
        "巡检拍照", "前照片", "后照片", "上传资料", "上传什么", "要上传", "耗材",
        "消毒", "器材摆放", "摆放位置", "不得维修", "不得拆卸", "可以修吗",
        "能修吗", "可以修", "设备坏", "site inspection", "weekly site check",
        "weekly site check report", "site representative", "smart manikin inspection",
        "before photo", "after photo", "pre-check", "post-check", "inspection photo",
        "upload materials", "equipment placement", "do not repair", "do not dismantle",
        "disinfect equipment", "consumables check", "inspection frequency",
        "现场检查", "现场要检查", "检查清单", "巡检检查", "site checklist",
        "site check items", "check items", "inspection", "inspect", "巡视",
        # Arrival / procedure / what-to-do phrasing routes here too (no need for
        # the word "inspection"/"巡检"). Phrases are specific enough not to steal
        # from instructor-no-show ("did not arrive") or class-cannot-start
        # ("students arrived").
        "when i arrive", "arrived at the site", "i arrived at", "arrival procedure",
        "opening procedure", "site procedure", "site rep procedure",
        "site representative procedure", "weekly check procedure",
        "smart manikin site procedure", "what do i check first",
        "what should i check first", "check first", "before i start",
        "start of inspection", "first thing to do", "first thing",
        "到场后", "到场流程", "专员到场", "到分点", "到店后", "到现场后",
        "开始前", "第一件事", "分点流程",
        # cleaning / supplies / consumables (site checklist items)
        "trash full", "trash", "empty trash", "no wipes", "out of wipes",
        "no gloves", "out of gloves", "supplies missing", "missing supplies",
        "supplies are missing", "supplies low",
        "restock", "dirty room", "room is dirty", "need disinfect", "need to clean",
        "mask adapter", "mask adaptor", "垃圾满了", "垃圾满", "倒垃圾", "没有湿巾",
        "没有手套", "耗材不够", "耗材没了", "补货", "房间很脏", "房间脏", "需要打扫",
        "面罩转接头",
        # equipment placement / layout
        "器材怎么摆", "怎么摆", "放哪里", "放哪儿", "放在哪", "ipad放哪", "aed放哪",
        "假人怎么摆", "where to put", "where should i put", "where does the ipad go",
        "where do the pads go", "setup layout", "station layout", "manikin layout",
        "how to set up the station", "how to arrange",
        # table / station pre-check ("what should be on the table")
        "on the table", "on the station", "what's on the table", "whats on the table",
        "what should be on the table", "what should be on the station", "table setup",
        "table pre-check", "table precheck", "station pre-check", "station precheck",
        "table/station", "table / station", "桌上", "桌面", "桌子", "训练站",
        "桌上应该有什么", "桌上有什么", "桌面上有什么", "站点桌面",
        "table looks wrong", "desk looks wrong", "table missing stuff",
        "what should be on the desk", "desk setup", "desk missing",
        "bvm missing", "bag-valve-mask missing", "bag valve mask missing",
        "breathing bag missing", "breathing bag thing missing",
        "i don't see the breathing bag", "pocket mask missing",
        # inspection order / sequence ("what order do I inspect")
        "what order", "in what order", "which order", "inspection order",
        "order do i inspect", "order to inspect", "inspect first", "sequence of",
        "巡检顺序", "检查顺序", "步骤顺序", "先检查什么", "顺序是什么", "按什么顺序",
    )),
    ("smart_manikin_troubleshooting", (
        "smart manikin", "manikin", "假人", "黑屏", "black screen", "blank screen",
        "蓝牙", "bluetooth", "平板", "tablet", "ipad", "pad ", "frozen", "freeze",
        "卡住", "死机", "屏幕", "aed pad", "pocket mask", "bvm", "完成截图",
        "completion photo", "completion screen", "won't connect", "wont connect",
        "无法连接", "掉线", "重启manikin", "training device", "练习设备", "教具",
        "all session done", "support@allcpr", "training receives no data",
        "support email", "connected but no data", "shows no data",
        "no data showing", "training shows no", "connected 但没数据", "训练没数据",
        "完成照片", "ipad打不开", "pad打不开", "ipad won't turn on",
        "ipad wont turn on", "ipad won't open", "ipad wont open",
        "pad not opening", "tablet won't turn on", "tablet wont turn on",
        "平板打不开", "平板开不了", "找不到房间", "找不到教室",
        "app restart", "lost progress", "忘记截图", "pass 界面",
        "source recorded fix does not work", "documented fix did not work",
        "fix did not work", "still not working", "修复无效", "还是不行",
        "试了没用", "插电还是连不上", "重启还是不行",
        # casual device / bluetooth / data / connection wording
        "ipad not working", "ipad dead", "ipad not turning on", "ipad not responding",
        "ipad frozen", "app black screen", "app黑屏", "launch app", "opens black",
        "black tab", "reload didn't work", "reload did not work", "reload not working",
        "camera permission denied", "browser permission denied", "camera blocked",
        "browser blocking camera", "browser is blocking the camera",
        "permission denied", "camera permission", "timer reset", "logout reset",
        "logged out", "unexpected logout", "unexpected reset", "reset to 45",
        "45 minutes", "timer went back",
        "平板没反应", "设备打不开", "设备没反应", "设备不工作", "设备黑屏",
        "can't pair", "cant pair", "can't connect", "cant connect", "won't pair",
        "connection failed", "device disconnected", "manikin not connected",
        "not paired", "pairing failed", "连接不上", "假人连接不上", "设备断开",
        "连不上", "配对失败", "断开连接", "training data missing", "no training data",
        "training no data", "no data on ipad", "设备没数据", "进度没保存",
        "progress not saved", "训练数据没了",
    )),
    ("instructor_no_show", (
        "老师没到", "老师没来", "老师还没到", "老师迟到", "老师缺席", "讲师没到",
        "讲师没来", "讲师迟到", "讲师缺席", "instructor no-show",
        "instructor no show", "instructor didn't show", "instructor absent",
        "instructor late", "instructor isn't here", "no instructor",
        "teacher no-show", "teacher didn't show", "instructor did not show",
        "teacher did not show", "teacher did not arrive", "teacher late",
        "teacher absent", "did not show up",
        # casual instructor wording
        "no teacher", "instructor hasn't arrived", "instructor hasnt arrived",
        # "has not shown up" / "never showed" phrasings staff actually type
        "hasn't shown up", "has not shown up", "hasnt shown up", "never showed up",
        "instructor hasn't shown", "teacher hasn't shown", "no show",
        "teacher hasn't arrived", "teacher hasnt arrived", "instructor not here",
        "teacher not here", "教练没来", "教练没到", "教练迟到", "教练缺席",
        "老师不在", "讲师不在", "没有老师", "没有讲师",
    )),
    ("student_checkin_issue", (
        "签到", "check-in", "checkin", "check in", "roster", "名单", "考勤",
        "student checkin", "学员名单", "学生名单", "报名名单", "sign-in",
        "签不了到", "签到不了", "attendance list", "名册", "签到表",
        "不在名单", "not on the roster", "not on roster", "class mismatch",
        "wrong class", "wrong class time", "wrong time", "wrong place",
        "wrong course", "course mismatch", "chose wrong course", "bls vs cpr",
        "走错班", "走错班级", "错班", "课程不匹配", "选错课", "选错课程",
        "走错时间", "走错地点", "走错教室", "wrong location",
        "student not found", "duplicate student", "cpr vs bls", "名单找不到",
        "can't find them", "cannot find them", "can't find the student",
        "cant find student", "registered but not listed", "找不到学员",
        "时间不对", "地点不对",
        # casual roster / wrong-course wording
        "chose wrong class", "picked wrong course", "picked wrong class",
        "student picked wrong", "wrong course type", "in wrong course",
        "not their class", "roster doesn't match", "roster does not match",
        "name missing", "name not on list", "can't find student", "cant find student",
        "student not on list", "registration not showing", "not registered showing",
        "选错时间", "不是这个班", "不是这个课", "名单不匹配", "找不到名字",
        "名单没有", "名单上没有", "报名没显示", "报名没有显示", "名字不在",
    )),
    ("completion_or_certificate_issue", (
        "completion", "certificate", "证书", "不计分", "没完成", "完课", "结业",
        "证书没", "未发证", "没拿到证书", "completion record", "完课记录",
        "completion status", "没出证", "证没出", "没收到证书",
        "certification not", "didn't pass", "没通过记录",
        # casual certificate / completion-record wording
        "cert", "cert missing", "cert not received",
        "certificate missing", "certificate wrong name", "wrong name on certificate",
        "didn't receive certificate", "did not receive certificate",
        "certificate not received", "certificate not generated", "no certificate",
        "need completion proof", "completion proof", "completion not showing",
        "completion not showing up", "score not showing", "grade not showing",
        "证书没收到", "证书名字错", "证书写错", "完课证明", "证书没有出来",
        "证书出不来", "成绩没有显示", "成绩不显示", "没有证书", "完成记录没了",
    )),
    ("class_cannot_start", (
        "课程无法开始", "class cannot start", "can't start class",
        "cannot start the class", "class can't begin", "students arrived",
        "学生到了", "学生已到", "无法开课", "开不了课", "课开不了", "上不了课",
        "课程开始不了", "课程不能开始", "课没法开始",
        # casual class-start wording
        "student can't start", "student cannot start", "students can't start",
        "students cannot start", "student can't start class",
        "student cannot start class",
        "students waiting", "students are waiting", "class can't run",
        "class cannot run", "can't run class", "cannot run the class",
        "class delayed", "学员在等", "学员在等待", "学生在等", "不能上课",
        "无法上课", "课上不了",
    )),
    ("incident_report", (
        "incident report", "事故记录", "现场报告", "汇报模板", "incident log",
        "事件记录", "事件报告", "写报告", "报告模板", "incident form",
        "事故报告", "现场记录", "如何记录事件", "怎么写报告", "write report",
        "create incident summary", "report template", "生成报告",
        # casual report / camera-monitoring wording (document + escalate to ALLCPR)
        "what should i report", "need to report", "need escalation note",
        "record the issue", "log the issue", "需要报告", "记录问题", "怎么记录",
        "怎么上报事件", "camera offline", "camera not working", "camera down",
        "camera is down", "video not showing", "no video", "monitor offline",
        "cctv offline", "摄像头离线", "摄像头坏了", "摄像头不工作", "摄像头掉线",
        "监控看不到", "监控离线", "监控坏了", "看不到监控",
    )),
    ("course_type_recommendation", (
        "aha bls", "arc bls", "arc cpr", "red cross", "course type",
        "which course", "课程类型", "推荐课程", "course recommendation",
        "bls or cpr", "bls 还是", "cpr 还是", "适合 aha", "还是 red cross",
        "哪种课程", "什么课程", "aha or", "应该开 bls", "应该开 cpr", "brand",
    )),
    ("zip_site_evaluation", (
        "适合开点", "should we open", "should i open", "open site in",
        "evaluate this zip", "evaluate site", "this zip", "this city",
        "这个 zip", "这个zip", "这个区域", "这个城市", "适合在", "potential of",
        "high potential", "邮编", "值不值得开", "适合不适合",
    )),
    ("smart_manikin_new_site_assessment", (
        "new site assessment", "new-site assessment", "smart manikin new site assessment",
        "site assessment form", "field assessment form", "field assessment",
        "site visit assessment", "visit assessment", "site visit form",
        "l1 site collection", "visit list confirmation", "analysis sheet",
        "bd review", "virtual course site test", "virtual course & site test",
        "management approval", "pre-open acceptance", "pre open acceptance",
        "site scoring bands", "hard elimination", "hard elimination conditions",
        "opening date official ad launch", "equipment purchase renovation prep",
        "新点评估", "新站点评估", "现场考察表", "实地考察", "场地评估表",
        "场地考察", "站点评估", "管理层审批", "开业前验收", "硬性淘汰",
        "淘汰条件", "分析表", "bd复核", "bd review",
    )),
    ("site_opening_reference", (
        "开点", "选址", "new site", "site opening", "site selection", "开新点",
        "新点", "开店", "新地点", "选点", "拓店", "开发场地", "开点流程",
        "怎么开点", "选址评分",
        "open center", "open a center", "open the center", "opening center",
        "center opening", "open cetner", "open a cetner", "opening cetner",
        "open location", "open a location", "open new location",
        "open a new location", "new location opening", "location opening",
        "open location center", "open training center", "open a training center",
        "open cpr center", "open cpr training center", "how to open a center",
        "how to open center", "how to open a training center",
        "center sop", "center opening sop", "location opening sop",
        "开中心", "开培训中心", "开新中心", "开新地点", "开场地",
    )),
    ("dashboard_metric_explanation", (
        "dashboard", "看板", "仪表盘", "means", "what does", "什么意思", "怎么看",
        "怎么理解", "how to read", "opportunity score", "validation confidence",
        "historical confidence", "data completeness", "healthcare density",
        "population density", "metric", "指标", "score mean", "分数是什么",
        "这个分数", "explain the", "modeled score", "how to use the dashboard",
    )),
    ("business_trip_process", (
        "business trip", "short term business trip", "trip request",
        "trip approval", "pre-trip checklist", "pre trip checklist",
        "daily log/evidence", "daily log", "trip report", "expense package",
        "travel expense", "travel reimbursement", "mileage reimbursement",
        "mileage policy", "mileage", "reimbursed mileage", "reimburse mileage",
        "reimbursed for mileage", "get reimbursed for mileage",
        "get reimbursed over mileage", "paid back for driving",
        "paid back for driving miles", "driving miles", "eligible miles",
        "per mile", "ramp", "submit via ramp", "submit expenses",
        "reimburse me for driving", "road mileage", "site visit expense",
        "差旅", "出差", "差旅报销", "出差报销", "里程报销", "报销里程",
        "里程费", "路费报销", "开车报销", "报销路费", "报销油费",
        "费用包", "报销包", "出差申请", "出差报告", "差旅申请",
    )),
    ("escalation_guidance", (
        "升级", "escalate", "escalation", "上报", "主管", "supervisor", "工程师",
        "engineer", "vendor", "厂商", "supplier", "场地方", "landlord", "refund",
        "退款", "退费", "reschedule", "改期", "cancel", "cancellation", "取消",
        "compensation", "补偿", "class continuation", "是否继续上课", "lease", "租约", "租赁",
        "deposit", "押金", "payment", "付款", "invoice", "policy", "政策",
        "legal", "法律", "compliance", "合规", "insurance", "保险", "complaint",
        "投诉", "找谁", "who to contact", "联系谁", "when to escalate",
        "什么时候升级", "什么时候上报",
        # casual refund / reschedule / cancel / compensation wording (approval req.)
        "money back", "wants money back", "want a refund", "wants a refund",
        "refund request", "get a refund", "change date", "change the date",
        "change time", "move the class", "credit", "give credit", "make up class",
        "退钱", "要退钱", "想退款", "改时间", "改课", "改课时间", "换时间",
        "取消课程", "赔偿", "补课",
    )),
    # --- legacy site-intelligence labels (kept for backward compatibility) ---
    ("competitor_analysis", (
        "competitor", "competition", "competitive", "竞争", "对手", "竞争对手",
        "competitor density", "竞争密度", "saturation", "饱和", "市场竞争",
        "competition gap",
    )),
    ("missing_data_troubleshooting", (
        "missing", "缺失", "no data", "not available", "没有数据", "数据缺失",
        "找不到数据", "data not provided", "lacking data", "empty data", "缺数据",
        "enrichment missing", "missing enrichment", "数据没有", "no enrichment",
    )),
    ("enrichment_data_check", (
        "enrichment", "enriched", "enrich", "富集", "11 categories",
        "places categories", "enrichment data", "enrichment categories",
        "category coverage", "数据富集",
    )),
    ("improvement_optimization", (
        "improve", "improvement", "optimize", "optimization", "优化", "改进",
        "post-launch", "post launch", "weekly review", "underperform",
        "under-perform", "表现不好", "scale", "扩张", "做得更好", "提升",
        "iterate", "review cycle", "复盘",
    )),
    ("sop_training", (
        "how to use", "怎么用", "如何使用", "教我", "teach me", "onboarding",
        "get started", "getting started", "new specialist", "新专员",
        "工作流程", "sop", "标准流程", "使用说明", "怎么操作", "如何操作",
        # Section 3 "Core Safety Rules" — the rules that apply to every chapter.
        # These had no route at all: the questions below returned "unknown" with
        # zero steps even though the seven rules ship in the SOP extraction.
        "core rules", "core rule", "core safety rules", "core field rules",
        "safety rules", "safety rule",
        "ground rules", "basic rules", "the rules", "what should i never do",
        "what am i not allowed to do", "what i cant do", "never do",
        "not allowed to do", "dos and donts", "do and dont",
        "核心规则", "基本规则", "核心守则", "总则", "我不能做什么",
        "不能做什么", "哪些不能做", "禁止做什么", "注意事项",
    )),
    ("site_operations_general", (
        "管点", "site operations", "site ops", "站点运营", "运营", "现场管理",
        "site management", "管理站点", "日常运营", "站点管理", "on-site",
        "现场", "before class", "课前", "site readiness", "课前检查",
        "站点检查", "before-class",
    )),
]


# --- Query normalization ------------------------------------------------------
# The rules are substring matches against literal keywords, so a keyword written
# as "can't find student" simply did not fire for "cannot find student" or
# "cant find student" — three spellings of one sentence, two of which fell all
# the way through to ``unknown``. Staff type all three, plus curly apostrophes
# from phone keyboards.
#
# Both the question and the keywords go through ``_normalize`` before matching,
# so the transformation is symmetric and cannot invent a match that the raw
# keyword would not also produce.
_CONTRACTIONS: Tuple[Tuple[str, str], ...] = (
    ("cannot", "cant"), ("can not", "cant"),
    ("will not", "wont"), ("would not", "wouldnt"),
    ("does not", "doesnt"), ("do not", "dont"), ("did not", "didnt"),
    ("has not", "hasnt"), ("have not", "havent"), ("had not", "hadnt"),
    ("is not", "isnt"), ("are not", "arent"), ("was not", "wasnt"),
    ("were not", "werent"), ("should not", "shouldnt"), ("could not", "couldnt"),
)


def _normalize(text: str) -> str:
    """Lowercase, fold apostrophe variants, and collapse negation spellings.

    ``"The instructor hasn't arrived"``, ``"the instructor has not arrived"`` and
    ``"the instructor hasnt arrived"`` all become the same string, so one keyword
    covers every spelling staff actually type.
    """
    low = (text or "").lower()
    # Curly/typographic apostrophes from phone keyboards, then drop apostrophes
    # entirely so "can't" and "cant" converge.
    for ch in ("’", "ʼ", "‘", "`"):
        low = low.replace(ch, "'")
    low = low.replace("'", "")
    for spelled, collapsed in _CONTRACTIONS:
        low = low.replace(spelled, collapsed)
    return " ".join(low.split())


# Matching is substring-based, which is right for CJK and for multi-word English
# phrases but wrong for a handful of short ASCII terms that live inside ordinary
# words. "checkin" matched "just CHECKINg, am I allowed to..." and answered a
# policy question with the roster checklist; "cert" matches "certain". These
# specific terms must land on a word boundary. The set is deliberately tiny and
# explicit — a blanket word-boundary rule would break the many keywords that are
# intended as prefixes ("inspect" matching "inspection").
_BOUNDARY_SENSITIVE: Tuple[str, ...] = ("checkin", "check in", "cert", "leak", "hurt")
_BOUNDARY_RE = {
    term: re.compile(r"\b%s\b" % re.escape(term)) for term in _BOUNDARY_SENSITIVE
}


def _keyword_hits(keyword: str, text: str) -> bool:
    """Whether ``keyword`` occurs in ``text`` (word-bounded for ambiguous terms)."""
    matcher = _BOUNDARY_RE.get(keyword)
    if matcher is not None:
        return matcher.search(text) is not None
    return keyword in text


# Keywords normalized once at import so per-request matching stays a plain
# substring test (no regex compilation, no per-call allocation).
_RULES_NORMALIZED: List[Tuple[str, Tuple[str, ...]]] = [
    (scenario, tuple(_normalize(kw) for kw in keywords))
    for scenario, keywords in _RULES
]

# New-site development shares the bare token "smart manikin" with the device
# troubleshooting rule, which is listed first — so "smart manikin new site
# assessment" (the literal name of the SOP) routed to device troubleshooting and
# could never reach its own chapter. These markers name the development flow
# unambiguously; a device symptom in the same sentence still wins below.
_NEW_SITE_MARKERS: Tuple[str, ...] = (
    "new site assessment", "site assessment", "new site", "new location",
    "open a new site", "site scoring", "选址", "新地点", "新场地", "新分点",
    "新点", "场地考察", "现场考察",
)
# Only reroute when the sentence is explicitly about a Smart Manikin site, so
# generic "where should we open a new center" questions stay with the
# site-opening / ZIP-evaluation references that own them.
_SMART_MANIKIN_MARKERS: Tuple[str, ...] = ("smart manikin", "smartmanikin", "假人")
_DEVICE_SYMPTOM_MARKERS: Tuple[str, ...] = (
    "bluetooth", "black screen", "wont charge", "not charging", "battery",
    "wont connect", "cant connect", "frozen", "crash", "没电", "黑屏", "连不上",
)


def classify(question: str, context: Optional[Dict[str, Any]] = None) -> str:
    """Return the best scenario label for ``question`` (+ optional ``context``).

    Deterministic, ordered keyword matching. Falls back to ``"unknown"``. If the
    question carries no useful keyword but ``context`` names a ZIP/city, lean
    toward ``zip_site_evaluation`` rather than ``unknown``.
    """
    # ``text`` is normalized (apostrophes folded, negations collapsed) so every
    # spelling of a contraction hits the same keyword. See ``_normalize``.
    text = _normalize(question)
    # Life safety outranks every other route, including the device/access
    # pre-checks below — a medical emergency during an outage is still a medical
    # emergency. See ``is_medical_emergency`` for why this gate exists.
    if is_medical_emergency(text):
        return "safety_or_emergency"
    if any(term in text for term in ("wifi password", "wi-fi password", "wifi passcode", "wi-fi passcode")):
        return "venue_access_issue"
    # A camera that has dropped off the network is a site-monitoring incident,
    # not a device-session problem. The English wording already routed correctly;
    # the Chinese "摄像头掉线" was shadowed by the device rule's "摄像头" token.
    if "camera offline" in text or "摄像头掉线" in text or "摄像头离线" in text:
        return "incident_report"
    # A browser/permission camera problem is the Smart Manikin device flow, and
    # must win before the venue-access rule ("lock" would substring-match
    # "blocking"/"blocked") and the incident-report camera-monitoring rule.
    if "camera" in text and (
        "browser" in text or "permission" in text or "浏览器" in text or "blocked" in text
    ):
        return "smart_manikin_troubleshooting"
    # "APP won't load" is the device flow (ICPIS §8), not an internet outage —
    # the outage rule's generic "won't load" would otherwise steal it. Website /
    # platform loading stays with the internet rule.
    if "app" in text and any(t in text for t in ("won't load", "wont load", "not loading", "won't open", "wont open", "打不开")) and "website" not in text:
        return "smart_manikin_troubleshooting"
    # New-site development beats device troubleshooting on the shared "smart
    # manikin" token — but only when no device symptom is present, so "the smart
    # manikin at the new site wont connect" stays a device problem.
    if (
        any(marker in text for marker in _SMART_MANIKIN_MARKERS)
        and any(marker in text for marker in _NEW_SITE_MARKERS)
        and not any(symptom in text for symptom in _DEVICE_SYMPTOM_MARKERS)
    ):
        return "smart_manikin_new_site_assessment"

    matched = ""
    for scenario, keywords in _RULES_NORMALIZED:
        for kw in keywords:
            if _keyword_hits(kw, text):
                matched = scenario
                break
        if matched:
            break

    # Disambiguate a *device* battery/charge problem (e.g. "iPad 没电",
    # "平板没电", "manikin won't charge") from a *building* power/internet
    # outage — the outage rule also matches the broad "没电". Only override when
    # the outage rules claimed it (or nothing did); safety/access still win.
    if matched in ("", "electricity_outage", "internet_outage"):
        device_words = ("ipad", "i pad", "tablet", "平板", "假人", "manikin", "smart manikin")
        battery_words = (
            "no battery", "battery", "won't charge", "wont charge", "not charging",
            "won't power on", "wont power on", "no power", "not turning on",
            "won't turn on", "wont turn on", "dead", "没电", "电量", "充电",
            "充不进", "没充电",
        )
        if any(d in text for d in device_words) and any(b in text for b in battery_words):
            return "smart_manikin_troubleshooting"
    if matched:
        return matched

    ctx = context or {}
    if any(ctx.get(k) for k in ("zip", "city")):
        return "zip_site_evaluation"
    return "unknown"


def requires_review(scenario: str) -> bool:
    """Whether a scenario always needs human review regardless of confidence."""
    return scenario in ALWAYS_REVIEW
