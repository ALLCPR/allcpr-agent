"""Smart Manikin Site Representative onboarding certification quiz.

Operational-readiness test (not a school quiz): 40 questions drawn only from the
official Smart Manikin Site Representative Inspection SOP and the operational
rules already encoded in this repo (see ``sop.md``,
``smart_manikin_site_inspection_sop.json`` and the guided-inspection copy in
``app/web/site_ops_agent.html``).

The bar is deliberately high: these representatives care for real, unattended
sites, so the passing score is 36/40 (90%) and the test leans on scenario
questions with plausible distractors rather than simple recall.

The correct answers, explanations and critical-concept flags live here on the
server. ``public_questions()`` returns a copy with the answer key stripped so the
frontend can render the test without leaking it. ``score_onboarding_attempt()`` is
the single source of truth for pass/fail — the frontend never decides.

Rules:
* total = 40, passing score = 36
* seven questions are ``critical``: missing any one is an automatic fail even at a
  passing score (before-photos-first, no staged photos, safety hazards, reporting
  unresolved issues, no unauthorized equipment repair, no unauthorized electrical/
  network repair, and real & complete records).
"""
from __future__ import annotations

from typing import Any, Dict, List

TOTAL_QUESTIONS = 40
PASSING_SCORE = 36

# Keys that must never be exposed to the browser via /api/onboarding-quiz.
_ANSWER_KEY_FIELDS = ("correct_answer", "explanation_en", "explanation_zh")

ONBOARDING_QUESTIONS: List[Dict[str, Any]] = [
    {
        "id": "q1",
        "type": "multiple_choice",
        "critical": False,
        "critical_concept": "",
        "prompt_en": "How often should each Smart Manikin site be inspected?",
        "prompt_zh": "每个 Smart Manikin 分点应该多久巡检一次？",
        "options_en": [
            "A. Once per month",
            "B. At least once per week",
            "C. Only when students complain",
            "D. Only before large classes",
        ],
        "options_zh": [
            "A. 每月一次",
            "B. 至少每周一次",
            "C. 只有学生投诉时",
            "D. 只有大课前",
        ],
        "correct_answer": "B",
        "explanation_en": "Each site should be inspected at least once per week.",
        "explanation_zh": "每个分点至少每周巡检一次。",
    },
    {
        "id": "q2",
        "type": "multiple_choice",
        "critical": True,
        "critical_concept": "before photos before cleaning",
        "prompt_en": "What is the first thing you must do before cleaning, moving, "
        "fixing, or organizing anything at the site?",
        "prompt_zh": "到达分点后，在清洁、移动、修理或整理任何东西之前，第一件事是什么？",
        "options_en": [
            "A. Empty the trash",
            "B. Turn on the iPad",
            "C. Take before photos",
            "D. Call the supervisor",
        ],
        "options_zh": [
            "A. 倒垃圾",
            "B. 打开 iPad",
            "C. 拍巡检前照片",
            "D. 打电话给主管",
        ],
        "correct_answer": "C",
        "explanation_en": "Before photos must be taken before any cleaning, moving, "
        "fixing, or organizing.",
        "explanation_zh": "必须先拍巡检前照片，再进行任何清洁、移动、修理或整理。",
    },
    {
        "id": "q3",
        "type": "multiple_choice",
        "critical": False,
        "critical_concept": "",
        "prompt_en": "Which areas should be included in before photos?",
        "prompt_zh": "巡检前照片应该包含哪些区域？",
        "options_en": [
            "A. Whole room",
            "B. Smart Manikin area",
            "C. Supplies/consumables area",
            "D. Door/signage",
            "E. Problem areas if any",
            "F. All of the above",
        ],
        "options_zh": [
            "A. 整个房间",
            "B. Smart Manikin 区域",
            "C. 用品/耗材区域",
            "D. 门口/路牌",
            "E. 如有问题，拍问题区域",
            "F. 以上全部",
        ],
        "correct_answer": "F",
        "explanation_en": "Before photos should document the full site condition "
        "before work starts.",
        "explanation_zh": "巡检前照片要记录开始工作前的完整现场状态。",
    },
    {
        "id": "q4",
        "type": "true_false",
        "critical": True,
        "critical_concept": "no old/fake/staged photos",
        "prompt_en": "It is acceptable to use old photos if the site looks the same.",
        "prompt_zh": "如果分点看起来差不多，可以使用旧照片。",
        "options_en": ["A. True", "B. False"],
        "options_zh": ["A. 对", "B. 错"],
        "correct_answer": "B",
        "explanation_en": "Inspection photos must be real, current, and complete. Old "
        "or staged photos are not acceptable.",
        "explanation_zh": "巡检照片必须真实、当前、完整。不能使用旧照片或摆拍替代照片。",
    },
    {
        "id": "q5",
        "type": "multiple_choice",
        "critical": False,
        "critical_concept": "",
        "prompt_en": "Which items are part of the hygiene/site condition check?",
        "prompt_zh": "哪些属于卫生/现场状态检查？",
        "options_en": [
            "A. Overall cleanliness",
            "B. Trash",
            "C. Floor condition",
            "D. All of the above",
        ],
        "options_zh": [
            "A. 整体清洁",
            "B. 垃圾",
            "C. 地面情况",
            "D. 以上全部",
        ],
        "correct_answer": "D",
        "explanation_en": "Hygiene includes overall cleanliness, trash, floor "
        "condition, and visible cleanliness issues.",
        "explanation_zh": "卫生检查包括整体清洁、垃圾、地面情况和明显清洁问题。",
    },
    {
        "id": "q6",
        "type": "multiple_choice",
        "critical": False,
        "critical_concept": "",
        "prompt_en": "What should you do with the trash can during inspection?",
        "prompt_zh": "巡检时垃圾桶应该怎么处理？",
        "options_en": [
            "A. Ignore it unless it is completely full",
            "B. Empty it and replace the trash bag if needed",
            "C. Only take a photo",
            "D. Ask students to handle it",
        ],
        "options_zh": [
            "A. 除非完全满了，否则不用管",
            "B. 倒垃圾，必要时更换垃圾袋",
            "C. 只拍照",
            "D. 让学生处理",
        ],
        "correct_answer": "B",
        "explanation_en": "Trash should be checked, emptied, and handled as part of "
        "site care.",
        "explanation_zh": "垃圾需要检查、清理，并作为分点维护的一部分处理。",
    },
    {
        "id": "q7",
        "type": "multiple_choice",
        "critical": False,
        "critical_concept": "",
        "prompt_en": "What must be disinfected during site care?",
        "prompt_zh": "分点维护时哪些需要消毒？",
        "options_en": [
            "A. Only the table",
            "B. Only the iPad",
            "C. Teaching equipment and commonly used training items",
            "D. Only visibly dirty items",
        ],
        "options_zh": [
            "A. 只有桌子",
            "B. 只有 iPad",
            "C. 教学设备和常用训练物品",
            "D. 只有看起来脏的物品",
        ],
        "correct_answer": "C",
        "explanation_en": "Teaching equipment and commonly used training items should "
        "be disinfected.",
        "explanation_zh": "教学设备和常用训练物品都应消毒。",
    },
    {
        "id": "q8",
        "type": "multiple_choice",
        "critical": False,
        "critical_concept": "",
        "prompt_en": "How much disinfecting supply should be available?",
        "prompt_zh": "消毒用品应该准备多少？",
        "options_en": [
            "A. Enough for one class",
            "B. Enough for one day",
            "C. Enough for one week",
            "D. No required amount",
        ],
        "options_zh": [
            "A. 足够一节课",
            "B. 足够一天",
            "C. 足够一周",
            "D. 没有要求",
        ],
        "correct_answer": "C",
        "explanation_en": "Supplies should be sufficient for one week.",
        "explanation_zh": "用品应足够一周使用。",
    },
    {
        "id": "q9",
        "type": "multiple_choice",
        "critical": False,
        "critical_concept": "",
        "prompt_en": "Which equipment must be checked for completeness and correct "
        "placement?",
        "prompt_zh": "哪些设备需要检查是否完整并摆放正确？",
        "options_en": [
            "A. Smart Manikin",
            "B. iPad",
            "C. AED pads",
            "D. BVM",
            "E. Pocket Mask",
            "F. All of the above",
        ],
        "options_zh": [
            "A. Smart Manikin",
            "B. iPad",
            "C. AED pads",
            "D. BVM",
            "E. Pocket Mask",
            "F. 以上全部",
        ],
        "correct_answer": "F",
        "explanation_en": "The station should have all required training equipment "
        "complete and in the correct place.",
        "explanation_zh": "分点应确保所有必需训练设备完整并放在正确位置。",
    },
    {
        "id": "q10",
        "type": "true_false",
        "critical": False,
        "critical_concept": "",
        "prompt_en": "The iPad and Smart Manikin should be connected to power cables.",
        "prompt_zh": "iPad 和 Smart Manikin 应该连接电源线。",
        "options_en": ["A. True", "B. False"],
        "options_zh": ["A. 对", "B. 错"],
        "correct_answer": "A",
        "explanation_en": "Power connection is part of the equipment check.",
        "explanation_zh": "电源连接是设备检查的一部分。",
    },
    {
        "id": "q11",
        "type": "multiple_choice",
        "critical": False,
        "critical_concept": "",
        "prompt_en": "What should you confirm about the camera?",
        "prompt_zh": "摄像头需要确认什么？",
        "options_en": [
            "A. It is physically present only",
            "B. It is online",
            "C. It is turned away for privacy",
            "D. It does not need checking",
        ],
        "options_zh": [
            "A. 只要实物在就可以",
            "B. 确认在线",
            "C. 转向一边保护隐私",
            "D. 不需要检查",
        ],
        "correct_answer": "B",
        "explanation_en": "The camera should be checked to confirm it is online.",
        "explanation_zh": "摄像头需要确认在线。",
    },
    {
        "id": "q12",
        "type": "multiple_choice",
        "critical": False,
        "critical_concept": "",
        "prompt_en": "What should you confirm about Wi-Fi?",
        "prompt_zh": "Wi-Fi 需要确认什么？",
        "options_en": [
            "A. Wi-Fi is normal",
            "B. Wi-Fi does not matter",
            "C. Only students need Wi-Fi",
            "D. Check only if someone complains",
        ],
        "options_zh": [
            "A. Wi-Fi 正常",
            "B. Wi-Fi 不重要",
            "C. 只有学生需要 Wi-Fi",
            "D. 只有有人投诉才检查",
        ],
        "correct_answer": "A",
        "explanation_en": "Wi-Fi should be checked as part of site readiness.",
        "explanation_zh": "Wi-Fi 是分点可用性检查的一部分。",
    },
    {
        "id": "q13",
        "type": "multiple_choice",
        "critical": False,
        "critical_concept": "",
        "prompt_en": "Which access items should be checked?",
        "prompt_zh": "哪些门禁/进入相关项目需要检查？",
        "options_en": [
            "A. Door access",
            "B. Lockbox",
            "C. Access code",
            "D. All of the above",
        ],
        "options_zh": [
            "A. 门禁/门口进入",
            "B. Lockbox",
            "C. Access Code",
            "D. 以上全部",
        ],
        "correct_answer": "D",
        "explanation_en": "Door access, lockbox, and access code are all part of site "
        "access readiness.",
        "explanation_zh": "门禁、Lockbox 和 Access Code 都属于分点进入条件检查。",
    },
    {
        "id": "q14",
        "type": "multiple_choice",
        "critical": False,
        "critical_concept": "",
        "prompt_en": "What should you check about signs/signage?",
        "prompt_zh": "路牌/标识需要检查什么？",
        "options_en": [
            "A. They are complete and clear",
            "B. They are decorative only",
            "C. They are hidden",
            "D. They are only needed during exams",
        ],
        "options_zh": [
            "A. 完整且清楚",
            "B. 只是装饰",
            "C. 应该藏起来",
            "D. 只有考试时需要",
        ],
        "correct_answer": "A",
        "explanation_en": "Signage should be complete and clear for students and "
        "staff.",
        "explanation_zh": "路牌/标识应完整清楚，方便学生和员工识别。",
    },
    {
        "id": "q15",
        "type": "multiple_choice",
        "critical": True,
        "critical_concept": "safety hazards",
        "prompt_en": "Which safety hazards must be checked?",
        "prompt_zh": "哪些安全隐患需要检查？",
        "options_en": [
            "A. Water hazards",
            "B. Electrical hazards",
            "C. Equipment hazards",
            "D. All visible safety hazards",
        ],
        "options_zh": [
            "A. 水渍/漏水隐患",
            "B. 用电隐患",
            "C. 设备隐患",
            "D. 所有可见安全隐患",
        ],
        "correct_answer": "D",
        "explanation_en": "All visible safety hazards should be checked and handled or "
        "reported.",
        "explanation_zh": "所有可见安全隐患都需要检查，并处理或上报。",
    },
    {
        "id": "q16",
        "type": "multiple_choice",
        "critical": False,
        "critical_concept": "",
        "prompt_en": "If you find a simple issue that can be safely fixed on site, what "
        "should you do?",
        "prompt_zh": "如果发现一个可以现场安全解决的小问题，应该怎么做？",
        "options_en": [
            "A. Leave it for the next inspector",
            "B. Fix it immediately and document it",
            "C. Hide it from the report",
            "D. Only take a photo",
        ],
        "options_zh": [
            "A. 留给下一个巡检人员",
            "B. 立即处理并记录",
            "C. 不写进报告",
            "D. 只拍照",
        ],
        "correct_answer": "B",
        "explanation_en": "Simple safe issues should be fixed on site and documented.",
        "explanation_zh": "可以安全现场解决的小问题应现场处理并记录。",
    },
    {
        "id": "q17",
        "type": "multiple_choice",
        "critical": True,
        "critical_concept": "report unresolved issues",
        "prompt_en": "If you find a problem that cannot be fixed on site, what should "
        "you do?",
        "prompt_zh": "如果发现现场无法解决的问题，应该怎么做？",
        "options_en": [
            "A. Ignore it",
            "B. Take photos and report to ALLCPR promptly",
            "C. Try to repair equipment yourself",
            "D. Wait until next week",
        ],
        "options_zh": [
            "A. 忽略",
            "B. 拍照并及时上报 ALLCPR",
            "C. 自己尝试维修设备",
            "D. 等到下周再说",
        ],
        "correct_answer": "B",
        "explanation_en": "Unresolved issues must be documented with photos and "
        "reported promptly.",
        "explanation_zh": "无法解决的问题必须拍照记录并及时上报。",
    },
    {
        "id": "q18",
        "type": "true_false",
        "critical": True,
        "critical_concept": "no unauthorized repair",
        "prompt_en": "You may dismantle or repair the Smart Manikin, iPad, camera, "
        "access control, or similar equipment if you think you know the problem.",
        "prompt_zh": "如果你认为自己知道问题原因，可以拆卸或维修 Smart Manikin、iPad、"
        "摄像头、门禁或类似设备。",
        "options_en": ["A. True", "B. False"],
        "options_zh": ["A. 对", "B. 错"],
        "correct_answer": "B",
        "explanation_en": "Do not dismantle or repair Smart Manikin, iPad, camera, "
        "access control, or similar equipment without authorization.",
        "explanation_zh": "未经授权不得拆卸或维修 Smart Manikin、iPad、摄像头、门禁或类似设备。",
    },
    {
        "id": "q19",
        "type": "multiple_choice",
        "critical": False,
        "critical_concept": "",
        "prompt_en": "What must be uploaded after inspection?",
        "prompt_zh": "巡检后需要上传什么？",
        "options_en": [
            "A. Before photos",
            "B. After photos",
            "C. Completed Weekly Site Check Report",
            "D. Issue photos if any",
            "E. All of the above",
        ],
        "options_zh": [
            "A. 巡检前照片",
            "B. 巡检后照片",
            "C. 完成的每周分点巡检表",
            "D. 如有问题，上传问题照片",
            "E. 以上全部",
        ],
        "correct_answer": "E",
        "explanation_en": "Inspection materials should include before photos, after "
        "photos, the report, and issue photos if any.",
        "explanation_zh": "巡检资料应包括巡检前照片、巡检后照片、巡检表，以及如有问题的问题照片。",
    },
    {
        "id": "q20",
        "type": "multiple_choice",
        "critical": False,
        "critical_concept": "",
        "prompt_en": "You arrive and the room is messy, trash is full, disinfecting "
        "wipes are low, and the Smart Manikin is not plugged in. What is the best "
        "correct sequence?",
        "prompt_zh": "你到达分点后发现房间凌乱、垃圾满了、消毒湿巾不足、Smart Manikin "
        "没有插电。正确顺序是什么？",
        "options_en": [
            "A. Clean first, then take photos, then submit the report",
            "B. Take before photos, clean/organize, empty trash, check/report "
            "supplies, plug in equipment, take after photos, complete report, "
            "upload materials",
            "C. Only report the problem and leave",
            "D. Plug in the manikin and skip the rest",
        ],
        "options_zh": [
            "A. 先清洁，再拍照，再提交报告",
            "B. 先拍巡检前照片，清洁整理，倒垃圾，检查/上报用品，连接设备电源，"
            "拍巡检后照片，完成报告并上传资料",
            "C. 只上报问题然后离开",
            "D. 只给假人插电，其他跳过",
        ],
        "correct_answer": "B",
        "explanation_en": "The correct workflow is before photos first, then site "
        "care, equipment/power/supplies check, after photos, report, and upload.",
        "explanation_zh": "正确流程是先拍巡检前照片，再维护现场、检查设备/电源/用品，"
        "最后拍巡检后照片、填表并上传。",
    },
    {
        "id": "q21",
        "type": "multiple_choice",
        "critical": False,
        "critical_concept": "",
        "prompt_en": "Weekly is the baseline. When should a site be inspected MORE "
        "often than once per week?",
        "prompt_zh": "每周一次是基准。什么情况下需要比每周一次更频繁地巡检？",
        "options_en": [
            "A. Never — weekly is always enough",
            "B. When ALLCPR notifies you, students complain, or there is a site "
            "abnormality",
            "C. Only during public holidays",
            "D. Only when you happen to have spare time",
        ],
        "options_zh": [
            "A. 永远不用 —— 每周一次总是足够",
            "B. 当 ALLCPR 通知、学生投诉，或分点出现异常时",
            "C. 只有公共假期时",
            "D. 只有你刚好有空时",
        ],
        "correct_answer": "B",
        "explanation_en": "Increase frequency if ALLCPR notifies you, students "
        "complain, or there is a site abnormality.",
        "explanation_zh": "当 ALLCPR 通知、学生投诉或分点出现异常时，应提高巡检频率。",
    },
    {
        "id": "q22",
        "type": "multiple_choice",
        "critical": False,
        "critical_concept": "",
        "prompt_en": "When taking after photos, what matters about the camera angles?",
        "prompt_zh": "拍巡检后照片时，拍摄角度有什么要求？",
        "options_en": [
            "A. Any angle is fine",
            "B. Keep the angles as consistent as possible with the before photos",
            "C. Only photograph the Smart Manikin",
            "D. Zoom in as close as possible on one item",
        ],
        "options_zh": [
            "A. 任何角度都可以",
            "B. 尽量与巡检前照片的角度保持一致",
            "C. 只拍 Smart Manikin",
            "D. 尽量贴近拍某一件物品",
        ],
        "correct_answer": "B",
        "explanation_en": "After-photo angles should stay as consistent as possible "
        "with the before photos so the two can be compared.",
        "explanation_zh": "巡检后照片的角度应尽量与巡检前照片一致，方便前后对比。",
    },
    {
        "id": "q23",
        "type": "multiple_choice",
        "critical": False,
        "critical_concept": "",
        "prompt_en": "When is the Bag-Valve Mask (BVM) used at a station?",
        "prompt_zh": "站点上的球囊面罩（BVM）在什么情况下使用？",
        "options_en": [
            "A. Always, instead of the Pocket Mask",
            "B. It is optional — use it when mask adaptors are unavailable",
            "C. Never, under any circumstance",
            "D. Only together with the AED pads",
        ],
        "options_zh": [
            "A. 一直用，取代 Pocket Mask",
            "B. 可选 —— 当 mask adaptors 不可用时使用",
            "C. 任何情况下都不用",
            "D. 只和 AED pads 一起用",
        ],
        "correct_answer": "B",
        "explanation_en": "The BVM is optional; use it when mask adaptors are "
        "unavailable.",
        "explanation_zh": "BVM 为可选设备；当 mask adaptors 不可用时使用。",
    },
    {
        "id": "q24",
        "type": "multiple_choice",
        "critical": False,
        "critical_concept": "",
        "prompt_en": "Which of these are consumables that should be kept stocked at "
        "the site?",
        "prompt_zh": "以下哪些是分点应保持充足的耗材？",
        "options_en": [
            "A. Disinfecting wipes",
            "B. Disposable gloves",
            "C. Mask adaptors",
            "D. All of the above",
        ],
        "options_zh": [
            "A. 消毒湿巾",
            "B. 一次性手套",
            "C. Mask adaptors",
            "D. 以上全部",
        ],
        "correct_answer": "D",
        "explanation_en": "Wipes, disposable gloves, and mask adaptors are all "
        "consumables that must be stocked.",
        "explanation_zh": "湿巾、一次性手套和 mask adaptors 都是需要保持充足的耗材。",
    },
    {
        "id": "q25",
        "type": "multiple_choice",
        "critical": False,
        "critical_concept": "",
        "prompt_en": "During a running course, how should the Smart Manikin be "
        "powered?",
        "prompt_zh": "课程进行期间，Smart Manikin 的供电应如何处理？",
        "options_en": [
            "A. Unplugged to save power",
            "B. Kept plugged in throughout the course",
            "C. Plugged in only when the battery is low",
            "D. Turned off between students",
        ],
        "options_zh": [
            "A. 拔掉电源省电",
            "B. 全程保持插电",
            "C. 只有电量低时才插电",
            "D. 学生之间关机",
        ],
        "correct_answer": "B",
        "explanation_en": "Keep the Smart Manikin plugged in throughout the course.",
        "explanation_zh": "全程保持 Smart Manikin 插电。",
    },
    {
        "id": "q26",
        "type": "multiple_choice",
        "critical": False,
        "critical_concept": "",
        "prompt_en": "Where and when should inspection materials be uploaded?",
        "prompt_zh": "巡检资料应上传到哪里、什么时候上传？",
        "options_en": [
            "A. Anywhere convenient, within a month",
            "B. To the corresponding per-site Google Drive folder, recommended the "
            "same day after inspection",
            "C. Emailed to yourself only",
            "D. Only if issues were found",
        ],
        "options_zh": [
            "A. 随便存哪里，一个月内即可",
            "B. 上传到对应分点的 Google Drive 文件夹，建议巡检当天完成",
            "C. 只发邮件给自己",
            "D. 只有发现问题时才上传",
        ],
        "correct_answer": "B",
        "explanation_en": "Upload to the corresponding per-site Google Drive folder, "
        "recommended the same day after inspection.",
        "explanation_zh": "上传到对应分点的 Google Drive 文件夹，建议巡检当天完成。",
    },
    {
        "id": "q27",
        "type": "true_false",
        "critical": False,
        "critical_concept": "",
        "prompt_en": "The app manages the Google Drive folders for you, so you never "
        "need to confirm which folder is correct.",
        "prompt_zh": "App 会替你管理 Google Drive 文件夹，所以你永远不需要确认上传到哪个文件夹。",
        "options_en": ["A. True", "B. False"],
        "options_zh": ["A. 对", "B. 错"],
        "correct_answer": "B",
        "explanation_en": "The app only records that upload was completed; it does not "
        "manage Google Drive. Confirm the correct per-site folder with staff.",
        "explanation_zh": "App 只记录“已上传”，并不管理 Google Drive。请与员工确认正确的分点文件夹。",
    },
    {
        "id": "q28",
        "type": "multiple_choice",
        "critical": False,
        "critical_concept": "",
        "prompt_en": "What must the Weekly Site Check Report header include?",
        "prompt_zh": "每周分点巡检表的表头必须包含什么？",
        "options_en": [
            "A. Only the inspection date",
            "B. Site name, site address, inspector/ICPIS name, inspection date, and "
            "inspection time",
            "C. Just your own name",
            "D. Nothing specific is required",
        ],
        "options_zh": [
            "A. 只要巡检日期",
            "B. 分点名称、分点地址、巡检人/ICPIS 姓名、巡检日期和巡检时间",
            "C. 只要你的名字",
            "D. 没有特定要求",
        ],
        "correct_answer": "B",
        "explanation_en": "The report header includes site name, site address, "
        "inspector/ICPIS name, inspection date, and inspection time.",
        "explanation_zh": "表头包含分点名称、地址、巡检人/ICPIS 姓名、巡检日期与巡检时间。",
    },
    {
        "id": "q29",
        "type": "multiple_choice",
        "critical": False,
        "critical_concept": "",
        "prompt_en": "How are issues classified in the Weekly Site Check Report?",
        "prompt_zh": "每周分点巡检表中，问题是如何分类的？",
        "options_en": [
            "A. Big issue or small issue only",
            "B. No issue / minor issue / urgent issue — with description, action "
            "taken, and whether ALLCPR support is needed",
            "C. Only 'fixed' or 'not fixed'",
            "D. Good or bad",
        ],
        "options_zh": [
            "A. 只分大问题或小问题",
            "B. 无问题 / 轻微问题 / 紧急问题 —— 并附说明、已采取的处理，以及是否需要 ALLCPR 支持",
            "C. 只分“已修复”或“未修复”",
            "D. 好或坏",
        ],
        "correct_answer": "B",
        "explanation_en": "Issues are logged as no/minor/urgent, with a description, "
        "the action taken, and whether ALLCPR support is needed.",
        "explanation_zh": "问题记录为无/轻微/紧急，并附说明、已采取的处理，以及是否需要 ALLCPR 支持。",
    },
    {
        "id": "q30",
        "type": "multiple_choice",
        "critical": True,
        "critical_concept": "no unauthorized electrical/network repair",
        "prompt_en": "A wall outlet near the Smart Manikin is loose and sparks "
        "slightly. What should you do?",
        "prompt_zh": "Smart Manikin 附近的墙上插座松动并有轻微火花，你该怎么做？",
        "options_en": [
            "A. Tighten or rewire the outlet yourself",
            "B. Keep people away from the hazard, do not touch or repair it, "
            "photograph it if safe, and report to ALLCPR immediately",
            "C. Put tape over it and continue the class",
            "D. Ignore it since the manikin still works",
        ],
        "options_zh": [
            "A. 自己拧紧或重新接线",
            "B. 让人远离隐患，不触碰、不维修，安全时拍照，并立即上报 ALLCPR",
            "C. 用胶带贴住继续上课",
            "D. 假人还能用，就不管它",
        ],
        "correct_answer": "B",
        "explanation_en": "Never repair electrical, outlet, or network equipment "
        "without authorization. Keep people clear, document if safe, and report to "
        "ALLCPR immediately.",
        "explanation_zh": "未经授权不得维修电气、插座或网络设备。让人远离，安全时记录，并立即上报 ALLCPR。",
    },
    {
        "id": "q31",
        "type": "multiple_choice",
        "critical": False,
        "critical_concept": "",
        "prompt_en": "Which photos are required by the Weekly Site Check Report?",
        "prompt_zh": "每周分点巡检表要求哪些照片？",
        "options_en": [
            "A. Room overview, Smart Manikin area, supplies area, and entrance/signage",
            "B. Only a photo of the Smart Manikin",
            "C. A photo of yourself at the site",
            "D. No photos are required",
        ],
        "options_zh": [
            "A. 房间全景、Smart Manikin 区域、耗材区域、入口/路牌",
            "B. 只拍 Smart Manikin",
            "C. 你在分点的自拍",
            "D. 不需要照片",
        ],
        "correct_answer": "A",
        "explanation_en": "Required photos are the room overview, Smart Manikin area, "
        "supplies area, and entrance/signage.",
        "explanation_zh": "要求的照片为房间全景、Smart Manikin 区域、耗材区域和入口/路牌。",
    },
    {
        "id": "q32",
        "type": "multiple_choice",
        "critical": False,
        "critical_concept": "",
        "prompt_en": "Before using the table/station placement reference to compare "
        "each item, what must you do first?",
        "prompt_zh": "在使用桌面/站点摆放参考逐项对照之前，你必须先做什么？",
        "options_en": [
            "A. Rearrange everything to look tidy",
            "B. Take the before photos",
            "C. Start the class",
            "D. Call ALLCPR",
        ],
        "options_zh": [
            "A. 先把所有东西重新摆整齐",
            "B. 先拍巡检前照片",
            "C. 先开始上课",
            "D. 先打电话给 ALLCPR",
        ],
        "correct_answer": "B",
        "explanation_en": "Take before photos before moving anything, then use the "
        "placement reference to compare and confirm each item.",
        "explanation_zh": "在移动任何东西之前先拍巡检前照片，再用摆放参考逐项对照确认。",
    },
    {
        "id": "q33",
        "type": "multiple_choice",
        "critical": False,
        "critical_concept": "",
        "prompt_en": "You find the Pocket Mask is missing from the station. What is "
        "the correct handling?",
        "prompt_zh": "你发现站点上的 Pocket Mask 不见了，正确的处理是什么？",
        "options_en": [
            "A. Buy a random replacement and put it there yourself",
            "B. Mark it Missing/Problem, photograph if safe, write a short note, "
            "include it in the report, and report to ALLCPR if it can't be fixed on "
            "site",
            "C. Ignore it and continue",
            "D. Dismantle the BVM to use as a substitute",
        ],
        "options_zh": [
            "A. 自己随便买一个替代品放上去",
            "B. 标记为缺失/问题，安全时拍照，写简短说明，写入报告；无法现场解决的上报 ALLCPR",
            "C. 忽略并继续",
            "D. 拆掉 BVM 当替代品用",
        ],
        "correct_answer": "B",
        "explanation_en": "Mark it Missing/Problem, photograph if safe, note it, add "
        "it to the report, and escalate to ALLCPR if it can't be fixed on site — do "
        "not invent a replacement or dismantle equipment.",
        "explanation_zh": "标记为缺失/问题，安全时拍照，写说明并写入报告；现场无法解决就上报 ALLCPR ——"
        "不要臆造替代品或拆卸设备。",
    },
    {
        "id": "q34",
        "type": "multiple_choice",
        "critical": False,
        "critical_concept": "",
        "prompt_en": "When are after photos taken?",
        "prompt_zh": "巡检后照片在什么时候拍？",
        "options_en": [
            "A. Before any cleaning",
            "B. Midway through cleaning",
            "C. After the site is fully arranged and all inspection/cleaning work is "
            "complete",
            "D. At any random time",
        ],
        "options_zh": [
            "A. 清洁之前",
            "B. 清洁进行到一半时",
            "C. 现场完全整理好、所有巡检/清洁工作完成后",
            "D. 任意时间",
        ],
        "correct_answer": "C",
        "explanation_en": "After photos are taken once the site is fully arranged and "
        "all inspection and cleaning work is complete.",
        "explanation_zh": "巡检后照片在现场完全整理好、所有巡检与清洁工作完成后拍。",
    },
    {
        "id": "q35",
        "type": "true_false",
        "critical": False,
        "critical_concept": "",
        "prompt_en": "Any equipment that appears unsafe should be kept out of use and "
        "students kept away until it has been checked.",
        "prompt_zh": "任何看起来不安全的设备，都应停止使用并让学生远离，直到检查确认为止。",
        "options_en": ["A. True", "B. False"],
        "options_zh": ["A. 对", "B. 错"],
        "correct_answer": "A",
        "explanation_en": "Unsafe-looking equipment should be taken out of use and "
        "people kept clear until it is checked and confirmed safe.",
        "explanation_zh": "看起来不安全的设备应停止使用并让人远离，直到检查确认安全为止。",
    },
    {
        "id": "q36",
        "type": "multiple_choice",
        "critical": False,
        "critical_concept": "",
        "prompt_en": "For power, what must be true of the iPad / tablet?",
        "prompt_zh": "关于供电，iPad / tablet 必须满足什么？",
        "options_en": [
            "A. Simply present on the table",
            "B. Present and charging, connected to its power cable",
            "C. Fully unplugged and stored away",
            "D. Power does not matter for the iPad",
        ],
        "options_zh": [
            "A. 只要放在桌上就行",
            "B. 在现场并在充电，已连接电源线",
            "C. 完全拔掉并收起来",
            "D. iPad 供电无所谓",
        ],
        "correct_answer": "B",
        "explanation_en": "The iPad/tablet must be present and charging, connected to "
        "its power cable.",
        "explanation_zh": "iPad/tablet 必须在现场并在充电，已连接电源线。",
    },
    {
        "id": "q37",
        "type": "multiple_choice",
        "critical": True,
        "critical_concept": "real and complete records",
        "prompt_en": "Your after photos failed to save and you have already left the "
        "site. What is acceptable?",
        "prompt_zh": "你的巡检后照片没保存成功，而你已经离开分点了。哪种做法是可以接受的？",
        "options_en": [
            "A. Reuse an after photo from last week's inspection",
            "B. Edit an old photo to look current",
            "C. Do not submit fake photos — go back to retake real photos, or report "
            "that the after photos are missing",
            "D. Mark the report complete and move on",
        ],
        "options_zh": [
            "A. 用上周巡检的巡检后照片顶替",
            "B. 把旧照片修图成当前的样子",
            "C. 不提交假照片 —— 回去重拍真实照片，或如实上报巡检后照片缺失",
            "D. 直接把报告标记为完成，继续下一项",
        ],
        "correct_answer": "C",
        "explanation_en": "Inspection records and photos must be real and complete. "
        "Never reuse or fake photos to fill a gap — retake real photos or report the "
        "gap honestly.",
        "explanation_zh": "巡检记录和照片必须真实、完整。绝不能用旧照片或假照片填补缺口 ——"
        "重拍真实照片或如实上报缺失。",
    },
    {
        "id": "q38",
        "type": "multiple_choice",
        "critical": False,
        "critical_concept": "",
        "prompt_en": "What must be true about the camera during the check?",
        "prompt_zh": "检查时，摄像头必须满足什么条件？",
        "options_en": [
            "A. Online and not blocked or obstructed",
            "B. Covered up for privacy",
            "C. Turned to face the wall",
            "D. Unplugged during class",
        ],
        "options_zh": [
            "A. 在线且未被遮挡",
            "B. 遮起来保护隐私",
            "C. 转向墙面",
            "D. 上课时拔掉电源",
        ],
        "correct_answer": "A",
        "explanation_en": "The camera must be online and not blocked or obstructed.",
        "explanation_zh": "摄像头必须在线且未被遮挡。",
    },
    {
        "id": "q39",
        "type": "multiple_choice",
        "critical": False,
        "critical_concept": "",
        "prompt_en": "You safely fixed a minor issue on site (e.g. re-stacked "
        "scattered supplies). What else must you do?",
        "prompt_zh": "你在现场安全处理了一个小问题（例如把散乱的耗材重新摆好）。此外你还必须做什么？",
        "options_en": [
            "A. Nothing else is needed",
            "B. Document what you did and take a photo of the corrected result",
            "C. Leave it out of the report so it looks clean",
            "D. Report it to ALLCPR as an urgent issue",
        ],
        "options_zh": [
            "A. 不需要再做别的",
            "B. 记录你所做的处理，并拍一张修复结果的照片",
            "C. 不写进报告，让报告看起来干净",
            "D. 作为紧急问题上报 ALLCPR",
        ],
        "correct_answer": "B",
        "explanation_en": "When you fix an issue on site, document what you did and "
        "photograph the corrected result.",
        "explanation_zh": "现场处理问题后，要记录你的处理并拍摄修复结果照片。",
    },
    {
        "id": "q40",
        "type": "multiple_choice",
        "critical": False,
        "critical_concept": "",
        "prompt_en": "You arrive to find scattered supplies, the iPad unplugged, a "
        "slightly loose sparking wall outlet, and low disinfecting wipes. What is the "
        "correct approach?",
        "prompt_zh": "你到达后发现耗材散乱、iPad 没插电、墙上插座松动有轻微火花、消毒湿巾不足。"
        "正确做法是什么？",
        "options_en": [
            "A. Fix the outlet yourself first, then take photos",
            "B. Take before photos; keep the area safe and do NOT touch the electrical "
            "hazard — photograph and report it to ALLCPR immediately; then handle the "
            "safe tasks (organize supplies, plug in the iPad, note low wipes), take "
            "after photos, complete the report, and upload the same day",
            "C. Skip the photos because there is a hazard",
            "D. Only report the outlet and leave everything else undone",
        ],
        "options_zh": [
            "A. 先自己修好插座，再拍照",
            "B. 先拍巡检前照片；保持现场安全，不触碰电气隐患 —— 拍照并立即上报 ALLCPR；"
            "再处理安全的任务（整理耗材、给 iPad 插电、记录湿巾不足），拍巡检后照片、"
            "完成报告并当天上传",
            "C. 因为有隐患就跳过拍照",
            "D. 只上报插座，其他都不处理",
        ],
        "correct_answer": "B",
        "explanation_en": "Before photos first; never touch the electrical hazard — "
        "keep the area safe, photograph and escalate it immediately — then complete "
        "the safe tasks, after photos, report, and same-day upload.",
        "explanation_zh": "先拍巡检前照片；绝不触碰电气隐患 —— 保持现场安全、拍照并立即上报 ——"
        "再完成安全任务、拍巡检后照片、填报告并当天上传。",
    },
]

# Derived once at import; used by scoring and by tests.
CRITICAL_QUESTION_IDS = tuple(q["id"] for q in ONBOARDING_QUESTIONS if q["critical"])

# Fast lookup of the answer key + critical metadata, kept private to this module.
_BY_ID: Dict[str, Dict[str, Any]] = {q["id"]: q for q in ONBOARDING_QUESTIONS}


def _validate() -> None:
    """Fail fast at import if the quiz definition drifts from its contract."""
    if len(ONBOARDING_QUESTIONS) != TOTAL_QUESTIONS:
        raise ValueError(
            f"onboarding quiz must have exactly {TOTAL_QUESTIONS} questions, "
            f"found {len(ONBOARDING_QUESTIONS)}"
        )
    ids = [q["id"] for q in ONBOARDING_QUESTIONS]
    if len(set(ids)) != len(ids):
        raise ValueError("onboarding quiz question ids must be unique")
    for q in ONBOARDING_QUESTIONS:
        if not q.get("correct_answer"):
            raise ValueError(f"question {q.get('id')} is missing a correct_answer")
        if q.get("critical") and not q.get("critical_concept"):
            raise ValueError(f"critical question {q.get('id')} needs a critical_concept")


_validate()


def public_questions() -> List[Dict[str, Any]]:
    """Return the quiz for the frontend with the answer key removed.

    Keeps ``critical``/``critical_concept`` (harmless labels) but drops
    ``correct_answer`` and both ``explanation_*`` fields so the browser cannot
    read the key from the payload.
    """
    out: List[Dict[str, Any]] = []
    for q in ONBOARDING_QUESTIONS:
        out.append({k: v for k, v in q.items() if k not in _ANSWER_KEY_FIELDS})
    return out


def review_onboarding_attempt(answers: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Per-question review for the results screen, revealed only after submitting.

    For each question this returns the correct option letter, the candidate's
    answer, whether it was correct, and the SOP-based explanation (en/zh). It is
    safe to include in the ``POST /api/onboarding-attempts`` response because the
    candidate has already committed their answers — but it must NEVER be exposed
    by the pre-test ``/api/onboarding-quiz`` endpoint, which is why the answer key
    and explanations are stripped there (see ``public_questions``).

    ``answers`` maps question id -> chosen option letter; comparison matches
    ``score_onboarding_attempt`` (case-insensitive, blank counts as wrong).
    """
    answers = answers if isinstance(answers, dict) else {}
    review: List[Dict[str, Any]] = []
    for q in ONBOARDING_QUESTIONS:
        qid = q["id"]
        submitted = str(answers.get(qid, "")).strip().upper()
        correct = str(q["correct_answer"]).strip().upper()
        review.append(
            {
                "id": qid,
                "your_answer": submitted,
                # revealed only after submitting; named to keep the answer key out
                # of the initial HTML bundle (see the UI no-answer-key guard test).
                "answer": correct,
                "correct": submitted == correct,
                "critical": q["critical"],
                # SOP-sourced rationale shown after the answer is revealed.
                "explanation_en": q["explanation_en"],
                "explanation_zh": q["explanation_zh"],
            }
        )
    return review


def score_onboarding_attempt(answers: Dict[str, Any]) -> Dict[str, Any]:
    """Score a submitted attempt. Server-authoritative — the frontend never decides.

    ``answers`` maps question id -> chosen option letter (e.g. ``{"q1": "B"}``).
    Comparison is case-insensitive and whitespace-tolerant; a missing or blank
    answer counts as wrong.

    Returns a dict with ``score``, ``total``, ``passing_score``, ``passed``,
    ``status`` (``"passed"`` | ``"failed_critical"`` | ``"failed_score"``),
    ``missed_questions`` (ids) and ``critical_misses`` (``{id, concept}``).
    Critical misses take precedence over score: any critical miss is an automatic
    fail even at a passing score.
    """
    answers = answers if isinstance(answers, dict) else {}
    score = 0
    missed: List[str] = []
    critical_misses: List[Dict[str, str]] = []

    for q in ONBOARDING_QUESTIONS:
        qid = q["id"]
        submitted = str(answers.get(qid, "")).strip().upper()
        correct = str(q["correct_answer"]).strip().upper()
        if submitted == correct:
            score += 1
        else:
            missed.append(qid)
            if q["critical"]:
                critical_misses.append({"id": qid, "concept": q["critical_concept"]})

    passed = score >= PASSING_SCORE and not critical_misses
    if passed:
        status = "passed"
    elif critical_misses:
        status = "failed_critical"
    else:
        status = "failed_score"

    return {
        "score": score,
        "total": TOTAL_QUESTIONS,
        "passing_score": PASSING_SCORE,
        "passed": passed,
        "status": status,
        "missed_questions": missed,
        "critical_misses": critical_misses,
    }
