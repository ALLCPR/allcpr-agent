const API_BASE = location.protocol === 'file:' ? 'http://localhost:8012' : '';
const $ = sel => document.querySelector(sel);
const esc = value => String(value ?? '').replace(/[&<>"]/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[ch]));
let selectedLang = 'en';
let latestLogId = '';
let selectedLogId = '';
let logCache = [];
let onbState = null;   // onboarding-test in-progress state (questions + answers)

/* Inline icons (no dependencies, consistent 24px / stroke 2). */
const ICON = {
  power:'<path d="M13 2L4 14h6l-1 8 9-12h-6z"/>',
  wifi:'<path d="M1 5l22 14M5 12.5a11 11 0 0 1 5-2.8M2 8.8A16 16 0 0 1 8 5.6M12 20h.01M8.5 16.4a6 6 0 0 1 5-1.1"/>',
  lock:'<rect x="4.5" y="10.5" width="15" height="10" rx="2"/><path d="M8 10.5V7a4 4 0 0 1 8 0v3.5"/>',
  tablet:'<rect x="5" y="2.5" width="14" height="19" rx="2"/><path d="M11 18.5h2"/>',
  user:'<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
  report:'<path d="M8 3h6l4 4v13a1 1 0 0 1-1 1H8a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1z"/><path d="M13 3v5h5M9 13h6M9 17h4"/>',
  bolt:'<path d="M13 2L4 14h6l-1 8 9-12h-6z"/>',
  shield:'<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>',
  steps:'<path d="M3 6h13M3 12h13M3 18h13M19 5v14M19 5l2 2M19 5l-2 2"/>',
  clip:'<rect x="6" y="4" width="12" height="17" rx="2"/><path d="M9 4V3h6v1M9 11h6M9 15h4"/>',
  flag:'<path d="M5 21V4M5 4h11l-2 4 2 4H5"/>',
  chat:'<path d="M21 12a8 8 0 0 1-11.5 7.2L4 21l1.8-5.5A8 8 0 1 1 21 12z"/>',
  image:'<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="8.5" cy="9.5" r="1.5"/><path d="M21 16l-5-5L5 20"/>',
  alert:'<path d="M12 3l9 16H3z"/><path d="M12 10v4M12 17h.01"/>',
  pulse:'<path d="M3 12h4l2 6 4-14 2 8h6"/>'
};
function svg(name, cls){
  return `<svg ${cls?`class="${cls}" `:''}viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${ICON[name]||''}</svg>`;
}

const COPY = {
  en: {
    tagline:'Internal SOP Assistant 2.0',
    eyebrow:'On-site incident support',
    title:'Site Operations Assistant',
    intro:'Get the next action for site problems, inspections, and staff readiness.',
    describe:'Describe the situation',
    placeholder:'Example: The Smart Manikin tablet is black-screening during a Santa Clara class. What should staff do first?',
    ask:'Get guidance',
    asking:'Checking local SOP sources…',
    quickLabel:'Common incidents',
    advanced:'Site details / optional context',
    advancedSub:'Add site, class time, or a photo description',
    site:'Site',
    classTime:'Class time',
    attachment:'Attachment description',
    attachmentPlaceholder:'Describe the photo manually — e.g. door keypad shows red light',
    attachmentNote:'Describe the photo manually. The assistant does not visually inspect uploads.',
    providesTitle:'What this assistant provides',
    provFirst:'First action', provFirstSub:'The most important step right now',
    provEvidence:'Evidence checklist', provEvidenceSub:'What to photograph and record',
    provEscalation:'Escalation guidance', provEscalationSub:'Who to contact and when',
    provSources:'SOP sources', provSourcesSub:'Local references, when available',
	    statusLocal:'Local SOP only',
	    statusReview:'Human review for policy decisions',
	    statusBilingual:'Bilingual support',
	    liveLog:'Live site log',
	    refreshLog:'Refresh',
	    logOpen:'Open',
	    logWatching:'Watching',
	    logEscalated:'Escalated',
	    logResolved:'Resolved',
	    logSubmitted:'Submitted',
	    logNeedsReview:'Needs review',
	    logSafety:'Safety',
	    readinessKind:'Readiness check',
	    readinessCheckLabel:'Class readiness check',
	    siteInspectionLabel:'Full site inspection',
	    logCategories:'Reported issues',
	    logDescription:'Description',
	    logPhotoTaken:'Photo taken',
	    addNote:'Add note',
	    markWatching:'Mark watching',
	    markEscalated:'Mark escalated',
	    markResolved:'Mark resolved',
	    location:'Location',
	    guidanceGenerated:'Guidance generated',
	    noLogs:'No logs yet',
	    mgrReviewTitle:'Manager Review',
	    mgrLocked:'Unlock staff access to view onboarding results.',
	    mgrEmpty:'No onboarding attempts yet.',
	    mgrLoadError:'Could not load onboarding results.',
	    unknownSite:'Unknown site',
	    imagesCount:'SOP images',
	    refsCount:'References',
	    accessRefs:'Access refs',
	    passcodeRefs:'Trusted passcode refs',
	    yes:'yes',
	    no:'no',
	    footer:'Internal decision-support assistant. Safety comes first. Official policy, refunds, reschedules, certificates, and customer notices require human approval.',
    examples:['Door locked','Power outage','Internet down','Smart Manikin issue','Student/check-in issue','Incident report'],
    exampleSubs:['Can’t access room','Class can’t run','No connectivity','Tablet / pad fault','Class / check-in','Draft a report'],
    exampleIcons:['lock','power','wifi','tablet','user','report'],
    exampleQuestions:[
      'The door is locked and I cannot access the room.',
      'What should I do if the power goes out?',
      'The classroom internet is down. What should I do?',
      'The Smart Manikin screen is black. What should I do?',
      'A student cannot check in or is in the wrong class. What should staff do?',
      'Generate an incident report template.'
    ],
    firstTimeHint:'Type what happened, or choose a common incident. The assistant will give the next action, evidence checklist, and escalation path.',
    siteToolsLabel:'Site Tools',
    activityTitle:'Activity', activityClose:'Close',
    tabEvidence:'Evidence', tabEscalate:'Escalate', tabDoNot:'Do not', tabFullSop:'Full SOP', tabSources:'Source refs',
    resultLabel:'SOP guidance',
    safety:'Safety check',
    steps:'Steps',
    information:'Information to collect',
    nextActions:'Next actions',
    needsReview:'Human review',
    required:'Required',
    notRequired:'Not required',
    confidence:'Confidence',
    // concise on-site action card
    whatToDoNow:'What to do now',
    aiLabel:'AI-assisted summary · SOP-backed',
    aiLoading:'Preparing AI summary…',
    sopLabel:'SOP knowledge base · SOP-backed',
    sopLoading:'Searching SOP knowledge base…',
    sopConfirm:'Possible SOP match — please confirm with staff before acting.',
    sopNotFound:'I could not find this in the SOP. Please contact staff/supervisor.',
    sopSourceLabel:'SOP source',
    requiredEvidence:'Required evidence',
    escalateTo:'Escalate to',
    doNot:'Do not',
    sopImageRef:'SOP image reference',
    imgWhen:'Use when:',
    accessPhotos:'Site access photos (staff only)',
    relatedRef:'Related SOP reference',
    noMedia:'No matching SOP image found.',
    // available SOP actions
    availableActions:'Available SOP actions',
    actAccess:'Open access SOP reference',
    actAccessNote:'Use only if the site, building, and room match. Notes come only from trusted SOP text — the assistant does not read codes from images.',
    actFix:'View documented fix',
    actFixDocumented:'Documented source fix',
    actFixNone:'No source-supported fix; escalate to engineer/vendor.',
    actReport:'Open incident report reference',
    actEscNote:'Draft escalation note',
    actComm:'Customer communication template',
    seeImagesAbove:'See the SOP image reference above.',
    escFields:['Site / location','Class date & time','Affected students / count','Incident start–end time','What staff already tried','Could class continue?'],
    escEvidence:'Evidence',
    escTo:'Escalate to',
    escNoteHint:'Copy, fill the blanks, and send for review.',
    // approval block
    approvalTitle:'Approval required',
    approvalSub:'Refund / reschedule / cancellation requires approval.',
    prepTitle:'Prepare these details',
    prepItems:['Site / location','Class date & time','Affected students / count','Incident start & end time','Evidence (screenshots / photos)','What staff already tried','Whether class could continue'],
    approvalSend:'Send to supervisor / official approval path.',
    approvalNeedSop:'Official SOP source needed for the policy or amount.',
    // ---- decision tree ----
    treeTitle:'What do you need next?',
    recordedSteps:'Recorded steps for this issue',
    viewRecordedSteps:'View recorded SOP steps',
    viewSourceDetails:'View source details',
    viewAdditionalImages:'View additional SOP images',
    viewMoreFollowups:'View more follow-up actions',
    rawRetrievedChunks:'Raw retrieved SOP chunks',
    fullRetrievalMatches:'Full retrieval matches',
    pUseWhen:'Use when', pDoNow:'Do now', pCollect:'Collect', pSendTo:'Send to', pDoNot:'Do not', pSource:'Source status',
    copyDraft:'Copy draft', copied:'Copied',
    subApproval:'Needs approval', subSop:'SOP reference', subDoc:'Documented', subNoFix:'No documented fix', subDraft:'Draft', subRef:'Open reference',
	    toSupervisor:'Supervisor', toVenue:'Venue / property', toVendor:'Engineer / vendor',
	    supervisorWhen:['Access remains blocked or class is delayed.'], supervisorDont:['Do not self-decide refund/reschedule/cancellation.'],
	    ssOfficial:'Official SOP source', ssManikin:'Smart Manikin source', ssGeneral:'General operations guidance — not official SOP', ssNeedSop:'Official SOP source needed', ssNeedVendor:'Needs engineer/vendor confirmation',
    collectShort:['Site / class / time','Affected students / count','Incident start–end','Evidence (screenshots / photos)'],
    // refund
    aRefund:'Refund', refundTitle:'Refund requires approval',
    refundWhen:['Students ask about money, or class cannot continue.'],
    refundDo:['Collect the details below.','Attach evidence.'],
    refundDont:['Do not promise a refund amount or approval.','Use official wording only after approval.'],
    // reschedule
    aReschedule:'Reschedule', reschedTitle:'Reschedule requires approval',
    reschedWhen:['Class is delayed or cannot run as scheduled.'],
    reschedDo:['Collect the details below.','Prepare the escalation.'],
    reschedCollect:['Class date & time + location','Affected students / count','Incident reason','Evidence'],
    reschedDont:['Do not promise a new class time until approved.','Tell students you are checking options — not confirming.'],
    // cancel
    aCancel:'Cancel class', cancelTitle:'Cancellation requires approval',
    cancelWhen:['Class may need to be cancelled.'],
    cancelDo:['Document the issue and current class status.','Escalate and wait for the official decision.'],
    cancelCollect:['Issue + current class status','Affected students / count','Evidence'],
    cancelDont:['Do not cancel on your own — unless safety/emergency requires immediate evacuation.','Wait for the official decision.'],
    // venue
    aVenue:'Venue / property', venueWhen:['Access, network, power, or building issue.'],
    venueDo:['Ask them to open/confirm access or reset/inspect the issue.','Confirm cause + estimated restore time.'],
    venueCollect:['Arrival / issue time','Communication log (call / message)','Evidence photo (if safe)'],
    venueDont:['Do not operate or repair equipment yourself.','Do not force entry or change unauthorized equipment.'],
    // customer message
	    aCustomer:'Customer message', custDont:['Do not promise a refund/reschedule, amount, or a recovery time.'],
	    aClassMismatch:'Class mismatch',
	    aPower:'Power / safety', aNetwork:'Network / platform', aClassStart:'Class start', aSafety:'Safety first', aApprovalPrep:'Approval prep', aOpRef:'SOP reference',
    // access
	    aAccess:'Access instruction', accessWhen:['You cannot get into the building or room.'],
	    aPasscode:'Passcode', passcodeTitle:'Internal SOP passcode', trustedPasscode:'Use only for the matching site/building/room.', noTrustedPasscode:'No source-backed passcode extracted for this site/query. Check the SOP image/reference or contact venue/property.',
	    // staff access
	    staffAccess:'Staff access', staffUnlockBtn:'Unlock staff access', staffPinLabel:'Enter staff PIN', staffUnlockGo:'Unlock', staffLock:'Lock', staffUnlocked:'Staff access unlocked', staffPinInvalid:'Invalid staff PIN',
	    staffLockedHint:'Restricted internal passcode — unlock staff access to view.', staffUnlockWarning:'Internal use only. Verify site/building/room before using.', staffNotConfigured:'Staff access is not configured on this server.',
	    staffPhoneLabel:'Staff phone number', staffSendCode:'Send code', staffCodeLabel:'Enter the 6-digit code', staffVerifyGo:'Verify & unlock', staffVerifyStart:'Verify & start', staffResend:'Resend',
	    smsSentTo:'Code sent to {phone}. It expires in 5 minutes.', smsDevCode:'Dev mode (no SMS provider): your code is {code}', smsNotAuthorized:'This phone number is not authorized for staff access.', smsCooldown:'Please wait a moment before requesting another code.', smsSendFailed:'Could not send the SMS. Check the number and try again.', smsCodeExpired:'That code expired. Request a new one.', smsCodeInvalid:'Incorrect code. Try again.', smsError:'Something went wrong. Try again.',
    accessDont:['Do not guess a code from images.','If no source-backed code, contact venue/property.'],
    accessImgNote:'SOP image reference available — the assistant does not read codes from images.',
    // smart manikin
	    aIpad:'iPad / PAD', aBt:'Bluetooth / power', aTrainingNoData:'Training no data', aPhoto:'Completion photo', aRoom:'Wrong room / floor', aBlack:'Black screen', aFixFailed:'Fix failed', aVendor:'Engineer / vendor', aDeviceFix:'Device fix',
    blackTitle:'Black screen — no documented source fix',
    blackDo:['Collect a photo/video and the exact symptom.','Escalate to engineer/vendor.'],
    blackDont:['Do not invent a reset, calibration, or root cause.'],
    fixFailedTitle:'Documented fix did not work?',
    fixFailedDo:['Save photo/video evidence.','Record exact symptom and time.','Escalate to engineer/vendor.','Notify supervisor if class is affected.'],
    fixFailedDont:['Do not try undocumented reset/calibration steps.'],
    // incident report
    aIncident:'Incident report', incidentDo:'Fill the draft below and attach evidence.',
    incidentFields:['Site / room','Class time / event time','Event type + what happened','Impact (classes / students / devices)','Actions taken + result','Evidence list','Awaiting decision (refund / reschedule)'],
    // sop images
    aSopImg:'SOP images',
    accSteps:'Full handling steps',
    accInfo:'Information & full evidence list',
    accSources:'Source references',
    accFull:'View full details',
    provenanceShort:'General operations guidance — not official SOP. Refunds, reschedules, and policy decisions need human approval.',
    sopMedia:'SOP source images',
    noAnalysis:'Images are source references matched from SOP filenames, folders, and document names. The assistant does not analyze image content.',
    // ---- guided inspection workflow ----
    startInspection:'Start Inspection', startInspectionSub:'Guided weekly site check',
    inspAckTitle:'Important inspection reminder',
    inspAckBody:'Before photos must be taken before any cleaning or organizing. After photos must be taken after the site is fully arranged. Inspection records and photos must be real and complete. Do not use old photos or staged replacement photos. Failure to follow this may make the inspection record invalid and require review or explanation to ALLCPR.',
    inspUnderstand:'I understand', inspCancel:'Cancel', inspClose:'Close',
    inspSite:'Site', inspStaff:'Inspector',
    inspBeforeTitle:'Before photos', inspBeforeWarn:'Take before photos before cleaning or moving anything.',
    inspAddPhoto:'Add photo',
    inspReference:'Equipment placement reference',
    inspBeforeItems:['Whole room','Smart Manikin area','Supplies / consumables area','Door or signage','Abnormal / problem area, if any'],
    inspChecklistTitle:'Site checklist',
    inspChecklistItems:['Hygiene / site cleanliness','Trash and trash bag','Disinfection supplies enough for one week','Disinfect teaching equipment','Smart Manikin, iPad, AED Pads, BVM, Pocket Mask complete and normal','Equipment placed in standard position','iPad and Smart Manikin connected to power cables','Door / access / Lockbox / Access Code normal','Camera online','Wi-Fi normal','Signage complete and clear','Visible water/electric/equipment safety hazards'],
    inspOk:'OK', inspFixed:'Fixed on site', inspProblem:'Problem / needs support',
    inspIssueDesc:'Issue description', inspPhotoReminder:'Photograph the issue.', inspNeedSupport:'Needs ALLCPR support',
    inspAfterTitle:'After photos', inspAfterNote:'Try to keep photo angles consistent with before photos.',
    inspAfterItems:['Whole room after photo','Smart Manikin area after photo','Supplies area after photo','Door / signage after photo','Fixed issue result photo, if any'],
    inspReportTitle:'Weekly Site Check Report',
    inspReportItems:['Site check result','Problems found','Actions taken','Whether ALLCPR support is needed'],
    inspReportDone:'Weekly Site Check Report completed',
    inspUploadTitle:'Upload materials',
    inspUploadItems:['Before photos','After photos','Completed Weekly Site Check Report','Issue photos, if any'],
    inspUploadNote:'Upload to the corresponding site Google Drive folder, preferably the same day.',
    inspUploadDone:'Materials uploaded',
    inspDoNotTitle:'Do not',
    inspDoNotItems:['Do not dismantle or repair Smart Manikin, iPad, camera, access control, or similar equipment without authorization.','If it cannot be solved on site, take photos and report to ALLCPR.','Inspection records and photos must be real and complete.','Do not use old photos or fake replacement photos.'],
    inspFinish:'Finish inspection',
    inspProgress:'Progress',
    inspSavedCompleted:'Inspection recorded — completed',
    inspSavedNeedsSupport:'Inspection recorded — ALLCPR support needed',
    inspSaveError:'Could not save the inspection. Please try again.',
    // ---- inspection mode picker ----
    roleTitle:'Choose check type',
    roleSubtitle:'Pick the workflow that matches what you need to do right now.',
    roleFull:'Full Site Inspection',
    roleFullTag:'Staff only · PIN required',
    roleFullDesc:'For site representatives completing the weekly Smart Manikin inspection.',
    roleFullHelp:'Includes full checklist, before/after photos, Weekly Site Check Report, and upload reminders.',
    roleFullPinPrompt:'Full Site Inspection is staff only. Enter the staff PIN to continue.',
    roleFullSmsPrompt:'Full Site Inspection is staff only. Verify your staff phone to continue.',
    roleFullPinGo:'Unlock & start',
    roleFullPinBack:'Back',
    roleQuick:'Quick Class Readiness Check',
    roleQuickTag:'Students only · no PIN',
    roleQuickDesc:'For students — a quick class-start check or visible issue report.',
    roleQuickHelp:'Use this if you only need to report access, room, equipment, iPad, or safety problems. No staff PIN needed.',
    roleCancel:'Cancel',
    // ---- table / station pre-check (full staff mode) ----
    tablePrecheckTitle:'Table / Station Pre-check',
    tablePrecheckSub:'Before moving anything, confirm what is present on the Smart Manikin table.',
    tablePrecheckItems:['iPad present','Smart Manikin / manikins present','AED Training Pads present','Consumables area present','Tissues / simulated gauze present if available','Disinfecting wipes present','Disposable gloves present','Mask adaptors present','Face shield present if supplied / optional','Pocket Mask present','BVM / Bag-Valve-Mask present','iPad connected to power','Smart Manikin connected to power','Items are in standard placement / not scattered'],
    tpPresent:'Present / OK', tpMissing:'Missing', tpProblem:'Problem',
    // ---- quick class readiness check (light user mode) ----
    quickTitle:'Quick Class Readiness Check',
    quickSubtitle:'Students only — report visible problems only. Do not repair, move equipment, force entry, or use staff-only access.',
    quickChecks:[
      {cat:'access', q:'Can you enter the class area?', ok:'Yes', issue:'No / door locked / cannot enter', guide:'Do not force entry or use staff-only access. Report site, class time, and entrance photo if safe.'},
      {cat:'room', q:'Does the room look safe and usable?', ok:'Looks okay', issue:'Unsafe / messy / blocked / water or electrical concern', guide:'Do not touch hazards. Take photo/video if safe and report immediately.', safety:true},
      {cat:'station', q:'Can you see the Smart Manikin / iPad training station?', ok:'Yes', issue:'Missing / not set up / cannot find it', guide:'Do not move equipment around. Take a photo if safe and report the issue.'},
      {cat:'ipad', q:'Is the iPad/app opening normally?', ok:'Yes', issue:'No / black screen / not opening / no response', guide:'Do not reset, repair, or dismantle equipment. Record the symptom and report it.'},
      {cat:'manikin', q:'Does the Smart Manikin appear connected and usable?', ok:'Yes', issue:'No / Bluetooth / connection / data problem', guide:'Do not repair or dismantle. Record the symptom and report it.'},
      {cat:'supplies', q:'Is anything visibly missing, dirty, damaged, or wrong?', ok:'No visible problem', issue:'Yes, visible issue', guide:'Report what is wrong. Photo/video if safe. Do not perform staff maintenance unless instructed.'}
    ],
    quickName:'Name (optional)', quickSite:'Site / location', quickClassTime:'Class time (optional)',
    quickDesc:'Description', quickDescPh:'Briefly describe what you saw.',
    quickPhotoTaken:'I took a photo/video (only if safe)',
    quickUrgency:'Urgency', quickUrgNormal:'Normal', quickUrgBlocked:'Class blocked', quickUrgSafety:'Safety concern',
    quickSubmit:'Submit Quick Report',
    quickSuccess:'Report submitted for staff review. Do not repair, dismantle, or force access.',
    quickSafetySuccess:'Safety concern submitted. Stop using the area if unsafe and notify staff immediately.',
    quickError:'Could not submit the report. Please try again.',
    quickSiteRequired:'Please enter the site / location.',
    // inspection decision chips
    ciFrequency:'Frequency', ciBefore:'Before photos', ciChecklist:'Site checklist', ciEquip:'Equipment / supplies',
    ciAccess:'Access / camera / Wi-Fi', ciSafety:'Safety hazards', ciAfter:'After photos', ciReport:'Weekly report',
    ciUpload:'Upload materials', ciDoNot:'Do not repair', ciReportAllcpr:'Report to ALLCPR', ciStart:'Start inspection',
    ciSafetyItems:['Check visible water / electric / equipment safety hazards.'],
    ciReportAllcprItems:['Fix what you can on site.','If it cannot be solved on site, take photos and report to ALLCPR.'],
    ciFrequencyItems:['Each site at least once per week.','Increase frequency if ALLCPR notifies, students complain, or there is a site abnormality.'],
    ciEquipItems:['Smart Manikin, iPad, AED Pads, BVM, Pocket Mask complete and in standard positions.','iPad and Smart Manikin connected to power cables.','Consumables (wipes, gloves, mask adaptors) stocked.'],
    // ---- onboarding certification test ----
    onboardingCta:'Onboarding Test', onboardingCtaSub:'Certify before managing a site alone',
    onboardingTitle:'Smart Manikin Onboarding Test',
    onboardingSubtitle:'Pass this before managing a site alone.',
    onboardingStaff:'Staff name', onboardingSite:'Site / location (optional)',
    onboardingStart:'Start Test', onboardingSubmit:'Submit Test',
    onboardingLangNote:'Answer in the language shown. You can switch language any time with the toggle above.',
    onboardingStaffRequired:'Enter the staff name to start.',
    onboardingProgress:'Answered',
    onboardingCritical:'Critical',
    onboardingPassScore:'Pass mark 36/40. Missing any critical safety or documentation rule fails the test automatically.',
    onboardingResultTitle:'Test result',
    onboardingScore:'Score',
    onboardingPassed:'Passed', onboardingFailed:'Failed',
    onboardingCriticalFailed:'Failed due to critical miss',
    onboardingMissed:'Missed questions', onboardingCriticalMisses:'Critical misses',
    onboardingResultPassed:'Passed. This staff member understands the core site inspection workflow. They may continue with supervised site work.',
    onboardingResultFailedScore:'Failed. Score is below 36/40. Review the SOP and retake before managing a site alone.',
    onboardingResultFailedCritical:'Failed due to critical miss. Even with a high score, this staff member missed a required safety or documentation rule. Review the SOP and retake before managing a site alone.',
    onboardingRetake:'Review the SOP and retake before managing a site alone.',
    onboardingRetakeBtn:'Retake test', onboardingDone:'Close',
    onboardingSaveError:'Could not submit the test. Please try again.',
    onboardingLoadError:'Could not load the test. Please try again.',
    onboardingReview:'Answer review', onboardingFromSop:'From the SOP',
    onboardingCorrectAnswer:'Correct answer', onboardingYourAnswer:'Your answer',
    onboardingBlankAnswer:'No answer', onboardingCorrectTag:'Correct', onboardingWrongTag:'Incorrect',
    // ---- field guide (bilingual SOP + operations reference) ----
    fieldGuideCta:'Field Guide', fieldGuideCtaSub:'SOP rules, troubleshooting, mileage & KPI',
    fieldGuideTitle:'Field Guide',
    fieldGuideSubtitle:'Quick on-site reference from the ALLCPR SOP and operations documents. No access codes or passwords are shown here.',
    fieldGuideSource:'Source',
    fieldGuideLoadError:'Could not load the Field Guide. Please try again.',
    fieldGuideStaffLockedOne:'1 staff-only section is hidden. Unlock staff access to view it.',
    fieldGuideStaffLockedMany:'{n} staff-only sections are hidden. Unlock staff access to view them.',
    fieldGuideStaffView:'Staff view — includes staff-only sections.',
    onbConcepts:{
      'before photos before cleaning':'Take before photos before cleaning or organizing',
      'no old/fake/staged photos':'No old or staged replacement photos',
      'safety hazards':'Identify and handle safety hazards',
      'report unresolved issues':'Photograph and report unresolved issues',
      'no unauthorized repair':'No unauthorized dismantling or repair',
      'no unauthorized electrical/network repair':'No unauthorized electrical or network repair',
      'real and complete records':'Records and photos must be real and complete'
    },
    error:'Unable to reach the assistant service'
  },
  zh: {
    tagline:'内部 SOP 助手',
    eyebrow:'现场事件支持',
    title:'现场运营助手',
    intro:'针对现场问题、巡检和员工准备，给出下一步操作。',
    describe:'描述现场情况',
    placeholder:'示例：Santa Clara 上课时 Smart Manikin 平板黑屏，现场应先怎么处理？',
    ask:'获取指导',
    asking:'正在检索本地 SOP 来源…',
    quickLabel:'常见现场事件',
    advanced:'现场信息 / 可选补充',
    advancedSub:'补充站点、上课时间或照片描述',
    site:'站点',
    classTime:'上课时间',
    attachment:'附件描述',
    attachmentPlaceholder:'请手动描述照片内容，例如：门禁键盘显示红灯',
    attachmentNote:'请手动描述照片内容。本助手不会查看或分析上传的图片。',
    providesTitle:'本助手提供',
    provFirst:'第一步处理', provFirstSub:'当前最关键的一步',
    provEvidence:'取证清单', provEvidenceSub:'需要拍照与记录的内容',
    provEscalation:'升级指引', provEscalationSub:'何时联系谁',
    provSources:'SOP 来源', provSourcesSub:'本地参考资料（如有）',
	    statusLocal:'仅本地 SOP',
	    statusReview:'政策决定需人工复核',
	    statusBilingual:'中英双语',
	    liveLog:'现场记录',
	    refreshLog:'刷新',
	    logOpen:'处理中',
	    logWatching:'关注中',
	    logEscalated:'已升级',
	    logResolved:'已解决',
	    logSubmitted:'已提交',
	    logNeedsReview:'待复核',
	    logSafety:'安全上报',
	    readinessKind:'就绪检查',
	    readinessCheckLabel:'上课就绪检查',
	    siteInspectionLabel:'完整分点巡检',
	    logCategories:'上报的问题',
	    logDescription:'描述',
	    logPhotoTaken:'已拍照',
	    addNote:'添加备注',
	    markWatching:'标记关注中',
	    markEscalated:'标记已升级',
	    markResolved:'标记已解决',
	    location:'地点',
	    guidanceGenerated:'已生成指引',
	    noLogs:'暂无记录',
	    mgrReviewTitle:'管理查看',
	    mgrLocked:'解锁员工权限后查看入职测试结果。',
	    mgrEmpty:'暂无入职测试记录。',
	    mgrLoadError:'加载入职测试结果失败。',
	    unknownSite:'未知站点',
	    imagesCount:'SOP 图片',
	    refsCount:'参考',
	    accessRefs:'门禁参考',
	    passcodeRefs:'可信密码参考',
	    yes:'是',
	    no:'否',
	    footer:'内部决策支持助手。安全优先。正式政策、退款、改期、证书及客户通知均需人工批准。',
    examples:['门锁问题','停电','断网','Smart Manikin 故障','学生/签到问题','事故报告'],
    exampleSubs:['进不去教室','无法上课','现场没有网络','平板 / 设备故障','班级 / 签到','起草报告'],
    exampleIcons:['lock','power','wifi','tablet','user','report'],
    exampleQuestions:['门打不开怎么办？','停电了怎么办？','教室没网怎么办？','Smart Manikin 黑屏怎么办？','学生无法签到或走错班级怎么办？','生成现场事故报告模板'],
    firstTimeHint:'输入现场情况，或选择常见问题。系统会给出下一步、证据清单和上报方式。',
    siteToolsLabel:'现场工具',
    activityTitle:'管理记录', activityClose:'关闭',
    tabEvidence:'证据', tabEscalate:'上报', tabDoNot:'禁止事项', tabFullSop:'完整 SOP', tabSources:'来源参考',
    resultLabel:'SOP 指引',
    safety:'安全检查',
    steps:'处理步骤',
    information:'需收集信息',
    nextActions:'下一步',
    needsReview:'人工复核',
    required:'需要',
    notRequired:'不需要',
    confidence:'置信度',
    // 现场行动卡
    whatToDoNow:'现在先做什么',
    aiLabel:'AI 辅助整理 · SOP 来源支持',
    aiLoading:'正在整理 AI 摘要…',
    sopLabel:'AI 整理后的 SOP 智能知识库 · 基于 SOP',
    sopLoading:'正在查询 SOP 知识库…',
    sopConfirm:'可能的 SOP 匹配——执行前请与员工确认。',
    sopNotFound:'未在 SOP 中找到相关内容，请联系员工/主管。',
    sopSourceLabel:'SOP 来源',
    requiredEvidence:'必须收集',
    escalateTo:'升级给谁',
    doNot:'不要做',
    sopImageRef:'SOP 图片参考',
    imgWhen:'适用情形：',
    accessPhotos:'站点门禁照片（仅员工）',
    relatedRef:'相关 SOP 参考',
    noMedia:'未匹配到 SOP 图片。',
    // 可用 SOP 操作
    availableActions:'可用 SOP 操作',
    actAccess:'打开门禁 SOP 参考',
    actAccessNote:'仅在站点/建筑/房间匹配时使用。说明仅来自可信 SOP 文本；本助手不从图片读取密码。',
    actFix:'查看已记录修复',
    actFixDocumented:'来源记录的修复',
    actFixNone:'无来源支持的修复，请升级工程师/厂商。',
    actReport:'打开事件报告参考',
    actEscNote:'起草升级说明',
    actComm:'客户沟通模板',
    seeImagesAbove:'见上方 SOP 图片参考。',
    escFields:['站点 / 地点','上课日期与时间','受影响学员 / 人数','事件起止时间','现场已尝试的处理','课程能否继续？'],
    escEvidence:'证据',
    escTo:'升级给',
    escNoteHint:'复制、填空后送审。',
    // 需要批准
    approvalTitle:'需要批准',
    approvalSub:'退款 / 改期 / 取消 需要批准。',
    prepTitle:'准备这些信息',
    prepItems:['站点 / 地点','上课日期与时间','受影响学员 / 人数','事件起止时间','证据（截图 / 照片）','现场已尝试的处理','课程是否能继续'],
    approvalSend:'送交主管 / 官方审批路径。',
    approvalNeedSop:'政策或金额需官方 SOP 来源确认。',
    // 不要做的配套下一步
    dnRefund:'准备站点、上课时间、受影响学员、事件起止、证据与已尝试处理，再送审批。',
    dnElectric:'请场地 / 物业检查或复位，不要自行操作。',
    dnManikin:'仅使用已记录的来源修复；否则升级工程师 / 厂商。',
    dnForce:'联系场地 / 物业开门，并记录你的尝试。',
    dnNetwork:'请场地 / 物业或授权技术处理设备。',
    // ---- 决策树 ----
    treeTitle:'下一步需要什么？',
    recordedSteps:'该问题的记录步骤',
    viewRecordedSteps:'查看已记录 SOP 步骤',
    viewSourceDetails:'查看来源详情',
    viewAdditionalImages:'查看更多 SOP 图片',
    viewMoreFollowups:'查看更多后续操作',
    rawRetrievedChunks:'原始检索 SOP 片段',
    fullRetrievalMatches:'完整检索匹配',
    pUseWhen:'适用情况', pDoNow:'现在做', pCollect:'收集', pSendTo:'发送给', pDoNot:'不要做', pSource:'来源状态',
    copyDraft:'复制草稿', copied:'已复制',
    subApproval:'需要批准', subSop:'SOP 参考', subDoc:'已记录', subNoFix:'无记录修复', subDraft:'草稿', subRef:'打开参考',
	    toSupervisor:'主管', toVenue:'场地 / 物业', toVendor:'工程师 / 厂商',
	    supervisorWhen:['仍无法进入，或课程已经延误。'], supervisorDont:['不要自行决定退款 / 改期 / 取消。'],
	    ssOfficial:'官方 SOP 来源', ssManikin:'Smart Manikin 来源', ssGeneral:'通用运营建议，非官方 SOP', ssNeedSop:'需官方 SOP 来源', ssNeedVendor:'需工程师/厂商确认',
    collectShort:['站点 / 班级 / 时间','受影响学员 / 人数','事件起止','证据（截图 / 照片）'],
    aRefund:'退款', refundTitle:'退款需要批准',
    refundWhen:['学员询问退款，或课程无法继续。'],
    refundDo:['收集下方信息。','附上证据。'],
    refundDont:['不要承诺退款金额或批准。','获批后才使用正式措辞。'],
    aReschedule:'改期', reschedTitle:'改期需要批准',
    reschedWhen:['课程延误或无法按计划进行。'],
    reschedDo:['收集下方信息。','准备升级上报。'],
    reschedCollect:['上课日期时间 + 地点','受影响学员 / 人数','事件原因','证据'],
    reschedDont:['未获批前不要承诺新的上课时间。','告知学员正在确认方案，而非确认改期。'],
    aCancel:'取消课程', cancelTitle:'取消需要批准',
    cancelWhen:['课程可能需要取消。'],
    cancelDo:['记录问题与当前课程状态。','上报并等待官方决定。'],
    cancelCollect:['问题 + 当前课程状态','受影响学员 / 人数','证据'],
    cancelDont:['不要自行取消 —— 除非安全/紧急需要立即疏散。','等待官方决定。'],
    aVenue:'场地 / 物业', venueWhen:['门禁、网络、电力或建筑问题。'],
    venueDo:['请其开门/确认进入，或复位/检查问题。','确认原因 + 预计恢复时间。'],
    venueCollect:['到场 / 问题时间','沟通记录（通话 / 消息）','证据照片（安全前提下）'],
    venueDont:['不要自行操作或维修设备。','不要强行进入或改动未授权设备。'],
	    aCustomer:'学员沟通', custDont:['不要承诺退款/改期、金额或恢复时间。'],
	    aClassMismatch:'班级/课程不匹配',
	    aPower:'电力 / 安全', aNetwork:'网络 / 平台', aClassStart:'课程开始', aSafety:'安全优先', aApprovalPrep:'审批准备', aOpRef:'SOP 参考',
	    aAccess:'门禁说明', accessWhen:['你无法进入建筑或房间。'],
	    aPasscode:'密码', passcodeTitle:'内部 SOP 密码', trustedPasscode:'仅用于匹配的站点 / 建筑 / 房间。', noTrustedPasscode:'此站点/问题没有已提取的来源支持密码。请查看 SOP 图片/参考，或联系场地/物业。',
	    // staff access
	    staffAccess:'员工权限', staffUnlockBtn:'解锁员工权限', staffPinLabel:'输入员工 PIN', staffUnlockGo:'解锁', staffLock:'锁定', staffUnlocked:'员工权限已解锁', staffPinInvalid:'员工密码无效',
	    staffLockedHint:'内部密码已隐藏——解锁员工权限后查看。', staffUnlockWarning:'仅限内部使用。使用前请确认地点/楼栋/房间一致。', staffNotConfigured:'此服务器未配置员工权限。',
	    staffPhoneLabel:'员工手机号', staffSendCode:'发送验证码', staffCodeLabel:'输入 6 位验证码', staffVerifyGo:'验证并解锁', staffVerifyStart:'验证并开始', staffResend:'重新发送',
	    smsSentTo:'验证码已发送至 {phone}，5 分钟内有效。', smsDevCode:'开发模式（未配置短信服务）：您的验证码是 {code}', smsNotAuthorized:'该手机号未被授权访问员工权限。', smsCooldown:'请稍候再获取新的验证码。', smsSendFailed:'短信发送失败，请检查号码后重试。', smsCodeExpired:'验证码已过期，请重新获取。', smsCodeInvalid:'验证码不正确，请重试。', smsError:'出现问题，请重试。',
    accessDont:['不要从图片猜测密码。','若无来源支持的密码，联系场地 / 物业。'],
    accessImgNote:'有 SOP 图片参考 —— 本助手不从图片读取密码。',
	    aIpad:'iPad / PAD', aBt:'蓝牙 / 供电', aTrainingNoData:'训练无数据', aPhoto:'完成截图', aRoom:'走错房间 / 楼层', aBlack:'黑屏', aFixFailed:'修复无效', aVendor:'工程师 / 厂商', aDeviceFix:'设备修复',
    blackTitle:'黑屏 —— 无来源记录的修复',
    blackDo:['收集照片/视频与确切症状。','升级工程师 / 厂商。'],
    blackDont:['不要自行编造重置、校准或根因。'],
    fixFailedTitle:'已记录修复无效？',
    fixFailedDo:['保存照片/视频证据。','记录具体现象和时间。','升级工程师/厂商。','如影响课程，通知主管。'],
    fixFailedDont:['不要尝试未记录的重置/校准步骤。'],
    aIncident:'事故报告', incidentDo:'填写下方草稿并附上证据。',
    incidentFields:['站点 / 房间','上课时间 / 事件时间','事件类型 + 经过','影响（班级 / 学员 / 设备）','已采取处理 + 结果','证据清单','待决定（退款 / 改期）'],
    aSopImg:'SOP 图片',
    accSteps:'完整处理步骤',
    accInfo:'需收集信息与完整证据清单',
    accSources:'来源参考',
    accFull:'查看完整详情',
    provenanceShort:'通用运营建议，非官方 SOP；退款、改期及政策类决定需人工批准。',
    sopMedia:'SOP 来源图片',
    noAnalysis:'图片为来源参考，依据 SOP 文件名、文件夹与文档名匹配得出。本助手不分析图片内容。',
    // ---- guided inspection workflow ----
    startInspection:'开始巡检', startInspectionSub:'引导式每周分点巡检',
    inspAckTitle:'巡检前重要提醒',
    inspAckBody:'巡检前照片必须在开始清洁或整理前拍摄；巡检后照片必须在完成整理后拍摄。巡检记录和照片必须真实、完整，不得补拍或使用历史照片代替。未按要求完成可能导致巡检记录无效，并需要重新审核或向 ALLCPR 说明。',
    inspUnderstand:'我已知晓', inspCancel:'取消', inspClose:'关闭',
    inspSite:'分点', inspStaff:'巡检人',
    inspBeforeTitle:'巡检前拍照', inspBeforeWarn:'开始清洁或整理前必须先拍巡检前照片。',
    inspAddPhoto:'添加照片',
    inspReference:'器材摆放参考',
    inspBeforeItems:['整个房间','Smart Manikin 区域','耗材 / 用品区域','门或路牌','异常 / 问题区域（如有）'],
    inspChecklistTitle:'现场检查',
    inspChecklistItems:['卫生 / 现场清洁','垃圾与垃圾袋','消毒用品够用一周','对教学设备进行消毒','Smart Manikin、iPad、AED Pads、BVM、Pocket Mask 齐全且正常','设备摆放在标准位置','iPad 与 Smart Manikin 已连接电源线','门禁 / Lockbox / Access Code 正常','摄像头在线','Wi-Fi 正常','路牌完整清晰','可见的水/电/设备安全隐患'],
    inspOk:'正常', inspFixed:'现场已处理', inspProblem:'问题 / 需支持',
    inspIssueDesc:'问题描述', inspPhotoReminder:'请拍下问题照片。', inspNeedSupport:'需要 ALLCPR 支持',
    inspAfterTitle:'巡检后拍照', inspAfterNote:'尽量保持巡检前后照片角度一致。',
    inspAfterItems:['整个房间（巡检后）','Smart Manikin 区域（巡检后）','耗材区域（巡检后）','门 / 路牌（巡检后）','修复结果照片（如有）'],
    inspReportTitle:'每周分点巡检表',
    inspReportItems:['现场检查结果','发现的问题','已采取的处理','是否需要 ALLCPR 支持'],
    inspReportDone:'已填写每周分点巡检表',
    inspUploadTitle:'上传资料',
    inspUploadItems:['巡检前照片','巡检后照片','已填写的每周分点巡检表','问题照片（如有）'],
    inspUploadNote:'上传至对应分点 Google Drive 文件夹，建议巡检当天完成。',
    inspUploadDone:'资料已上传',
    inspDoNotTitle:'注意事项',
    inspDoNotItems:['未经授权不得拆卸或维修 Smart Manikin、iPad、摄像头、门禁或类似设备。','无法现场解决的，拍照并上报 ALLCPR。','巡检记录和照片必须真实、完整。','不得使用历史照片或补拍/替代照片。'],
    inspFinish:'完成巡检',
    inspProgress:'进度',
    inspSavedCompleted:'巡检已记录——已完成',
    inspSavedNeedsSupport:'巡检已记录——需要 ALLCPR 支持',
    inspSaveError:'保存巡检失败，请重试。',
    // ---- inspection mode picker ----
    roleTitle:'选择检查类型',
    roleSubtitle:'请选择最符合当前情况的流程。',
    roleFull:'完整分点巡检',
    roleFullTag:'仅限员工 · 需要 PIN',
    roleFullDesc:'适用于分点专员完成每周 Smart Manikin 巡检。',
    roleFullHelp:'包含完整检查清单、巡检前后照片、每周分点巡检表和上传提醒。',
    roleFullPinPrompt:'完整分点巡检仅限员工。请输入员工 PIN 继续。',
    roleFullSmsPrompt:'完整分点巡检仅限员工。请验证您的员工手机号后继续。',
    roleFullPinGo:'解锁并开始',
    roleFullPinBack:'返回',
    roleQuick:'快速上课检查',
    roleQuickTag:'仅限学生 · 无需 PIN',
    roleQuickDesc:'面向学生——上课前/上课中快速检查并报告可见问题。',
    roleQuickHelp:'用于报告门口、房间、设备、iPad 或安全问题。无需员工 PIN。',
    roleCancel:'取消',
    // ---- table / station pre-check (full staff mode) ----
    tablePrecheckTitle:'桌面 / 训练站预检查',
    tablePrecheckSub:'移动或整理前，先确认 Smart Manikin 桌面/训练站上有哪些物品。',
    tablePrecheckItems:['iPad 在现场','Smart Manikin / 假人在现场','AED Training Pads 在现场','耗材区域在现场','纸巾 / 模拟纱布如有应在现场','消毒湿巾在现场','一次性手套在现场','Mask adaptors 在现场','Face shield 如有配置应在现场','Pocket Mask 在现场','BVM / 球囊面罩在现场','iPad 已连接电源','Smart Manikin 已连接电源','物品按标准位置摆放，没有明显散乱'],
    tpPresent:'正常', tpMissing:'缺失', tpProblem:'有问题',
    // ---- quick class readiness check (light user mode) ----
    quickTitle:'快速上课检查',
    quickSubtitle:'仅限学生——只报告可见问题。不要维修、移动设备、强行进入或使用员工专用门禁。',
    quickChecks:[
      {cat:'access', q:'你能进入上课区域吗？', ok:'能', issue:'不能 / 门锁了 / 无法进入', guide:'不要强行进入或使用员工专用门禁。请报告分点、课程时间，并在安全情况下拍入口照片。'},
      {cat:'room', q:'房间看起来安全吗？可以正常使用吗？', ok:'看起来正常', issue:'不安全 / 脏乱 / 被堵 / 有水或电气隐患', guide:'不要触碰安全隐患。在安全情况下拍照/录像并立即报告。', safety:true},
      {cat:'station', q:'你能看到 Smart Manikin / iPad 训练区域吗？', ok:'能', issue:'缺失 / 未布置 / 找不到', guide:'不要移动设备。在安全情况下拍照并报告问题。'},
      {cat:'ipad', q:'iPad / App 能正常打开吗？', ok:'能', issue:'不能 / 黑屏 / 打不开 / 无响应', guide:'不要重置、维修或拆卸设备。记录具体情况并报告。'},
      {cat:'manikin', q:'Smart Manikin 看起来已连接并可使用吗？', ok:'是', issue:'否 / 蓝牙 / 连接 / 数据问题', guide:'不要维修或拆卸。记录具体情况并报告。'},
      {cat:'supplies', q:'是否有明显缺失、脏乱、损坏或异常？', ok:'没有明显问题', issue:'有，存在可见问题', guide:'请报告具体问题。安全情况下拍照/录像。未经指示不要进行员工维护工作。'}
    ],
    quickName:'姓名（可选）', quickSite:'分点 / 位置', quickClassTime:'上课时间（可选）',
    quickDesc:'问题描述', quickDescPh:'简要描述你看到的情况。',
    quickPhotoTaken:'我已拍照/录像（仅在安全情况下）',
    quickUrgency:'紧急程度', quickUrgNormal:'一般', quickUrgBlocked:'无法上课', quickUrgSafety:'安全问题',
    quickSubmit:'提交快速报告',
    quickSuccess:'报告已提交，等待工作人员查看。不要维修、拆卸设备或强行进入。',
    quickSafetySuccess:'安全问题已提交。如现场不安全，请停止使用该区域并立即通知工作人员。',
    quickError:'提交失败，请重试。',
    quickSiteRequired:'请填写分点 / 位置。',
    // inspection decision chips
    ciFrequency:'巡检频率', ciBefore:'巡检前拍照', ciChecklist:'现场检查项', ciEquip:'设备/耗材',
    ciAccess:'门禁/监控/网络', ciSafety:'安全隐患', ciAfter:'巡检后拍照', ciReport:'填写巡检表',
    ciUpload:'上传资料', ciDoNot:'不得维修', ciReportAllcpr:'上报 ALLCPR', ciStart:'开始巡检',
    ciSafetyItems:['检查可见的水 / 电 / 设备安全隐患。'],
    ciReportAllcprItems:['能现场解决的立即处理。','无法现场解决的，拍照并上报 ALLCPR。'],
    ciFrequencyItems:['每个分点至少每周一次。','如 ALLCPR 通知、学员投诉或现场异常则增加频率。'],
    ciEquipItems:['Smart Manikin、iPad、AED Pads、BVM、Pocket Mask 齐全并在标准位置。','iPad 与 Smart Manikin 已连接电源线。','耗材（湿巾、手套、面罩转接头）充足。'],
    // ---- 入职认证测试 ----
    onboardingCta:'入职测试', onboardingCtaSub:'独立管理分点前先完成认证',
    onboardingTitle:'Smart Manikin 分点专员入职测试',
    onboardingSubtitle:'独立管理分点前必须通过此测试。',
    onboardingStaff:'员工姓名', onboardingSite:'分点 / 地点（可选）',
    onboardingStart:'开始测试', onboardingSubmit:'提交测试',
    onboardingLangNote:'请按显示的语言作答。可用上方按钮随时切换语言。',
    onboardingStaffRequired:'请填写员工姓名后开始。',
    onboardingProgress:'已答',
    onboardingCritical:'关键',
    onboardingPassScore:'通过线 36/40。漏答任一关键安全或记录规则将自动判为未通过。',
    onboardingResultTitle:'测试结果',
    onboardingScore:'分数',
    onboardingPassed:'通过', onboardingFailed:'未通过',
    onboardingCriticalFailed:'因关键项错误未通过',
    onboardingMissed:'答错题目', onboardingCriticalMisses:'关键错误',
    onboardingResultPassed:'通过。该员工已掌握核心分点巡检流程，可以在有监督的情况下继续现场工作。',
    onboardingResultFailedScore:'未通过。分数低于 36/40。请复习 SOP 后重新测试，通过前不要独立管理分点。',
    onboardingResultFailedCritical:'因关键项错误未通过。即使分数较高，该员工仍漏掉了必答的安全或记录规则。请复习 SOP 后重新测试，通过前不要独立管理分点。',
    onboardingRetake:'请复习 SOP 后重新测试，通过前不要独立管理分点。',
    onboardingRetakeBtn:'重新测试', onboardingDone:'关闭',
    onboardingSaveError:'提交测试失败，请重试。',
    onboardingLoadError:'加载测试失败，请重试。',
    onboardingReview:'答案解析', onboardingFromSop:'依据 SOP',
    onboardingCorrectAnswer:'正确答案', onboardingYourAnswer:'你的答案',
    onboardingBlankAnswer:'未作答', onboardingCorrectTag:'答对', onboardingWrongTag:'答错',
    // ---- field guide (bilingual SOP + operations reference) ----
    fieldGuideCta:'现场手册', fieldGuideCtaSub:'SOP 规则、排障、里程与 KPI',
    fieldGuideTitle:'现场手册',
    fieldGuideSubtitle:'来自 ALLCPR SOP 与运营文档的现场快速参考。此处不显示任何门禁密码或口令。',
    fieldGuideSource:'来源',
    fieldGuideLoadError:'加载现场手册失败，请重试。',
    fieldGuideStaffLockedOne:'有 1 个仅限员工的板块被隐藏。解锁员工权限后查看。',
    fieldGuideStaffLockedMany:'有 {n} 个仅限员工的板块被隐藏。解锁员工权限后查看。',
    fieldGuideStaffView:'员工视图 —— 已包含仅限员工的板块。',
    onbConcepts:{
      'before photos before cleaning':'先拍巡检前照片，再清洁整理',
      'no old/fake/staged photos':'不得使用旧照片或摆拍替代照片',
      'safety hazards':'识别并处理安全隐患',
      'report unresolved issues':'无法解决的问题必须拍照上报',
      'no unauthorized repair':'未经授权不得拆卸或维修设备',
      'no unauthorized electrical/network repair':'未经授权不得维修电气或网络设备',
      'real and complete records':'记录与照片必须真实、完整'
    },
    error:'无法连接到助手服务'
  }
};

function copy(){ return COPY[selectedLang] || COPY.en; }

function applyLanguage(lang){
  selectedLang = COPY[lang] ? lang : 'en';
  const c = copy();
  document.documentElement.lang = selectedLang === 'zh' ? 'zh-CN' : 'en';
  document.querySelectorAll('[data-lang]').forEach(btn => btn.classList.toggle('active', btn.dataset.lang === selectedLang));
	  document.querySelectorAll('[data-i18n]').forEach(el => { if(c[el.dataset.i18n] != null) el.textContent = c[el.dataset.i18n]; });
	  document.querySelectorAll('[data-i18n-placeholder]').forEach(el => { if(c[el.dataset.i18nPlaceholder] != null) el.placeholder = c[el.dataset.i18nPlaceholder]; });
	  buildChips();
	  renderLogs();
	  reRenderOnboardingForLang();
	  renderManagerReview();   // initial load + refresh localized labels when language changes
	  if(typeof refreshFieldGuideForLang === 'function') refreshFieldGuideForLang();
	}

function buildChips(){
  const wrap = $('#chips');
  const c = copy();
  wrap.innerHTML = '';
  c.examples.forEach((label, idx) => {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'qa';
    btn.innerHTML =
      `<span class="qa-ico" aria-hidden="true">${svg(c.exampleIcons[idx] || 'report')}</span>` +
      `<span class="qa-txt"><span class="qa-name">${esc(label)}</span>` +
      `<span class="qa-sub">${esc((c.exampleSubs||[])[idx] || '')}</span></span>`;
    btn.onclick = () => {
      wrap.querySelectorAll('.qa').forEach(el => el.classList.remove('active'));
      btn.classList.add('active');
      $('#q').value = c.exampleQuestions[idx];
      ask();
    };
    wrap.appendChild(btn);
  });
}

function list(items, ordered=false, limit=7){
  const vals = (items || []).slice(0, limit);
  if(!vals.length) return '';
  const tag = ordered ? 'ol' : 'ul';
  return `<${tag}>${vals.map(item => `<li>${esc(item)}</li>`).join('')}</${tag}>`;
}

function checklist(items, limit=7){
  const vals = (items || []).slice(0, limit);
  if(!vals.length) return '';
  return `<ul class="check-list">${vals.map(item => `<li>${esc(item)}</li>`).join('')}</ul>`;
}

function section(name, icon, inner, extraClass=''){
  if(!inner) return '';
  return `<div class="section ${extraClass}">
    <h3><span class="sico" aria-hidden="true">${svg(icon)}</span>${esc(name)}</h3>
    ${inner}</div>`;
}

function sourceTagsHTML(items, lang){
  return (items || []).map(item => {
    const label = lang === 'zh' && item === 'general operations guidance, not official SOP'
      ? `${item} / 非官方 SOP 的通用运营建议`
      : item;
    const warn = /needs|missing|not official|data not/i.test(item);
    return `<span class="${warn ? 'warn' : ''}">${esc(label)}</span>`;
  }).join('');
}

/* Generic, source-agnostic note dropped from the compact evidence list — it is a
   long reminder that lives in the full evidence list inside the accordion. */
const SAFE_PHOTO_RE = /如果安全且不影响|If it is safe and does not interfere/i;

/* Trim a bilingual "中文 / English" issue_type to its first segment for badges. */
function shortLabel(text){
  const s = String(text || '');
  const i = s.indexOf(' / ');
  return i > 0 ? s.slice(0, i) : s;
}

function dropMatch(items, re){
  return (items || []).filter(item => !re.test(String(item)));
}

/* Escalation contacts are authored as "who（why）" / "who (why)". Split so the
   owner reads as a bold chip and the reason as muted subtext. */
function escalateChips(contacts){
  const vals = (contacts || []).slice(0, 5);
  if(!vals.length) return '';
  const chips = vals.map(raw => {
    const text = String(raw).trim();
    const m = text.match(/^([^：:（(]+)[：:（(](.+)$/);
    let who = text.replace(/[。.]+$/, '');
    let why = '';
    if(m){
      who = m[1].trim();
      why = m[2].replace(/[）)。.\s]+$/, '').replace(/[）)]/g, '').trim();
    }
    return `<div class="chip">${svg('flag')}<span class="chip-txt"><b>${esc(who)}</b>${
      why ? `<span class="chip-why">${esc(why)}</span>` : ''}</span></div>`;
  }).join('');
  return `<div class="chips">${chips}</div>`;
}

function dontList(items){
  const vals = (items || []).slice(0, 4);
  if(!vals.length) return '';
  return `<ul class="dont-list">${vals.map(x =>
    `<li>${esc(String(x).replace(/^[-•]\s*/, ''))}</li>`).join('')}</ul>`;
}

function dedupeMediaItems(items){
  const seen = new Set();
  const out = [];
  (items || []).forEach(item => {
    const key = [item.url || item.path || '', item.source_file || item.source || '', item.title || ''].join('|').toLowerCase();
    if(seen.has(key)) return;
    seen.add(key);
    out.push(item);
  });
  return out;
}

function mediaGridHTML(items, c, limit=3){
  const cards = (items || []).slice(0, limit).map(item => {
    const url = item.url || item.path || '';
    // Curated captions: what the photo shows + when it applies, so the image
    // is never a bare thumbnail the user cannot interpret.
    const shows = String(item.what_it_shows || item.description || '').slice(0, 220);
    const when = String(item.when_to_show || '').slice(0, 160);
    return `<a class="media-card" href="${esc(url)}" target="_blank" rel="noopener">
      <span class="media-thumb">
        <img src="${esc(url)}" alt="${esc(item.title || '')}" loading="lazy" />
        <span class="tag">${esc(c.sopImageRef)}</span>
      </span>
      <span class="media-body">
        <p class="media-title">${esc(item.title || '')}</p>
        ${shows ? `<p class="media-desc">${esc(shows)}</p>` : ''}
        ${when ? `<p class="media-when"><strong>${esc(c.imgWhen)}</strong> ${esc(when)}</p>` : ''}
        <p class="media-src">${esc(item.source_file || item.source || item.caution || '')}</p>
      </span>
    </a>`;
  }).join('');
  return `<div class="media-grid">${cards}</div>
    <p class="media-note">${svg('alert')}<span>${esc(c.noAnalysis)}</span></p>`;
}

function mediaEmptySlim(c){
  return `<div class="media-empty slim">${svg('image')}<span>${esc(c.noMedia)}</span></div>`;
}

function chev(){
  return `<svg class="chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 9l6 6 6-6"/></svg>`;
}

function accordion(title, inner){
  if(!inner) return '';
  return `<details class="full">
      <summary>${svg('report')}<span>${esc(title)}</span>${chev()}</summary>
      <div class="acc-body">${inner}</div>
    </details>`;
}

function accSub(label, inner){
  return inner ? `<p class="acc-sub">${esc(label)}</p>${inner}` : '';
}

function olList(items){
  return (items && items.length) ? `<ol>${items.map(s => `<li>${esc(s)}</li>`).join('')}</ol>` : '';
}
function ulList(items){
  return (items && items.length) ? `<ul>${items.map(s => `<li>${esc(s)}</li>`).join('')}</ul>` : '';
}

/* Deterministic intent matchers — used to surface (never invent) source-backed
   actions and to pair "do not" warnings with a helpful next step. */
const APPROVAL_RE = /refund|reschedule|cancel|compensation|退费|退款|改期|取消|补偿/i;
const ACCESS_RE = /passcode|lockbox|gate|door|keypad|room|floor|signage|instruction video|门|门禁|大门|密码|房间|楼层|指示牌|钥匙|视频/i;
const UNDOC_RE = /no documented fix|needs engineer\/vendor|engineer\/vendor confirmation|未记录修复|未记录|不要自行编造/i;
function needsApproval(data){
  return (data.do_not_decide_without_approval || []).some(x => APPROVAL_RE.test(x))
    || (data.contacts || []).some(x => APPROVAL_RE.test(x))
    || (data.customer_communication || []).some(x => APPROVAL_RE.test(x));
}

/* One short provenance line for a panel, derived from existing source_status. */
function srcStatusLabel(data, c){
  const ss = data.source_status || [];
  if(ss.some(s => /needs official SOP|missing source|data not provided/i.test(s))) return c.ssNeedSop;
  if(ss.some(s => /Smart Manikin source/i.test(s))) return c.ssManikin;
  if(ss.some(s => /general operations/i.test(s))) return c.ssGeneral;
  if(ss.some(s => /official SOP source/i.test(s))) return c.ssOfficial;
  return '';
}

function opRefs(data){
  return Array.isArray(data.operational_references) ? data.operational_references : [];
}

function refEntries(refs, pred, limit=10){
  const out = [];
  (refs || []).forEach(ref => {
    (ref.items || []).forEach(item => {
      if(!pred || pred(item, ref)) out.push({ref, item});
    });
  });
  return out.slice(0, limit);
}

const CODE_ITEM_RE = /passcode|password|code|lockbox|wi-?fi|密码|门禁|大门|房间密码/i;
function isCodeItem(item){
  // 'restricted' = a redacted internal code (locked); 'internal' = revealed code.
  return item && (item.sensitivity === 'internal' || item.sensitivity === 'restricted')
    && CODE_ITEM_RE.test(`${item.label || ''} ${item.value || ''}`);
}

function sourceFromRefs(refs, fallback){
  const statuses = (refs || []).map(r => r.source_status).filter(Boolean);
  return statuses.length ? Array.from(new Set(statuses)).join('; ') : fallback;
}

function refActionMeta(ref, c){
  const id = ref.id || '';
  if(id.includes('power_outage')) return {label:c.aPower, icon:'bolt', sub:c.subSop};
  if(id.includes('internet_outage')) return {label:c.aNetwork, icon:'wifi', sub:c.subSop};
  if(id.includes('class_cannot_start')) return {label:c.aClassStart, icon:'flag', sub:c.subSop};
  if(id.includes('safety_emergency')) return {label:c.aSafety, icon:'alert', sub:c.subSop};
  if(id.includes('approval_prep')) return {label:c.aApprovalPrep, icon:'report', sub:c.subApproval};
  if(id.includes('completion_photo')) return {label:c.aPhoto, icon:'clip', sub:c.subDoc};
  if(id.includes('incident_report')) return {label:c.aIncident, icon:'report', sub:c.subDraft};
  if(id.includes('instructor_no_show')) return {label:c.toSupervisor, icon:'user', sub:c.subSop};
  return {label:ref.title || c.aOpRef, icon:'flag', sub:c.subSop};
}

function actionKeyForRef(ref){
  return 'ref_' + String(ref.id || ref.title || 'opref').replace(/[^a-z0-9]+/gi, '_').slice(0, 48);
}

function refEntriesHTML(entries){
  if(!entries || !entries.length) return '';
  return `<div class="oprefs">${entries.map(({ref, item}) =>
    `<div class="opref ${esc(item.sensitivity || 'normal')}">
      <span class="opref-k">${esc(item.label || '')}</span>
      <span class="opref-v">${esc(item.value || '')}</span>
      <span class="opref-src">${esc(ref.title || ref.id || '')}</span>
    </div>`).join('')}</div>`;
}

function rawChunksHTML(chunks){
  const vals = chunks || [];
  if(!vals.length) return '';
  return `<div class="oprefs">${vals.map(item =>
    `<div class="opref">
      <span class="opref-k">${esc(item.label || '')}</span>
      <span class="opref-v">${esc(item.value || '')}</span>
      <span class="opref-src">${esc(item.source || item.source_status || '')}</span>
    </div>`).join('')}</div>`;
}

/* Escalation-note draft: assembles existing fields + blank placeholders only. */
function escDraft(data, c){
  const head = `[${data.issue_type || data.scenario}]`;
  const blanks = (c.escFields || []).map(f => `${f}: ____`).join('\n');
  const ev = dropMatch(data.evidence_requested, SAFE_PHOTO_RE).slice(0, 4).map(e => '• ' + e).join('\n');
  const who = (data.contacts || []).slice(0, 3).map(x => '• ' + x).join('\n');
  const parts = [head, blanks];
  if(ev) parts.push(`${c.escEvidence}:\n${ev}`);
  if(who) parts.push(`${c.escTo}:\n${who}`);
  return parts.join('\n');
}

function incidentDraft(data, c){
  const head = `[${c.aIncident}] ${shortLabel(data.issue_type || data.scenario)}`;
  const deduped = head.replace(/^\[(.+)\]\s+\1$/, '[$1]');
  return deduped + '\n' + (c.incidentFields || []).map(f => `${f}: ____`).join('\n');
}

/* Build the decision-tree actions deterministically from existing fields. Each
   action is {key, icon, label, sub, panel?}. Pills with no panel (SOP images)
   just scroll. Nothing here invents policy, codes, or contacts. */
function buildTree(data, c){
  const sc = data.scenario || '';
  const steps = data.steps || [];
  const src = srcStatusLabel(data, c);
  const refs = opRefs(data);
  const usedRefIds = new Set();
  const A = [];

  // Scenario-primary paths first.
  if(sc === 'venue_access_issue'){
    const accessRefs = refs.filter(r => r.scenario === 'venue_access_issue');
    accessRefs.forEach(r => usedRefIds.add(r.id));
    const codeEntries = refEntries(accessRefs, item => isCodeItem(item), 8);
    const accessEntries = refEntries(accessRefs, item => !isCodeItem(item) && !(codeEntries.length && item.sensitivity === 'source_needed'), 8);
    const sourceNeeded = refEntries(accessRefs, item => item.sensitivity === 'source_needed', 2);
    const accessSteps = steps.filter(s => ACCESS_RE.test(s)).slice(0, 4);
    A.push({key:'access', icon:'lock', label:c.aAccess, sub:c.subSop, panel:{
      title:c.aAccess, useWhen:c.accessWhen,
      refEntries:accessEntries,
      doNow:accessEntries.length ? [] : (accessSteps.length ? accessSteps : steps.slice(0, 4)),
      doNot:c.accessDont, source:src,
      note:(data.sop_images || []).length ? c.accessImgNote : ''}});
    const pcLocked = !!data.passcode_ref_available && !data.staff_access_unlocked;
    const pcUnlocked = !!data.staff_access_unlocked && codeEntries.length > 0;
    A.push({key:'passcode', icon:'lock', label:c.aPasscode, sub:codeEntries.length ? c.subDoc : c.subSop, defaultOpen:codeEntries.length > 0, panel:{
      title:c.passcodeTitle,
      secure:pcUnlocked ? c.staffUnlockWarning : (codeEntries.length && !pcLocked ? c.trustedPasscode : ''),
      refEntries:codeEntries.length ? codeEntries : sourceNeeded,
      note:pcLocked ? c.staffLockedHint : (codeEntries.length ? '' : c.noTrustedPasscode),
      doNot:c.accessDont,
      source:sourceFromRefs(accessRefs, src)}});
    A.push({key:'supervisor', icon:'flag', label:c.toSupervisor, sub:c.subApproval, panel:{
      title:c.toSupervisor, useWhen:c.supervisorWhen,
      collect:c.collectShort, sendTo:[c.toSupervisor],
      doNot:c.supervisorDont, source:src}});
  }
  if(sc === 'smart_manikin_troubleshooting' && steps.length){
    const manikinRefs = refs.filter(r => r.scenario === 'smart_manikin_troubleshooting');
    manikinRefs.forEach(r => usedRefIds.add(r.id));
    const entriesById = id => refEntries(manikinRefs.filter(r => r.id === id), null, 8);
    const sub = data.smart_manikin_subissue || '';
    const defaultKey = data.documented_fix_failed_requested ? 'mfail' : ({
      ipad_pad_power_or_open:'mipad',
      bluetooth_connection:'mbt',
      training_no_data:'mtraining',
      black_screen_app_restart:'mblack',
      completion_photo:'mphoto',
      wrong_room_floor:'mroom'
    }[sub] || '');
    const def = key => key === defaultKey;
    const ipadEntries = [
      ...entriesById('smart_manikin_ipad_power_open_no_fix'),
      ...entriesById('smart_manikin_ipad_pad_setup')
    ];
    const btEntries = entriesById('smart_manikin_bluetooth_power');
    const trainingEntries = entriesById('smart_manikin_training_no_data');
    const photoEntries = entriesById('smart_manikin_completion_photo');
    const blackEntries = entriesById('smart_manikin_black_screen_no_fix');
    const roomEntries = entriesById('smart_manikin_wrong_room_floor');
    const failEntries = entriesById('smart_manikin_fix_failed_escalation');
    A.push({key:'mipad', icon:'tablet', label:c.aIpad, sub:data.documented_fix_available === false && sub === 'ipad_pad_power_or_open' ? c.subNoFix : c.subDoc, defaultOpen:def('mipad'), panel:{
      title:c.aIpad, refEntries:ipadEntries, doNow:def('mipad') ? steps.slice(0, 4) : [], sendTo:[c.toVendor], doNot:c.blackDont, source:sourceFromRefs(manikinRefs, c.ssManikin)}});
    A.push({key:'mbt', icon:'tablet', label:c.aBt, sub:c.subDoc, defaultOpen:def('mbt'), panel:{
      title:c.aBt, refEntries:btEntries, doNow:def('mbt') ? steps.slice(0, 4) : [], source:c.ssManikin}});
    A.push({key:'mtraining', icon:'tablet', label:c.aTrainingNoData, sub:c.subDoc, defaultOpen:def('mtraining'), panel:{
      title:c.aTrainingNoData, refEntries:trainingEntries, doNow:def('mtraining') ? steps.slice(0, 4) : [], source:c.ssManikin}});
    A.push({key:'mblack', icon:'alert', label:c.aBlack, sub:c.subNoFix, defaultOpen:def('mblack'), panel:{
      title:c.blackTitle, refEntries:blackEntries, doNow:def('mblack') ? steps.slice(0, 4) : c.blackDo, sendTo:[c.toVendor], doNot:c.blackDont,
      source:c.ssNeedVendor}});
    A.push({key:'mphoto', icon:'clip', label:c.aPhoto, sub:c.subDoc, defaultOpen:def('mphoto'), panel:{
      title:c.aPhoto, refEntries:photoEntries, doNow:def('mphoto') ? steps.slice(0, 4) : [], source:c.ssManikin}});
    A.push({key:'mroom', icon:'lock', label:c.aRoom, sub:c.subDoc, defaultOpen:def('mroom'), panel:{
      title:c.aRoom, refEntries:roomEntries, doNow:def('mroom') ? steps.slice(0, 4) : [], sendTo:[c.toSupervisor], source:c.ssManikin}});
    A.push({key:'mfail', icon:'alert', label:c.aFixFailed, sub:c.subNoFix, defaultOpen:def('mfail'), panel:{
      title:c.fixFailedTitle, refEntries:failEntries, doNow:c.fixFailedDo, sendTo:[c.toVendor, c.toSupervisor], doNot:c.fixFailedDont,
      source:c.ssNeedVendor}});
    A.push({key:'mvendor', icon:'flag', label:c.aVendor, sub:c.subNoFix, panel:{
      title:c.aVendor, doNow:c.fixFailedDo, sendTo:[c.toVendor, c.toSupervisor], doNot:c.fixFailedDont, source:c.ssNeedVendor}});
  }
  if(sc === 'student_checkin_issue'){
    const mismatchRefs = refs.filter(r => r.id === 'class_mismatch_checkin');
    mismatchRefs.forEach(r => usedRefIds.add(r.id));
    const mismatchEntries = refEntries(mismatchRefs, null, 8);
    A.push({key:'classmatch', icon:'user', label:c.aClassMismatch, sub:c.subSop, panel:{
      title:c.aClassMismatch,
      refEntries:mismatchEntries,
      doNow:mismatchEntries.length ? [] : steps.slice(0, 4),
      collect:(data.information_to_collect || []).slice(0, 4),
      sendTo:(data.contacts || []).slice(0, 3),
      doNot:(data.do_not_decide_without_approval || []).slice(0, 3),
      source:sourceFromRefs(mismatchRefs, src)}});
  }

  if(sc === 'smart_manikin_site_inspection'){
    refs.filter(r => r.scenario === 'smart_manikin_site_inspection').forEach(r => usedRefIds.add(r.id));
    const sub = data.issue_subtype || '';
    const ssrc = c.ssOfficial;
    const INSP_DEFAULT = {
      pre_check_photos:'ci_before', post_check_photos:'ci_after', upload_materials:'ci_upload',
      do_not_repair:'ci_donot', inspection_frequency:'ci_freq', equipment_placement:'ci_equip',
      equipment_check:'ci_equip', access_camera_wifi_signage_safety:'ci_access',
      weekly_site_check_report:'ci_report'
    };
    const inspDefKey = INSP_DEFAULT[sub] || 'ci_checklist';
    const ci = (key, icon, label, items, doNot) => A.push({
      key, icon, label, sub:c.subSop, defaultOpen:key === inspDefKey,
      panel:{title:label, doNow:items, doNot:doNot || [], source:ssrc}
    });
    ci('ci_freq', 'report', c.ciFrequency, c.ciFrequencyItems);
    ci('ci_before', 'image', c.ciBefore, c.inspBeforeItems);
    ci('ci_checklist', 'clip', c.ciChecklist, c.inspChecklistItems);
    ci('ci_equip', 'tablet', c.ciEquip, c.ciEquipItems);
    ci('ci_access', 'lock', c.ciAccess, [c.inspChecklistItems[7], c.inspChecklistItems[8], c.inspChecklistItems[9], c.inspChecklistItems[10]]);
    ci('ci_safety', 'alert', c.ciSafety, c.ciSafetyItems);
    ci('ci_after', 'image', c.ciAfter, c.inspAfterItems);
    ci('ci_report', 'report', c.ciReport, c.inspReportItems);
    ci('ci_upload', 'flag', c.ciUpload, c.inspUploadItems);
    ci('ci_donot', 'alert', c.ciDoNot, [], c.inspDoNotItems);
    ci('ci_reportallcpr', 'flag', c.ciReportAllcpr, c.ciReportAllcprItems);
    A.push({key:'ci_start', icon:'steps', label:c.ciStart, sub:c.subRef});  // opens guided modal
  }

  // Generic operational-reference paths for sourced topics that do not need
  // scenario-specific UI (power, internet, class-start, safety, reports, etc.).
  refs.filter(r => !usedRefIds.has(r.id)).forEach(ref => {
    const entries = refEntries([ref], null, 8);
    if(!entries.length) return;
    const meta = refActionMeta(ref, c);
    A.push({key:actionKeyForRef(ref), icon:meta.icon, label:meta.label, sub:meta.sub, panel:{
      title:ref.title || meta.label,
      refEntries:entries,
      doNot:(ref.do_not || []).slice(0, 4),
      source:ref.source_status || src}});
  });

  // Approval decision paths.
  if(needsApproval(data)){
    A.push({key:'refund', icon:'report', label:c.aRefund, sub:c.subApproval, panel:{
      title:c.refundTitle, useWhen:c.refundWhen, doNow:c.refundDo, collect:c.collectShort,
      sendTo:[c.toSupervisor], doNot:c.refundDont, source:src}});
    A.push({key:'resched', icon:'report', label:c.aReschedule, sub:c.subApproval, panel:{
      title:c.reschedTitle, useWhen:c.reschedWhen, doNow:c.reschedDo, collect:c.reschedCollect,
      sendTo:[c.toSupervisor], doNot:c.reschedDont, source:src}});
    A.push({key:'cancel', icon:'alert', label:c.aCancel, sub:c.subApproval, panel:{
      title:c.cancelTitle, useWhen:c.cancelWhen, doNow:c.cancelDo, collect:c.cancelCollect,
      sendTo:[c.toSupervisor], doNot:c.cancelDont, source:src}});
  }

  // Venue / property contact path.
  const hasVenue = (data.contacts || []).some(x => /venue|property|场地|物业/i.test(x))
    || ['venue_access_issue', 'electricity_outage', 'internet_outage'].includes(sc);
  if(hasVenue){
    A.push({key:'venue', icon:'flag', label:c.aVenue, sub:'', panel:{
      title:c.aVenue, useWhen:c.venueWhen, doNow:c.venueDo, collect:c.venueCollect,
      sendTo:[c.toVenue], doNot:c.venueDont, source:src}});
  }

  // Incident report draft (when class-day incident or review).
  if(sc === 'incident_report' || data.needs_human_review){
    A.push({key:'incident', icon:'report', label:c.aIncident, sub:c.subDraft, panel:{
      title:c.aIncident, doNow:[c.incidentDo], collect:c.incidentFields.slice(0, 4),
      sendTo:[c.toSupervisor], draftText:incidentDraft(data, c), source:src}});
  }

  // Customer message (allowed wording = source comm lines).
  if((data.customer_communication || []).length){
    A.push({key:'cust', icon:'chat', label:c.aCustomer, sub:'', panel:{
      title:c.aCustomer, doNow:data.customer_communication.slice(0, 3), doNot:c.custDont, source:src}});
  }

  // Draft escalation note (collapsed until clicked; copy button).
  if(data.needs_human_review && steps.length){
    A.push({key:'draft', icon:'flag', label:c.actEscNote, sub:c.subDraft, panel:{
      title:c.actEscNote, draftText:escDraft(data, c), note:c.escNoteHint}});
  }

  // SOP images — scroll to the reference section (no panel).
  if((data.sop_images || []).length){
    A.push({key:'sopimg', icon:'image', label:c.aSopImg, sub:c.subRef});
  }

  // Default-open the single panel matching the routed sub-issue, so a narrow
  // query lands on its answer (passcode / code-failed / wrong-room / wrong-
  // course / not-on-roster / certificate / incident) instead of a closed menu.
  // Smart Manikin keeps its own per-subissue default (issue_subtype is unset
  // there), so this never double-opens.
  const SUB_DEFAULT = {
    passcode_needed:'passcode', code_failed:'venue', wrong_room_floor:'access',
    wrong_course:'classmatch', not_on_roster:'classmatch',
    certificate_issue:'ref_completion_photo_certificate', fix_failed:'incident'
  };
  let want = SUB_DEFAULT[data.issue_subtype || ''];
  if(!want && sc === 'incident_report') want = 'incident';
  if(want && A.some(a => a.key === want && a.panel)){
    A.forEach(a => { if(a.panel) a.defaultOpen = (a.key === want); });
  }

  return A;
}

function treePanelHTML(key, p, c, open=false){
  const row = (label, items) => (items && items.length)
    ? `<div class="tp-row"><span class="tp-k">${esc(label)}</span><ul>${items.slice(0, 4).map(i => `<li>${esc(i)}</li>`).join('')}</ul></div>` : '';
  const refs = p.refEntries ? refEntriesHTML(p.refEntries) : '';
  const secure = p.secure ? `<p class="secure-note">${svg('shield')}<span>${esc(p.secure)}</span></p>` : '';
  let draft = '';
  if(p.draftText){
    const id = 'draft_' + key;
    draft = `<div class="tp-draft">
      <textarea id="${id}" readonly rows="6">${esc(p.draftText)}</textarea>
      <button type="button" class="tp-copy" data-copy="${id}">${svg('clip')}<span>${esc(c.copyDraft)}</span></button>
    </div>`;
  }
  return `<div class="tree-panel${open ? ' open' : ''}" data-panel="${key}">
	    <p class="tp-title">${esc(p.title)}</p>
	    ${row(c.pUseWhen, p.useWhen)}
	    ${secure}
	    ${refs}
	    ${row(c.pDoNow, p.doNow)}
    ${row(c.pCollect, p.collect)}
    ${row(c.pSendTo, p.sendTo)}
    ${row(c.pDoNot, p.doNot)}
    ${draft}
    ${p.note ? `<p class="tp-note">${svg('alert')}<span>${esc(p.note)}</span></p>` : ''}
    ${p.source ? `<p class="tp-src">${esc(c.pSource)}: ${esc(p.source)}</p>` : ''}
  </div>`;
}

function treeActionsHTML(actions, c){
  const menu = `<div class="tree-menu">${actions.map(a =>
    `<button type="button" class="pill${a.defaultOpen ? ' open' : ''}" data-act="${a.key}">
      <span class="pill-ic" aria-hidden="true">${svg(a.icon)}</span>
      <span class="pill-tx"><span class="pill-lb">${esc(a.label)}</span>${a.sub ? `<span class="pill-sb">${esc(a.sub)}</span>` : ''}</span>
    </button>`).join('')}</div>`;
  const panels = actions.filter(a => a.panel).map(a => treePanelHTML(a.key, a.panel, c, !!a.defaultOpen)).join('');
  return menu + `<div class="tree-panels">${panels}</div>`;
}

function treeHTML(data, c){
  const actions = buildTree(data, c);
  if(!actions.length) return '';
  const visible = actions.slice(0, 3);
  return section(c.treeTitle, 'steps', treeActionsHTML(visible, c));
}

function moreTreeHTML(data, c){
  const actions = buildTree(data, c).slice(3).map(a => Object.assign({}, a, {defaultOpen:false}));
  if(!actions.length) return '';
  return accordion(c.viewMoreFollowups, treeActionsHTML(actions, c));
}

/* Answer card: a complete, self-contained field guide, visible by default.
   Header (scenario / severity / human review), safety warning, every "what to
   do now" step, then the source-recorded decision tree — operational references
   surface here with the matching sub-issue open — SOP images, required
   evidence, escalation, and "do not". Only source provenance, info-to-collect,
   and the raw payload stay in one small collapsed "details" block. Nothing that
   guides the user is hidden behind a tab. */
/* The "AI-assisted summary" banner. Rendered inline by render() when the answer
   already carries AI fields, and injected on top afterwards when the async
   ai-summary request resolves (see ask()). */
function aiBannerHTML(d, c){
  if(!(d && d.ai_used && (d.ai_short_title || d.ai_summary || (d.ai_top_steps && d.ai_top_steps.length) || d.ai_clarifying_question))) return '';
  return `<div class="ac-ai">
    <span class="ac-ai-tag">${svg('bolt')}${esc(c.aiLabel)}</span>
    ${d.ai_short_title ? `<p class="ac-ai-title">${esc(d.ai_short_title)}</p>` : ''}
    ${d.ai_summary ? `<p class="ac-ai-sum">${esc(d.ai_summary)}</p>` : ''}
    ${(d.ai_top_steps && d.ai_top_steps.length) ? `<ol class="ac-ai-steps">${d.ai_top_steps.map(s => `<li>${esc(s)}</li>`).join('')}</ol>` : ''}
    ${d.ai_clarifying_question ? `<p class="ac-ai-q">${svg('alert')}<span>${esc(d.ai_clarifying_question)}</span></p>` : ''}
  </div>`;
}
/* The "SOP knowledge base" match card — the deterministic, source-backed
   fallback shown when AI is off (or as the SOP-backed grounding when the match
   comes purely from retrieval). Built entirely from source-backed fields: issue
   title, easy steps, do-not list, escalation, source label, one reference image
   with its caution, and a "confirm with staff" note for low-confidence matches. */
function sopMatchHTML(m, c){
  if(!m) return '';
  if(!m.found){
    return `<div class="ac-ai ac-sop">
      <span class="ac-ai-tag">${svg('bolt')}${esc(c.sopLabel)}</span>
      <p class="ac-ai-q">${svg('alert')}<span>${esc(m.note || c.sopNotFound)}</span></p>
    </div>`;
  }
  const steps = (m.steps || []).slice(0, 5);
  const evid = dropMatch(m.evidence_requested || [], SAFE_PHOTO_RE).slice(0, 5);
  const dont = (m.do_not || []).slice(0, 4);
  const escTo = (m.escalate_to || []).slice(0, 3);
  const srcs = (m.sources || []).map(s => s && s.label).filter(Boolean).slice(0, 3);
  const imgs = dedupeMediaItems(m.image_references || []);
  const mainImg = imgs[0];
  const note = m.needs_human_review ? (m.note || c.sopConfirm) : '';
  const evSec = evid.length ? section(c.requiredEvidence, 'clip', checklist(evid, 5)) : '';
  const esSec = escTo.length ? section(c.escalateTo, 'flag', escalateChips(escTo)) : '';
  const primaryPair = (evSec && esSec) ? `<div class="dual">${evSec}${esSec}</div>` : (evSec + esSec);
  const sourceInner =
    accSub(c.sopSourceLabel, srcs.length ? `<p class="src-list">${srcs.map(x => esc(x)).join(', ')}</p>` : '')
    + accSub(c.rawRetrievedChunks, rawChunksHTML(m.raw_retrieved_chunks || []))
    + accSub(c.fullRetrievalMatches, `<pre class="raw">${esc(JSON.stringify({
      matched_issue:m.matched_issue || '',
      confidence:m.confidence || '',
      via:m.via || '',
      note:m.note || ''
    }, null, 2))}</pre>`);
  const sourceAcc = accordion(c.viewSourceDetails, sourceInner);
  const moreImgs = imgs.length > 1 ? accordion(c.viewAdditionalImages, mediaGridHTML(imgs.slice(1), c, 99)) : '';
  return `<div class="ac-ai ac-sop">
    <span class="ac-ai-tag">${svg('bolt')}${esc(c.sopLabel)}</span>
    ${m.title ? `<p class="ac-ai-title">${esc(m.title)}</p>` : ''}
    ${m.summary ? `<p class="ac-ai-sum">${esc(m.summary)}</p>` : ''}
    ${steps.length ? `<div class="ac-sop-block"><p class="ac-now-title">${svg('bolt')}${esc(c.whatToDoNow)}</p><ol class="ac-ai-steps">${steps.map(s => `<li>${esc(s)}</li>`).join('')}</ol></div>` : ''}
    ${primaryPair}
    ${dont.length ? section(c.doNot, 'alert', `<ul class="dont-list">${dont.map(x => `<li>${esc(String(x).replace(/^[-•]\s*/, ''))}</li>`).join('')}</ul>`, 'dont') : ''}
    ${mainImg ? `<figure class="ac-sop-img"><img src="${esc(mainImg.path || mainImg.url || '')}" alt="${esc(mainImg.title || '')}" loading="lazy"><figcaption>${esc(mainImg.caution || '')}</figcaption></figure>` : ''}
    ${srcs.length ? `<p class="ac-ai-src">${esc(c.sopSourceLabel)}: ${srcs.map(x => esc(x)).join(', ')}</p>` : ''}
    ${note ? `<p class="ac-ai-q">${svg('alert')}<span>${esc(note)}</span></p>` : ''}
    <div class="accordions">${sourceAcc}${moreImgs}</div>
  </div>`;
}
function render(data){
  const c = COPY[data.language] || copy();
  const sev = (data.severity || 'info').toLowerCase();
  const review = !!data.needs_human_review;
  const isDanger = sev === 'high' || sev === 'critical';
  const hasSteps = Array.isArray(data.steps) && data.steps.length > 0;

  const scenarioLabel = shortLabel(data.issue_type || data.scenario || '');
  const head = [
    scenarioLabel ? `<span class="ac-scenario">${esc(scenarioLabel)}</span>` : '',
    `<span class="ac-sev ${isDanger ? 'sev-' + sev : ''}">${esc(data.severity || 'info')}</span>`,
    review ? `<span class="ac-review">${svg('alert')}${esc(c.needsReview)}</span>` : ''
  ].filter(Boolean).join('');

  /* AI-assisted summary — a short, source-backed rephrasing shown on top only
     when the optional AI layer is enabled. The full source-backed sections below
     are unchanged; this never replaces them. */
  const aiBanner = aiBannerHTML(data, c);

  /* Safety warning — shown for danger, or whenever a safety check is present. */
  const safety = (data.immediate_safety_check || []).slice(0, 4);
  const safetyBanner = (isDanger || safety.length)
    ? `<div class="ac-safety">${svg('alert')}<div><strong>${esc(c.safety)}</strong>${safety.length ? `<ul>${safety.map(s => `<li>${esc(s)}</li>`).join('')}</ul>` : ''}</div></div>`
    : '';

  /* What to do now — ALL steps (no cap). */
  const now = hasSteps ? data.steps
    : (Array.isArray(data.next_actions) && data.next_actions.length ? data.next_actions
    : (data.immediate_safety_check || []));
  const nowHTML = now.length
    ? `<div class="ac-now"><p class="ac-now-title">${svg('bolt')}${esc(c.whatToDoNow)}</p><ol>${now.map(s => `<li>${esc(s)}</li>`).join('')}</ol></div>`
    : (data.answer_summary ? `<p class="ac-lead">${esc(data.answer_summary)}</p>` : '');

  /* Source-recorded steps for THIS issue — shown by default, never hidden.
     Passcode/code items are excluded here; they stay in the gated passcode
     path of the decision tree so they remain staff-locked. */
  const recEntries = refEntries(opRefs(data), item => !isCodeItem(item), 12);
  const recordedSec = recEntries.length
    ? accordion(c.viewRecordedSteps, accSub(c.recordedSteps, refEntriesHTML(recEntries))) : '';

  /* Decision tree ("what do you need next?") — the interactive router for
     other paths (passcode, escalation note, incident report, etc.). */
  const treeSec = treeHTML(data, c);
  const moreTreeSec = moreTreeHTML(data, c);

  /* SOP images — show one direct image on the main card, keep extras collapsed. */
  const imgs = dedupeMediaItems(data.sop_images || []);
  const mediaSec = imgs.length
    ? `<div id="sop-images">${section(c.sopImageRef, 'image', mediaGridHTML(imgs, c, 1))}</div>` : '';
  const extraMediaSec = imgs.length > 1
    ? accordion(c.viewAdditionalImages, mediaGridHTML(imgs.slice(1), c, 99)) : '';

  /* ICPIS §21 access/wayfinding photos — present only when the backend saw a
     valid staff token. Image URLs hit the gated /api/secure-media endpoint, so
     the token is appended for the <img> requests. */
  const tok = staffToken();
  const accImgs = (data.access_media || []).map(m => ({
    url: m.url + '?staff_access_token=' + encodeURIComponent(tok),
    title: m.title || '',
    what_it_shows: m.caption || '',
    source_file: m.section || ''
  }));
  const accessMediaSec = accImgs.length
    ? accordion(c.accessPhotos, mediaGridHTML(accImgs, c, 99)) : '';

  /* Required evidence + escalation, side by side. */
  const evid = dropMatch(data.evidence_requested, SAFE_PHOTO_RE).slice(0, 6);
  const evSec = evid.length ? section(c.requiredEvidence, 'clip', checklist(evid, 6)) : '';
  const escal = escalateChips(data.contacts);
  const esSec = escal ? section(c.escalateTo, 'flag', escal) : '';
  const primaryPair = (evSec && esSec) ? `<div class="dual">${evSec}${esSec}</div>` : (evSec + esSec);

  /* Do not (approval-gated actions). */
  const dontItems = (data.do_not_decide_without_approval || []).map(x => String(x).replace(/^[-•]\s*/, ''));
  const dontSec = dontItems.length
    ? section(c.doNot, 'alert', `<ul class="dont-list">${dontItems.map(s => `<li>${esc(s)}</li>`).join('')}</ul>`, 'dont')
    : '';

  /* Secondary detail — info to collect, source provenance, retrieved chunks, raw answer. */
  const accInfo = (data.information_to_collect && data.information_to_collect.length)
    ? accSub(c.information, list(data.information_to_collect, false, 99)) : '';
  const accSources =
    `<p class="src-list">${esc((data.sources || []).length ? data.sources.join(', ') : '—')}</p>`
    + `<div class="src-tags">${sourceTagsHTML(data.source_status || [], data.language) || ''}</div>`
    + `<p class="media-note">${svg('alert')}<span>${esc(c.provenanceShort)}</span></p>`;
  const rawRetrieved = refEntriesHTML(refEntries(opRefs(data), item => !isCodeItem(item), 99));
  const detailsBlock = accordion(c.viewSourceDetails,
      accInfo
      + accSub(c.sopSourceLabel, accSources)
      + accSub(c.rawRetrievedChunks, rawRetrieved)
      + accSub(c.fullRetrievalMatches, `<pre class="raw">${esc(data.answer || '')}</pre>`)
    )
    + extraMediaSec
    + moreTreeSec;

  $('#out').innerHTML = `<div class="ans-card">
    <div class="ac-head">${head}</div>
    ${aiBanner}
    ${safetyBanner}
    ${nowHTML}
    ${treeSec}
    ${mediaSec}
    ${accessMediaSec}
    ${primaryPair}
    ${dontSec}
    <div class="accordions">${recordedSec}${detailsBlock}</div>
  </div>`;
  $('#out').style.display = 'block';
  $('#out').scrollIntoView({behavior:'smooth', block:'start'});
}

/* One delegated listener on #out drives the decision tree: pills toggle their
   inline panel (one open at a time); SOP-images pill scrolls; copy buttons copy. */
$('#out').addEventListener('click', event => {
  const copyBtn = event.target.closest('[data-copy]');
  if(copyBtn){
    const box = document.getElementById(copyBtn.dataset.copy);
    if(box){
      const text = box.value != null ? box.value : box.textContent;
      if(navigator.clipboard) navigator.clipboard.writeText(text).catch(() => {});
      else { box.removeAttribute('readonly'); box.select(); document.execCommand('copy'); box.setAttribute('readonly', ''); }
      const lbl = copyBtn.querySelector('span');
      if(lbl){ lbl.textContent = (copy().copied || 'Copied'); }
    }
    return;
  }
  const pill = event.target.closest('.pill[data-act]');
  if(!pill) return;
  const out = $('#out');
  if(pill.dataset.act === 'ci_start'){ openInspection(); return; }
  if(pill.dataset.act === 'sopimg'){
    const sec = out.querySelector('#sop-images');
    if(sec) sec.scrollIntoView({behavior:'smooth', block:'center'});
    return;
  }
  const wasOpen = pill.classList.contains('open');
  out.querySelectorAll('.pill.open').forEach(p => p.classList.remove('open'));
  out.querySelectorAll('.tree-panel.open').forEach(p => p.classList.remove('open'));
  if(!wasOpen){
    pill.classList.add('open');
    const panel = out.querySelector(`.tree-panel[data-panel="${pill.dataset.act}"]`);
    if(panel) panel.classList.add('open');
  }
});

function statusLabel(status, c){
  const map = {open:c.logOpen, watching:c.logWatching, escalated:c.logEscalated, resolved:c.logResolved,
    submitted:c.logSubmitted, needs_staff_review:c.logNeedsReview, safety_escalation:c.logSafety};
  return map[status] || status || c.logOpen;
}
/* Readiness checks (student quick check + staff site inspection) share the purple
   treatment so the log tells you at a glance it is a readiness/inspection entry. */
function isReadinessKind(kind){ return kind === 'readiness' || kind === 'inspection'; }

function fmtTime(iso){
  const d = new Date(iso || Date.now());
  if(Number.isNaN(d.getTime())) return '';
  return d.toLocaleTimeString([], {hour:'2-digit', minute:'2-digit'});
}

function renderLogs(){
  const c = copy();
  const listEl = $('#log-list');
  const detailEl = $('#log-detail');
  if(!listEl || !detailEl) return;
  if(!logCache.length){
    listEl.innerHTML = `<div class="log-empty">${esc(c.noLogs)}</div>`;
    detailEl.classList.remove('open');
    detailEl.innerHTML = '';
    return;
  }
  listEl.innerHTML = logCache.slice(0, 12).map(log => {
    const active = log.id === selectedLogId ? ' active' : '';
    const fresh = log.id === latestLogId ? ' new' : '';
    const readiness = isReadinessKind(log.kind) ? ' readiness' : '';
    const site = (!log.site || log.site === 'Unknown site') ? c.unknownSite : log.site;
    return `<button type="button" class="log-card${active}${fresh}${readiness}" data-log-id="${esc(log.id)}">
      <span class="log-meta">
        <span class="log-dot" aria-hidden="true"></span>
        <span>${esc(fmtTime(log.created_at))}</span>
        <span>${esc(site)}</span>
        ${readiness ? `<span class="log-kind">${esc(c.readinessKind)}</span>` : ''}
        <span>${esc(shortLabel(log.issue_type || log.scenario || ''))}</span>
        <span class="log-status ${esc(log.status || 'open')}">${esc(statusLabel(log.status || 'open', c))}</span>
      </span>
      <span class="log-q">${esc(log.question || '')}</span>
    </button>`;
  }).join('');
  const selected = logCache.find(log => log.id === selectedLogId) || logCache[0];
  if(selected){
    selectedLogId = selected.id;
    renderLogDetail(selected);
  }
}

function renderLogDetail(log){
  const c = copy();
  const detailEl = $('#log-detail');
  if(!detailEl) return;
  // Readiness / inspection entries are read-only here (they are managed in their
  // own flow); show the reported facts, no incident status/note actions.
  if(isReadinessKind(log.kind)){
    const d = log._detail || log;
    const isStudent = log.kind === 'readiness';
    const cats = (d.issue_categories || d.problems_found || []);
    const site = (!d.site || d.site === 'Unknown site') ? c.unknownSite : d.site;
    const listBlk = (items) => items.length ? `<ul class="ld-list">${items.map(x => `<li>${esc(x)}</li>`).join('')}</ul>` : '';
    detailEl.innerHTML = `<p class="ld-title">${esc(log.issue_type || '')}</p>
      <div class="ld-grid">
        <span class="ld-k">${esc(c.location)}</span><span class="ld-v">${esc(site)}</span>
        <span class="ld-k">${esc(c.classTime)}</span><span class="ld-v">${esc(d.class_time || '—')}</span>
        <span class="ld-k">${esc(c.guidanceGenerated)}</span><span class="ld-v">${esc(fmtTime(d.created_at))} · ${esc(statusLabel(d.status || 'submitted', c))}</span>
        ${isStudent ? `<span class="ld-k">${esc(c.logPhotoTaken)}</span><span class="ld-v">${esc(d.photo_taken ? c.yes : c.no)}</span>` : ''}
      </div>
      ${cats.length ? `<p class="ld-sub">${esc(c.logCategories)}</p>${listBlk(cats)}` : ''}
      ${d.description ? `<p class="ld-sub">${esc(c.logDescription)}</p><p class="ld-v">${esc(d.description)}</p>` : ''}`;
    detailEl.classList.add('open');
    return;
  }
  const first = (log.first_action || []).slice(0, 3);
  const ev = (log.evidence_requested || []).slice(0, 3);
  const contacts = (log.contacts || []).slice(0, 3);
  const notes = (log.notes || []).slice(-3);
  const listBlock = (items) => items.length ? `<ul class="ld-list">${items.map(x => `<li>${esc(x)}</li>`).join('')}</ul>` : '';
  detailEl.innerHTML = `<p class="ld-title">${esc(shortLabel(log.issue_type || log.scenario || ''))}</p>
    <div class="ld-grid">
      <span class="ld-k">${esc(c.location)}</span><span class="ld-v">${esc((!log.site || log.site === 'Unknown site') ? c.unknownSite : log.site)}</span>
      <span class="ld-k">${esc(c.classTime)}</span><span class="ld-v">${esc(log.class_time || '—')}</span>
      <span class="ld-k">${esc(c.guidanceGenerated)}</span><span class="ld-v">${esc(fmtTime(log.created_at))} · ${esc(statusLabel(log.status || 'open', c))}</span>
      <span class="ld-k">${esc(c.imagesCount)}</span><span class="ld-v">${esc(log.sop_image_count || 0)} · ${esc(c.refsCount)} ${esc((log.operational_reference_titles || []).length)}</span>
      <span class="ld-k">${esc(c.accessRefs)}</span><span class="ld-v">${esc(log.access_refs_shown ? c.yes : c.no)} · ${esc(c.passcodeRefs)} ${esc(log.trusted_passcode_refs_shown ? c.yes : c.no)}</span>
    </div>
    ${listBlock(first)}
    ${listBlock(ev)}
    ${listBlock(contacts)}
    ${notes.length ? listBlock(notes.map(n => `${n.created_by || 'staff'}: ${n.text || ''}`)) : ''}
    <div class="log-actions">
      <button type="button" data-log-status="watching">${esc(c.markWatching)}</button>
      <button type="button" data-log-status="escalated">${esc(c.markEscalated)}</button>
      <button type="button" data-log-status="resolved">${esc(c.markResolved)}</button>
    </div>
    <div class="note-row">
      <input id="log-note" type="text" placeholder="${esc(c.addNote)}" />
      <button type="button" data-log-note>${esc(c.addNote)}</button>
    </div>`;
  detailEl.classList.add('open');
}

/* Normalize a student quick readiness check into a log card (kind 'readiness'). */
function normalizeReadiness(r){
  const c = copy();
  const cats = (r.issue_categories || []).join(', ');
  return {
    id: r.id, kind: 'readiness', created_at: r.created_at,
    site: r.site, class_time: r.class_time,
    issue_type: c.readinessCheckLabel, status: r.status,
    question: r.description || cats || c.readinessCheckLabel,
    _detail: r,
  };
}
/* Normalize a staff full site inspection into a log card (kind 'inspection'). */
function normalizeInspection(r){
  const c = copy();
  return {
    id: r.id, kind: 'inspection', created_at: r.created_at,
    site: r.site, class_time: r.class_time || '',
    issue_type: c.siteInspectionLabel, status: r.status,
    question: r.summary || c.siteInspectionLabel,
    _detail: r,
  };
}
async function loadLogs(highlightId=''){
  try{
    // Activity-log reads are staff-gated server-side (same policy as the manager
    // review). Send the staff token so an unlocked session sees the logs; without
    // it the server returns 401 and getJSON falls back to [] (empty log view).
    const tok = (typeof staffToken === 'function') ? staffToken() : '';
    const getJSON = (url) => fetch(API_BASE + url, tok ? {headers:{'X-Staff-Access-Token': tok}} : {})
      .then(r => r.ok ? r.json() : []).catch(() => []);
    // Merge incident Q&A logs with readiness checks (student quick check) and
    // staff site inspections so the activity log shows every kind. Readiness /
    // inspection entries render purple (see renderLogs / isReadinessKind).
    const [incidents, readiness, inspections] = await Promise.all([
      getJSON('/api/incident-logs?limit=50'),
      getJSON('/api/student-site-checks?limit=50'),
      getJSON('/api/inspection-logs?limit=50'),
    ]);
    logCache = (incidents || []).map(l => Object.assign({kind:'incident'}, l))
      .concat((readiness || []).map(normalizeReadiness))
      .concat((inspections || []).map(normalizeInspection))
      .sort((a, b) => String(b.created_at || '').localeCompare(String(a.created_at || '')));
    if(highlightId) latestLogId = highlightId;
    if(highlightId) selectedLogId = highlightId;
    else if(!selectedLogId && logCache[0]) selectedLogId = logCache[0].id;
    renderLogs();
  }catch(err){
    const c = copy();
    const listEl = $('#log-list');
    if(listEl) listEl.innerHTML = `<div class="log-empty">${esc(c.error)}: ${esc(err.message)}</div>`;
  }
}

async function patchLog(logId, payload){
  const tok = (typeof staffToken === 'function') ? staffToken() : '';
  const headers = {'content-type':'application/json'};
  if(tok) headers['X-Staff-Access-Token'] = tok;
  const resp = await fetch(API_BASE + '/api/incident-logs/' + encodeURIComponent(logId), {
    method:'PATCH',
    headers,
    body:JSON.stringify(payload)
  });
  if(!resp.ok) throw new Error('HTTP ' + resp.status);
  const updated = await resp.json();
  logCache = logCache.map(log => log.id === updated.id ? updated : log);
  selectedLogId = updated.id;
  renderLogs();
}

$('#log-refresh').addEventListener('click', () => loadLogs());
$('#log-list').addEventListener('click', event => {
  const card = event.target.closest('[data-log-id]');
  if(!card) return;
  selectedLogId = card.dataset.logId;
  renderLogs();
});
$('#log-detail').addEventListener('click', event => {
  const statusBtn = event.target.closest('[data-log-status]');
  const noteBtn = event.target.closest('[data-log-note]');
  if(statusBtn && selectedLogId){
    patchLog(selectedLogId, {status:statusBtn.dataset.logStatus}).catch(() => {});
    return;
  }
  if(noteBtn && selectedLogId){
    const box = $('#log-note');
    const note = box ? box.value.trim() : '';
    if(note){
      patchLog(selectedLogId, {note}).then(() => { if(box) box.value = ''; }).catch(() => {});
    }
  }
});

function setBusy(on){
  const btn = $('#go');
  const status = $('#status');
  btn.disabled = on;
  if(on){
    $('#status-text').textContent = copy().asking;
    status.classList.add('show');
  }else{
    status.classList.remove('show');
  }
}

async function ask(){
  const q = $('#q').value.trim();
  if(!q){ $('#q').focus(); return; }
	  const ctx = {lang:selectedLang, audience:'internal', browser_timestamp:new Date().toISOString()};
  if($('#site').value.trim()) ctx.site = $('#site').value.trim();
  if($('#ctime').value.trim()) ctx.class_time = $('#ctime').value.trim();
  if($('#att').value.trim()) ctx.attachments = [{type:'note', description:$('#att').value.trim()}];

  const body = {question:q, context:ctx};
  const tok = staffToken();
  if(tok) body.staff_access_token = tok;

  const seq = ++askSeq;
  setBusy(true);
  try{
    const resp = await fetch(API_BASE + '/api/agents/autocpr-site-manager/ask', {
      method:'POST',
      headers:{'content-type':'application/json'},
      body:JSON.stringify(body)
    });
    if(!resp.ok) throw new Error('HTTP ' + resp.status);
    const data = await resp.json();
    if(seq !== askSeq) return;                 // a newer ask superseded this one
    render(data);
    // Optional AI summary: fetch it separately and pop it in on top when ready,
    // so the deterministic instructions never wait on the model.
    if(data.ai_pending || (tok && data.sop_assist_pending)) fetchAiSummary(q, ctx, tok, data.incident_log_id, seq, !!data.ai_pending);
    if(data.incident_log_id) await loadLogs(data.incident_log_id);
  }catch(err){
    if(seq !== askSeq) return;
    $('#out').innerHTML = `<div class="err">${esc(copy().error)}: ${esc(err.message)}</div>`;
    $('#out').style.display = 'block';
  }finally{
    setBusy(false);
  }
}

/* Fetch the AI summary after the deterministic answer is already on screen. Shows
   a small "preparing…" chip on top of the card, then replaces it with the banner
   (or removes it silently on failure / when AI returns nothing). A sequence guard
   ignores results from a question the user has since replaced. */
function fetchAiSummary(q, ctx, tok, logId, seq, aiPending){
  if(!tok && !aiPending) return;
  const card = $('#out .ans-card');
  if(!card) return;
  const head = card.querySelector('.ac-head');
  const ph = document.createElement('div');
  // AI path → indigo "Preparing AI summary"; SOP-only path → teal "Searching SOP".
  ph.className = aiPending ? 'ac-ai ac-ai-loading' : 'ac-ai ac-sop ac-ai-loading';
  const loadingText = aiPending ? copy().aiLoading : copy().sopLoading;
  ph.innerHTML = `<span class="ac-ai-tag"><span class="ai-spin" aria-hidden="true"></span>${esc(loadingText)}</span>`;
  if(head) head.after(ph); else card.prepend(ph);

  const body = {question:q, context:Object.assign({}, ctx, {incident_log_id:logId || ''})};
  if(tok) body.staff_access_token = tok;
  const clear = () => { const p = ($('#out .ans-card') || document).querySelector('.ac-ai-loading'); if(p) p.remove(); };
  fetch(API_BASE + '/api/agents/autocpr-site-manager/ai-summary', {
    method:'POST', headers:{'content-type':'application/json'}, body:JSON.stringify(body)
  }).then(r => r.ok ? r.json() : null).then(ai => {
    if(seq !== askSeq){ clear(); return; }
    const cur = $('#out .ans-card');
    const placeholder = cur ? cur.querySelector('.ac-ai-loading') : null;
    // Prefer the AI-authored banner; fall back to the deterministic SOP match.
    const html = (ai && ai.ai_used) ? aiBannerHTML(ai, copy())
      : (ai && ai.sop_match) ? sopMatchHTML(ai.sop_match, copy()) : '';
    if(!html){ if(placeholder) placeholder.remove(); return; }
    const tmp = document.createElement('div'); tmp.innerHTML = html;
    const banner = tmp.firstElementChild;
    banner.classList.add('ac-ai-pop');
    if(placeholder) placeholder.replaceWith(banner);
    else { const h = cur && cur.querySelector('.ac-head'); if(h) h.after(banner); }
  }).catch(clear);
}

let askSeq = 0;
$('#go').onclick = ask;
$('#q').addEventListener('keydown', event => {
  if((event.metaKey || event.ctrlKey) && event.key === 'Enter') ask();
});

/* ---------- guided inspection workflow ----------
   A required acknowledgement gates the checklist. The reminder only states that an
   incomplete/invalid record may require review or explanation to ALLCPR (no legal
   wording). Only checklist statuses and photo-step acknowledgements are saved;
   no images or local paths. */
let inspState = null;
function newInspState(){
  return {acknowledged:false, acknowledgedAt:'', startedAt:'', before:{}, after:{}, report:false, upload:{}, items:[],
    tablePrecheck:[], photos:{before:{}, after:{}, issue:{}}};
}
function openInspection(){
  inspState = newInspState();
  const c = copy();
  if($('#insp-ack-body')) $('#insp-ack-body').textContent = c.inspAckBody;
  if($('#insp-ack')) $('#insp-ack').hidden = false;
  if($('#insp-flow')) $('#insp-flow').hidden = true;     // flow cannot start until acknowledged
  if($('#insp-save-msg')) $('#insp-save-msg').hidden = true;
  const ov = $('#insp-overlay');
  if(ov){ ov.hidden = false; ov.setAttribute('aria-hidden', 'false'); }
}
function closeInspection(){
  const ov = $('#insp-overlay');
  if(ov){ ov.hidden = true; ov.setAttribute('aria-hidden', 'true'); }
}
function acknowledgeInspection(){
  if(!inspState) inspState = newInspState();
  inspState.acknowledged = true;
  inspState.acknowledgedAt = new Date().toISOString();
  inspState.startedAt = new Date().toISOString();
  if($('#insp-ack')) $('#insp-ack').hidden = true;
  if($('#insp-flow')) $('#insp-flow').hidden = false;
  // prefill site/staff from the context fields if present
  if($('#insp-site') && $('#site') && $('#site').value.trim()) $('#insp-site').value = $('#site').value.trim();
  renderInspectionSections();
  loadInspectionReference();
}
/* Source-backed equipment placement reference (the page-3 diagram). Shown in
   both the staff Full Site Inspection and the student Quick Class Readiness
   Check so a light user can compare the actual station to the standard setup.
   The backend caution ("Reference only; do not repair or dismantle equipment.")
   is rendered so the picture is never read as a repair instruction. */
async function loadReferenceInto(boxSel){
  const box = $(boxSel);
  if(!box) return;
  const c = copy();
  try{
    const lang = selectedLang === 'zh' ? 'zh' : 'en';
    const resp = await fetch(API_BASE + '/api/inspection-reference?lang=' + lang);
    if(!resp.ok){ box.hidden = true; return; }
    const items = await resp.json();
    if(!items || !items.length){ box.hidden = true; return; }
    const caution = items[0].caution || c.noAnalysis;
    box.innerHTML = `<p class="insp-ref-title">${svg('image')}${esc(c.inspReference)}</p>` +
      items.slice(0, 2).map(it =>
        `<a href="${esc(it.url)}" target="_blank" rel="noopener"><img class="insp-ref-img" src="${esc(it.url)}" alt="${esc(it.title || '')}" loading="lazy" /></a>`
      ).join('') +
      `<p class="insp-ref-note">${svg('alert')} ${esc(caution)}</p>`;
    box.hidden = false;
  }catch(e){ box.hidden = true; }
}
function loadInspectionReference(){ return loadReferenceInto('#insp-reference'); }
function loadQuickReference(){ return loadReferenceInto('#quick-reference'); }
function inspSec(title, icon, inner, cls){
  return `<div class="insp-sec ${cls||''}"><p class="insp-sec-title">${svg(icon)}${esc(title)}</p>${inner}</div>`;
}
function inspCheckList(items, group){
  return items.map((label, i) =>
    `<label class="insp-check"><input type="checkbox" data-insp-check="${group}" data-i="${i}" /><span>${esc(label)}</span></label>`
  ).join('');
}
function inspThumbs(photos){
  return (photos || []).map(p => `<img class="insp-thumb" src="${p.url}" alt="${esc(p.name || '')}" />`).join('');
}
/* Photo steps: real camera/file capture + inline thumbnail preview. Previews are
   client-side only (object URLs); the log stores whether a photo was attached and
   how many — never raw image bytes. Archival still goes to the site Google Drive
   folder per SOP. */
function inspPhotoList(items, group){
  const c = copy();
  return items.map((label, i) => {
    const checked = inspState.before && inspState[group][i] ? ' checked' : '';
    return `<div class="insp-photo-item">
      <div class="insp-photo-row">
        <label class="insp-check"><input type="checkbox" data-insp-check="${group}" data-i="${i}"${checked} /><span>${esc(label)}</span></label>
        <label class="insp-photo-add">
          <input type="file" accept="image/*" capture="environment" multiple hidden data-insp-photo="${group}" data-i="${i}" />
          ${svg('image')}<span>${esc(c.inspAddPhoto)}</span>
        </label>
      </div>
      <div class="insp-thumbs" data-thumbs="${group}-${i}">${inspThumbs(inspState.photos[group][i])}</div>
    </div>`;
  }).join('');
}
/* Table / Station Pre-check: a compact card staff complete BEFORE moving
   anything, so the station can be compared against the standard setup. It only
   records what is present/missing/has a problem — never a repair instruction. */
function inspPrecheck(stepNo){
  const c = copy();
  const items = c.tablePrecheckItems || [];
  if(!inspState.tablePrecheck.length){
    inspState.tablePrecheck = items.map(() => ({status:'', issue:''}));
  }
  const rows = items.map((label, i) => {
    const st = inspState.tablePrecheck[i] || {status:''};
    const btn = (val, lab, selcls) =>
      `<button type="button" class="insp-st${st.status === val ? ' '+selcls : ''}" data-tp-status="${i}" data-val="${val}">${esc(lab)}</button>`;
    const showIssue = st.status === 'missing' || st.status === 'problem';
    return `<div class="insp-item">
      <div class="insp-item-name">${esc(label)}</div>
      <div class="insp-statuses">
        ${btn('present', c.tpPresent, 'sel-ok')}${btn('missing', c.tpMissing, 'sel-missing')}${btn('problem', c.tpProblem, 'sel-problem')}
      </div>
      <div class="insp-issue" data-tp-issue="${i}" ${showIssue ? '' : 'hidden'}>
        <input type="text" data-tp-issue-input="${i}" placeholder="${esc(c.inspIssueDesc)}" value="${esc(st.issue || '')}" />
        <p class="insp-photo-note">${esc(c.inspPhotoReminder)} · ${esc(c.inspNeedSupport)}</p>
      </div>
    </div>`;
  }).join('');
  const title = (stepNo ? stepNo + '. ' : '') + c.tablePrecheckTitle;
  return inspSec(title, 'clip',
    `<p class="insp-sec-sub">${esc(c.tablePrecheckSub)}</p>${rows}`, 'precheck');
}
function renderInspectionSections(){
  const c = copy();
  const wrap = $('#insp-sections');
  if(!wrap) return;
  if(!inspState.items.length){
    inspState.items = (c.inspChecklistItems || []).map(() => ({status:'', issue:''}));
  }
  // Ordered, numbered steps per the SOP: before photos come first (take them
  // before touching anything), then the table/station pre-check, then the rest.
  const before = inspSec('1. ' + c.inspBeforeTitle, 'image',
    `<p class="insp-sec-warn">${svg('alert')} ${esc(c.inspBeforeWarn)}</p>${inspPhotoList(c.inspBeforeItems, 'before')}`);
  const precheck = inspPrecheck(2);
  const checklist = inspSec('3. ' + c.inspChecklistTitle, 'clip',
    (c.inspChecklistItems || []).map((label, i) => {
      const st = inspState.items[i] || {status:''};
      const btn = (val, lab, selcls) =>
        `<button type="button" class="insp-st${st.status === val ? ' '+selcls : ''}" data-insp-status="${i}" data-val="${val}">${esc(lab)}</button>`;
      return `<div class="insp-item">
        <div class="insp-item-name">${esc(label)}</div>
        <div class="insp-statuses">
          ${btn('ok', c.inspOk, 'sel-ok')}${btn('fixed', c.inspFixed, 'sel-fixed')}${btn('problem', c.inspProblem, 'sel-problem')}
        </div>
        <div class="insp-issue" data-insp-issue="${i}" ${st.status === 'problem' ? '' : 'hidden'}>
          <input type="text" data-insp-issue-input="${i}" placeholder="${esc(c.inspIssueDesc)}" value="${esc(st.issue || '')}" />
          <label class="insp-photo-add" style="margin-top:7px">
            <input type="file" accept="image/*" capture="environment" multiple hidden data-insp-issue-photo="${i}" />
            ${svg('image')}<span>${esc(c.inspAddPhoto)}</span>
          </label>
          <div class="insp-thumbs" data-issue-thumbs="${i}">${inspThumbs(inspState.photos.issue[i])}</div>
          <p class="insp-photo-note">${esc(c.inspPhotoReminder)} · ${esc(c.inspNeedSupport)}</p>
        </div>
      </div>`;
    }).join(''));
  const after = inspSec('4. ' + c.inspAfterTitle, 'image',
    `<p class="insp-sec-warn">${esc(c.inspAfterNote)}</p>${inspPhotoList(c.inspAfterItems, 'after')}`);
  const report = inspSec('5. ' + c.inspReportTitle, 'report',
    `<ul>${(c.inspReportItems || []).map(x => `<li>${esc(x)}</li>`).join('')}</ul>
     <label class="insp-check"><input type="checkbox" data-insp-report /><span>${esc(c.inspReportDone)}</span></label>`);
  const upload = inspSec('6. ' + c.inspUploadTitle, 'flag',
    `${inspCheckList(c.inspUploadItems, 'upload')}<p class="insp-note-row">${esc(c.inspUploadNote)}</p>`);
  const donot = inspSec(c.inspDoNotTitle, 'alert',
    `<ul>${(c.inspDoNotItems || []).map(x => `<li>${esc(x)}</li>`).join('')}</ul>`, 'donot');
  wrap.innerHTML = before + precheck + checklist + after + report + upload + donot;
  updateInspProgress();
}
function updateInspProgress(){
  const c = copy();
  const before = Object.values(inspState.before).filter(Boolean).length;
  const after = Object.values(inspState.after).filter(Boolean).length;
  const upload = Object.values(inspState.upload).filter(Boolean).length;
  const itemsDone = inspState.items.filter(i => i.status).length;
  const done = before + after + upload + itemsDone + (inspState.report ? 1 : 0);
  const total = (c.inspBeforeItems||[]).length + (c.inspAfterItems||[]).length + (c.inspUploadItems||[]).length
    + (c.inspChecklistItems||[]).length + 1;
  const pct = total ? Math.round(done / total * 100) : 0;
  if($('#insp-bar-fill')) $('#insp-bar-fill').style.width = pct + '%';
  if($('#insp-progress-label')) $('#insp-progress-label').textContent = `${c.inspProgress}: ${pct}%`;
}
async function finishInspection(){
  const c = copy();
  const enItems = COPY.en.inspChecklistItems || [];
  const mapChecks = (group, labelsEn) => {
    const out = {};
    labelsEn.forEach((lab, i) => { out[lab] = !!inspState[group][i]; });
    return out;
  };
  const items = (inspState.items || []).map((it, i) => ({
    item: enItems[i] || ('item_' + i),
    status: it.status || 'pending',
    issue: it.issue || '',
    fixed_on_site: it.status === 'fixed',
    needs_support: it.status === 'problem'
  }));
  const problems = items.filter(i => i.needs_support).map(i => i.issue || i.item);
  // Table/Station pre-check — a safe {items, counts} object; no repair actions.
  const enTP = COPY.en.tablePrecheckItems || [];
  const tpItems = (inspState.tablePrecheck || []).map((it, i) => ({
    item: enTP[i] || ('tp_' + i),
    status: it.status || 'pending',
    issue: it.issue || '',
    needs_support: it.status === 'missing' || it.status === 'problem'
  }));
  const tpProblems = tpItems.filter(i => i.needs_support).map(i => i.issue || i.item);
  const tablePrecheck = {
    items: tpItems,
    missing_count: tpItems.filter(i => i.status === 'missing').length,
    problem_count: tpItems.filter(i => i.status === 'problem').length
  };
  const payload = {
    site: ($('#insp-site') && $('#insp-site').value.trim()) || '',
    staff: ($('#insp-staff') && $('#insp-staff').value.trim()) || '',
    started_at: inspState.startedAt,
    completed_at: new Date().toISOString(),
    inspection_warning_acknowledged: !!inspState.acknowledged,
    acknowledged_at: inspState.acknowledgedAt,
    before_photo_checks: mapChecks('before', COPY.en.inspBeforeItems || []),
    site_checklist_items: items,
    post_photo_checks: mapChecks('after', COPY.en.inspAfterItems || []),
    weekly_report_completed: !!inspState.report,
    upload_completed: (COPY.en.inspUploadItems || []).every((_, i) => inspState.upload[i]),
    problems_found: problems.concat(tpProblems),
    fixed_on_site_count: items.filter(i => i.fixed_on_site).length,
    needs_support_count: items.filter(i => i.needs_support).length + tpItems.filter(i => i.needs_support).length,
    inspection_actor_type: 'staff',
    inspection_mode: 'full_site_inspection',
    table_precheck: tablePrecheck,
    language: selectedLang
  };
  const msg = $('#insp-save-msg');
  try{
    const resp = await fetch(API_BASE + '/api/inspection-logs', {
      method:'POST', headers:{'content-type':'application/json'}, body:JSON.stringify(payload)
    });
    if(!resp.ok) throw new Error('HTTP ' + resp.status);
    const saved = await resp.json();
    if(msg){
      const needs = saved.status === 'needs_support';
      msg.textContent = needs ? c.inspSavedNeedsSupport : c.inspSavedCompleted;
      msg.className = 'insp-save-msg ' + (needs ? 'support' : 'ok');
      msg.hidden = false;
    }
    const fin = $('#insp-finish');
    if(fin){ fin.textContent = c.inspClose; fin.dataset.done = '1'; }
    if(typeof loadLogs === 'function') loadLogs();  // surface it in the activity log (purple)
  }catch(e){
    if(msg){ msg.textContent = c.inspSaveError; msg.className = 'insp-save-msg err'; msg.hidden = false; }
  }
}
(function wireInspection(){
  const cta = $('#start-inspection');
  if(cta) cta.onclick = openRolePicker;
  const ackOk = $('#insp-ack-ok'), ackCancel = $('#insp-ack-cancel'), closeBtn = $('#insp-close'), finish = $('#insp-finish'), overlay = $('#insp-overlay');
  if(ackOk) ackOk.onclick = acknowledgeInspection;
  if(ackCancel) ackCancel.onclick = closeInspection;
  if(closeBtn) closeBtn.onclick = closeInspection;
  if(overlay) overlay.addEventListener('click', e => { if(e.target === overlay) closeInspection(); });
  if(finish) finish.onclick = () => { if(finish.dataset.done === '1'){ closeInspection(); } else { finishInspection(); } };
  const sections = $('#insp-sections');
  if(sections) sections.addEventListener('click', e => {
    const tpBtn = e.target.closest('[data-tp-status]');
    if(tpBtn){
      const i = +tpBtn.dataset.tpStatus, val = tpBtn.dataset.val;
      inspState.tablePrecheck[i] = inspState.tablePrecheck[i] || {status:'', issue:''};
      inspState.tablePrecheck[i].status = val;
      renderInspectionSections();
      return;
    }
    const stBtn = e.target.closest('[data-insp-status]');
    if(stBtn){
      const i = +stBtn.dataset.inspStatus, val = stBtn.dataset.val;
      inspState.items[i] = inspState.items[i] || {status:'', issue:''};
      inspState.items[i].status = val;
      renderInspectionSections();
    }
  });
  if(sections) sections.addEventListener('input', e => {
    const chk = e.target.closest('[data-insp-check]');
    if(chk){ const g = chk.dataset.inspCheck; inspState[g][+chk.dataset.i] = chk.checked; updateInspProgress(); return; }
    const rep = e.target.closest('[data-insp-report]');
    if(rep){ inspState.report = rep.checked; updateInspProgress(); return; }
    const tpIssue = e.target.closest('[data-tp-issue-input]');
    if(tpIssue){ const i = +tpIssue.dataset.tpIssueInput; if(inspState.tablePrecheck[i]) inspState.tablePrecheck[i].issue = tpIssue.value; return; }
    const issue = e.target.closest('[data-insp-issue-input]');
    if(issue){ const i = +issue.dataset.inspIssueInput; if(inspState.items[i]) inspState.items[i].issue = issue.value; }
  });
  // Real photo capture/upload: preview thumbnails inline; store previews in state
  // (object URLs) so they survive re-renders. Raw bytes are never sent to the log.
  const addThumbs = (files, store, container) => {
    Array.from(files).forEach(file => {
      if(!file.type || !file.type.startsWith('image/')) return;
      const url = URL.createObjectURL(file);
      store.push({url, name:file.name});
      if(container){ const img = document.createElement('img'); img.className = 'insp-thumb'; img.src = url; img.alt = file.name; container.appendChild(img); }
    });
  };
  if(sections) sections.addEventListener('change', e => {
    const photo = e.target.closest('[data-insp-photo]');
    if(photo && photo.files && photo.files.length){
      const group = photo.dataset.inspPhoto, i = +photo.dataset.i;
      inspState.photos[group][i] = inspState.photos[group][i] || [];
      addThumbs(photo.files, inspState.photos[group][i], sections.querySelector(`[data-thumbs="${group}-${i}"]`));
      const cb = sections.querySelector(`[data-insp-check="${group}"][data-i="${i}"]`);
      if(cb){ cb.checked = true; inspState[group][i] = true; }
      photo.value = '';
      updateInspProgress();
      return;
    }
    const ip = e.target.closest('[data-insp-issue-photo]');
    if(ip && ip.files && ip.files.length){
      const i = +ip.dataset.inspIssuePhoto;
      inspState.photos.issue[i] = inspState.photos.issue[i] || [];
      addThumbs(ip.files, inspState.photos.issue[i], sections.querySelector(`[data-issue-thumbs="${i}"]`));
      ip.value = '';
    }
  });
})();

/* ---------- inspection mode picker ----------
   Start Inspection opens a subtle workflow choice rather than the full staff
   checklist directly: "Full Site Inspection" (staff) opens the existing flow;
   "Quick Class Readiness Check" (light user) opens the short report-only flow. */
function roleShowStep(step){
  if($('#role-phone-step')) $('#role-phone-step').hidden = step !== 'phone';
  if($('#role-code-step')) $('#role-code-step').hidden = step !== 'code';
}
function resetRoleView(){
  // Show the two choices; hide the staff SMS gate. Called whenever the picker
  // opens/closes so Full Site Inspection always re-verifies each session.
  if($('#role-choices')) $('#role-choices').hidden = false;
  if($('#role-pin')) $('#role-pin').hidden = true;
  if($('#role-pin-back')) $('#role-pin-back').hidden = true;
  if($('#role-pin-err')) $('#role-pin-err').hidden = true;
  rolePhone = '';
  roleShowStep('phone');
  if($('#role-phone-input')) $('#role-phone-input').value = '';
  if($('#role-code-input')) $('#role-code-input').value = '';
  if($('#role-devcode')) $('#role-devcode').hidden = true;
}
function openRolePicker(){
  resetRoleView();
  const ov = $('#role-overlay');
  if(ov){ ov.hidden = false; ov.setAttribute('aria-hidden', 'false'); }
}
function closeRolePicker(){
  const ov = $('#role-overlay');
  if(ov){ ov.hidden = true; ov.setAttribute('aria-hidden', 'true'); }
  resetRoleView();
}
// Full Site Inspection is staff-only: it requires a valid staff PIN before the
// guided checklist opens. If a staff token is already held this session, skip
// straight in; otherwise reveal the inline PIN gate.
let rolePhone = '';
function showRolePinGate(){
  if($('#role-choices')) $('#role-choices').hidden = true;
  if($('#role-pin')) $('#role-pin').hidden = false;
  if($('#role-pin-back')) $('#role-pin-back').hidden = false;
  roleShowStep('phone');
  const inp = $('#role-phone-input');
  if(inp){ inp.value = ''; inp.focus(); }
}
async function roleSendCode(){
  const c = copy();
  const inp = $('#role-phone-input'), err = $('#role-pin-err'), btn = $('#role-send-code');
  const phone = inp ? inp.value.trim() : '';
  if(err) err.hidden = true;
  if(!phone){ if(inp) inp.focus(); return; }
  if(btn) btn.disabled = true;
  try{
    const r = await apiRequestCode(phone, selectedLang);
    if(r.status === 503){
      // Staff access not configured on this deploy — can't gate what isn't set;
      // let the inspection proceed rather than locking staff out entirely.
      closeRolePicker(); openInspection(); return;
    }
    if(!r.ok){ if(err){ err.textContent = smsErrorText(r.status, c); err.hidden = false; } return; }
    rolePhone = phone;
    roleShowStep('code');
    const sent = $('#role-sent'); if(sent) sent.textContent = c.smsSentTo.replace('{phone}', phone);
    showDevCode($('#role-devcode'), r.data, c);
    const ci = $('#role-code-input'); if(ci){ ci.value = ''; ci.focus(); }
  }catch(e){ if(err){ err.textContent = c.smsError; err.hidden = false; } }
  finally{ if(btn) btn.disabled = false; }
}
async function roleVerifyCode(){
  const c = copy();
  const inp = $('#role-code-input'), err = $('#role-pin-err');
  const code = inp ? inp.value.trim() : '';
  if(err) err.hidden = true;
  if(!code){ if(inp) inp.focus(); return; }
  try{
    const r = await apiVerifyCode(rolePhone, code);
    if(!r.ok){ if(err){ err.textContent = smsErrorText(r.status, c); err.hidden = false; } if(inp) inp.select(); return; }
    setStaffToken(r.data.token || '');   // reveals staff-gated panels for the session
    closeRolePicker();
    openInspection();
  }catch(e){ if(err){ err.textContent = c.smsError; err.hidden = false; } }
}
function startFullInspection(){
  if(staffToken()){ closeRolePicker(); openInspection(); return; }
  showRolePinGate();
}
(function wireRolePicker(){
  const full = $('#role-full'), quick = $('#role-quick'), cancel = $('#role-cancel'), close = $('#role-close'), overlay = $('#role-overlay');
  const back = $('#role-pin-back');
  if(full) full.onclick = startFullInspection;
  if(quick) quick.onclick = () => { closeRolePicker(); openQuickCheck(); };
  if($('#role-send-code')) $('#role-send-code').onclick = roleSendCode;
  if($('#role-verify-code')) $('#role-verify-code').onclick = roleVerifyCode;
  if(back) back.onclick = resetRoleView;
  if($('#role-phone-input')) $('#role-phone-input').addEventListener('keydown', e => { if(e.key === 'Enter') roleSendCode(); });
  if($('#role-code-input')) $('#role-code-input').addEventListener('keydown', e => { if(e.key === 'Enter') roleVerifyCode(); });
  if(cancel) cancel.onclick = closeRolePicker;
  if(close) close.onclick = closeRolePicker;
  if(overlay) overlay.addEventListener('click', e => { if(e.target === overlay) closeRolePicker(); });
})();

/* ---------- quick class readiness check ----------
   A light, report-only workflow. Reports visible problems (access, room,
   station, iPad, manikin, supplies) to /api/student-site-checks. Never includes
   staff duties, passcodes, staff PIN, manager review, upload, or repair steps. A
   safety concern is submitted with a safety_escalation status server-side. */
let quickState = null;
function newQuickState(){ return {items:{}, urgency:'normal'}; }
function openQuickCheck(){
  quickState = newQuickState();
  renderQuickChecks();
  renderQuickReport();
  loadQuickReference();
  if($('#quick-save-msg')) $('#quick-save-msg').hidden = true;
  const submit = $('#quick-submit');
  if(submit){ submit.textContent = copy().quickSubmit; delete submit.dataset.done; }
  const ov = $('#quick-overlay');
  if(ov){ ov.hidden = false; ov.setAttribute('aria-hidden', 'false'); }
}
function closeQuickCheck(){
  const ov = $('#quick-overlay');
  if(ov){ ov.hidden = true; ov.setAttribute('aria-hidden', 'true'); }
}
function renderQuickChecks(){
  const c = copy();
  const wrap = $('#quick-checks');
  if(!wrap) return;
  wrap.innerHTML = (c.quickChecks || []).map((it, i) => {
    const sel = quickState.items[it.cat];
    const opt = (val, lab, selcls) =>
      `<button type="button" class="quick-opt${sel === val ? ' '+selcls : ''}" data-quick-opt="${it.cat}" data-val="${val}">${esc(lab)}</button>`;
    return `<div class="quick-item">
      <p class="quick-q">${i+1}. ${esc(it.q)}</p>
      <div class="quick-opts">${opt('ok', it.ok, 'sel-ok')}${opt('issue', it.issue, 'sel-issue')}</div>
      <div class="quick-guide" data-quick-guide="${it.cat}" ${sel === 'issue' ? '' : 'hidden'}>${svg('alert')}<span>${esc(it.guide)}</span></div>
    </div>`;
  }).join('');
}
function renderQuickReport(){
  const c = copy();
  const wrap = $('#quick-report');
  if(!wrap) return;
  const urg = quickState.urgency;
  const ub = (val, lab, safety) =>
    `<button type="button" class="quick-urg-btn${urg === val ? (safety ? ' sel-safety' : ' sel') : ''}" data-quick-urg="${val}">${esc(lab)}</button>`;
  wrap.innerHTML = `
    <div class="quick-field"><label>${esc(c.quickSite)}</label><input type="text" id="quick-site" /></div>
    <div class="quick-field"><label>${esc(c.quickClassTime)}</label><input type="text" id="quick-classtime" /></div>
    <div class="quick-field"><label>${esc(c.quickName)}</label><input type="text" id="quick-name" /></div>
    <div class="quick-field"><label>${esc(c.quickDesc)}</label><textarea id="quick-desc" placeholder="${esc(c.quickDescPh)}"></textarea></div>
    <label class="quick-photo-toggle"><input type="checkbox" id="quick-photo" /><span>${esc(c.quickPhotoTaken)}</span></label>
    <div class="quick-field"><label>${esc(c.quickUrgency)}</label><div class="quick-urg">${ub('normal', c.quickUrgNormal)}${ub('class_blocked', c.quickUrgBlocked)}${ub('safety', c.quickUrgSafety, true)}</div></div>`;
}
async function submitQuickCheck(){
  const c = copy();
  const submit = $('#quick-submit');
  if(submit && submit.dataset.done === '1'){ closeQuickCheck(); return; }
  const msg = $('#quick-save-msg');
  const site = ($('#quick-site') && $('#quick-site').value.trim()) || '';
  if(!site){ if(msg){ msg.textContent = c.quickSiteRequired; msg.className = 'insp-save-msg err'; msg.hidden = false; } return; }
  const urg = quickState.urgency;
  const payload = {
    site,
    class_time: ($('#quick-classtime') && $('#quick-classtime').value.trim()) || '',
    name_optional: ($('#quick-name') && $('#quick-name').value.trim()) || '',
    issue_categories: Object.keys(quickState.items).filter(k => quickState.items[k] === 'issue'),
    description: ($('#quick-desc') && $('#quick-desc').value.trim()) || '',
    photo_taken: !!($('#quick-photo') && $('#quick-photo').checked),
    class_blocked: urg === 'class_blocked',
    safety_concern: urg === 'safety',
    language: selectedLang
  };
  try{
    const resp = await fetch(API_BASE + '/api/student-site-checks', {
      method:'POST', headers:{'content-type':'application/json'}, body:JSON.stringify(payload)
    });
    if(!resp.ok) throw new Error('HTTP ' + resp.status);
    const saved = await resp.json();
    if(msg){
      const safety = saved.status === 'safety_escalation';
      msg.textContent = safety ? c.quickSafetySuccess : c.quickSuccess;
      msg.className = 'insp-save-msg ' + (safety ? 'support' : 'ok');
      msg.hidden = false;
    }
    if(submit){ submit.textContent = c.inspClose; submit.dataset.done = '1'; }
    if(typeof loadLogs === 'function') loadLogs();  // surface it in the activity log (purple)
  }catch(e){
    if(msg){ msg.textContent = c.quickError; msg.className = 'insp-save-msg err'; msg.hidden = false; }
  }
}
(function wireQuickCheck(){
  const close = $('#quick-close'), overlay = $('#quick-overlay'), submit = $('#quick-submit'), checks = $('#quick-checks'), report = $('#quick-report');
  if(close) close.onclick = closeQuickCheck;
  if(overlay) overlay.addEventListener('click', e => { if(e.target === overlay) closeQuickCheck(); });
  if(submit) submit.onclick = submitQuickCheck;
  if(checks) checks.addEventListener('click', e => {
    const opt = e.target.closest('[data-quick-opt]');
    if(opt){ quickState.items[opt.dataset.quickOpt] = opt.dataset.val; renderQuickChecks(); }
  });
  if(report) report.addEventListener('click', e => {
    const urg = e.target.closest('[data-quick-urg]');
    if(urg){
      quickState.urgency = urg.dataset.quickUrg;
      report.querySelectorAll('.quick-urg-btn').forEach(b => b.classList.remove('sel', 'sel-safety'));
      urg.classList.add(urg.dataset.quickUrg === 'safety' ? 'sel-safety' : 'sel');
    }
  });
})();

/* ---------- onboarding certification test ----------
   Fetches 40 questions from /api/onboarding-quiz (the answer key stays on the
   server) and POSTs answers to /api/onboarding-attempts. The server scores and
   decides pass/fail; the browser only displays the returned result. No image
   bytes or local paths are ever sent. */
function newOnbState(){ return {questions:[], answers:{}, staff:'', site:'', lastResult:null}; }
function openOnboarding(){
  onbState = newOnbState();
  if($('#onb-intro')) $('#onb-intro').hidden = false;
  if($('#onb-quiz')) $('#onb-quiz').hidden = true;
  if($('#onb-result')){ $('#onb-result').hidden = true; $('#onb-result').innerHTML = ''; }
  if($('#onb-intro-msg')) $('#onb-intro-msg').hidden = true;
  // prefill site from the optional context field, if the inspector already typed one
  if($('#onb-site') && $('#site') && $('#site').value.trim()) $('#onb-site').value = $('#site').value.trim();
  const ov = $('#onb-overlay');
  if(ov){ ov.hidden = false; ov.setAttribute('aria-hidden', 'false'); }
}
function closeOnboarding(){
  const ov = $('#onb-overlay');
  if(ov){ ov.hidden = true; ov.setAttribute('aria-hidden', 'true'); }
}
async function beginOnboarding(){
  const c = copy();
  const staff = ($('#onb-staff') && $('#onb-staff').value.trim()) || '';
  const msg = $('#onb-intro-msg');
  if(!staff){
    if(msg){ msg.textContent = c.onboardingStaffRequired; msg.className = 'insp-save-msg err'; msg.hidden = false; }
    if($('#onb-staff')) $('#onb-staff').focus();
    return;
  }
  onbState.staff = staff;
  onbState.site = ($('#onb-site') && $('#onb-site').value.trim()) || '';
  try{
    const resp = await fetch(API_BASE + '/api/onboarding-quiz');
    if(!resp.ok) throw new Error('HTTP ' + resp.status);
    const data = await resp.json();
    onbState.questions = data.questions || [];
    onbState.answers = {};
    onbState.lastResult = null;
    if($('#onb-intro')) $('#onb-intro').hidden = true;
    if($('#onb-result')) $('#onb-result').hidden = true;
    if($('#onb-quiz')) $('#onb-quiz').hidden = false;
    if($('#onb-msg')) $('#onb-msg').hidden = true;
    const sub = $('#onb-submit'); if(sub){ sub.disabled = true; sub.textContent = c.onboardingSubmit; }
    renderOnbQuestions();
  }catch(e){
    if(msg){ msg.textContent = c.onboardingLoadError; msg.className = 'insp-save-msg err'; msg.hidden = false; }
  }
}
function optLetter(opt){ return String(opt || '').trim().charAt(0).toUpperCase(); }
function renderOnbQuestions(){
  const c = copy();
  const wrap = $('#onb-questions');
  if(!wrap || !onbState) return;
  const zh = selectedLang === 'zh';
  wrap.innerHTML = (onbState.questions || []).map((q, idx) => {
    const prompt = zh ? q.prompt_zh : q.prompt_en;
    const opts = (zh ? q.options_zh : q.options_en) || [];
    const chosen = onbState.answers[q.id] || '';
    const crit = q.critical ? `<span class="onb-crit-tag">${esc(c.onboardingCritical)}</span>` : '';
    const optsHtml = opts.map(opt => {
      const val = optLetter(opt);
      const sel = chosen === val ? ' sel' : '';
      const ck = chosen === val ? ' checked' : '';
      return `<label class="onb-opt${sel}"><input type="radio" name="onb-${esc(q.id)}" value="${esc(val)}"${ck} data-onb-q="${esc(q.id)}" /><span>${esc(opt)}</span></label>`;
    }).join('');
    return `<div class="onb-q${chosen ? ' answered' : ''}" data-qid="${esc(q.id)}">
      <p class="onb-q-prompt"><span class="onb-q-num">${idx + 1}</span><span>${esc(prompt)}${crit}</span></p>
      <div class="onb-opts">${optsHtml}</div>
    </div>`;
  }).join('');
  updateOnbProgress();
}
function updateOnbProgress(){
  const c = copy();
  const total = (onbState.questions || []).length || 20;
  const answered = Object.keys(onbState.answers || {}).length;
  const pct = total ? Math.round(answered / total * 100) : 0;
  if($('#onb-bar-fill')) $('#onb-bar-fill').style.width = pct + '%';
  if($('#onb-progress-label')) $('#onb-progress-label').textContent = `${c.onboardingProgress}: ${answered}/${total}`;
  const sub = $('#onb-submit');
  if(sub) sub.disabled = answered < total;
}
function onbQNumber(qid){ const i = (onbState.questions || []).findIndex(x => x.id === qid); return i >= 0 ? (i + 1) : qid; }
function onbQPrompt(qid){
  const q = (onbState.questions || []).find(x => x.id === qid);
  if(!q) return qid;
  return selectedLang === 'zh' ? q.prompt_zh : q.prompt_en;
}
function onbConceptLabel(concept){ const c = copy(); return (c.onbConcepts && c.onbConcepts[concept]) || concept; }
async function submitOnboarding(){
  const c = copy();
  const sub = $('#onb-submit');
  const msg = $('#onb-msg');
  if(sub) sub.disabled = true;
  try{
    const resp = await fetch(API_BASE + '/api/onboarding-attempts', {
      method:'POST', headers:{'content-type':'application/json'},
      body:JSON.stringify({staff:onbState.staff, site:onbState.site, language:selectedLang, answers:onbState.answers})
    });
    if(!resp.ok) throw new Error('HTTP ' + resp.status);
    const result = await resp.json();
    onbState.lastResult = result;
    renderOnbResult(result);
  }catch(e){
    if(sub) sub.disabled = false;
    if(msg){ msg.textContent = c.onboardingSaveError; msg.className = 'insp-save-msg err'; msg.hidden = false; }
  }
}
function onbOptionText(qid, letter){
  const q = (onbState.questions || []).find(x => x.id === qid);
  if(!q) return letter;
  const opts = (selectedLang === 'zh' ? q.options_zh : q.options_en) || [];
  const match = opts.find(op => optLetter(op) === letter);
  return match || letter;
}
// After-submission review: reveal the correct answer + the SOP-based explanation
// for every question. The answer key and explanations only arrive in the attempt
// response (never from /api/onboarding-quiz), so this can't leak during the test.
function renderOnbReview(result){
  const c = copy();
  const zh = selectedLang === 'zh';
  const review = (result && result.review) || [];
  if(!review.length) return '';
  const items = review.map(rv => {
    const num = onbQNumber(rv.id);
    const prompt = onbQPrompt(rv.id);
    const exp = zh ? rv.explanation_zh : rv.explanation_en;
    const okCls = rv.correct ? 'ok' : 'no';
    const tag = rv.correct ? c.onboardingCorrectTag : c.onboardingWrongTag;
    const critTag = rv.critical ? `<span class="onb-crit-tag">${esc(c.onboardingCritical)}</span>` : '';
    const yourText = rv.your_answer ? esc(onbOptionText(rv.id, rv.your_answer)) : esc(c.onboardingBlankAnswer);
    const yourRow = rv.correct ? '' : `<p class="onb-rev-line your"><b>${esc(c.onboardingYourAnswer)}:</b> ${yourText}</p>`;
    return `<div class="onb-rev ${okCls}">
      <p class="onb-rev-q"><span class="onb-q-num">${esc(num)}</span><span>${esc(prompt)}${critTag}</span><span class="onb-rev-tag ${okCls}">${esc(tag)}</span></p>
      <p class="onb-rev-line correct"><b>${esc(c.onboardingCorrectAnswer)}:</b> ${esc(onbOptionText(rv.id, rv.answer))}</p>
      ${yourRow}
      <p class="onb-rev-exp"><span class="onb-sop-badge">${esc(c.onboardingFromSop)}</span> ${esc(exp)}</p>
    </div>`;
  }).join('');
  return `<div class="onb-res-sec rev"><p class="onb-res-title">${svg('clip')} ${esc(c.onboardingReview)}</p>${items}</div>`;
}
function renderOnbResult(result){
  const c = copy();
  const box = $('#onb-result');
  if(!box || !result) return;
  const passed = result.status === 'passed';
  const critical = result.status === 'failed_critical';
  const bannerCls = passed ? 'pass' : 'fail';
  const heading = passed ? c.onboardingPassed : (critical ? c.onboardingCriticalFailed : c.onboardingFailed);
  const summary = passed ? c.onboardingResultPassed : (critical ? c.onboardingResultFailedCritical : c.onboardingResultFailedScore);
  const ico = passed
    ? '<path d="M9 11l3 3 8-8"/><path d="M20 12v7a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h9"/>'
    : '<path d="M12 9v4M12 17h.01"/><path d="M10.3 3.6 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.6a2 2 0 0 0-3.4 0z"/>';
  let html = `<div class="insp-flow-head"><h2>${esc(c.onboardingResultTitle)}</h2><button type="button" class="insp-x" id="onb-close3" aria-label="Close">&times;</button></div>`;
  html += `<div class="onb-banner ${bannerCls}"><span class="onb-b-ico"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${ico}</svg></span><div><h3>${esc(heading)}</h3><p>${esc(summary)}</p></div></div>`;
  html += `<p class="onb-score">${esc(result.score)}<small> / ${esc(result.total)} · ${esc(c.onboardingScore)}</small></p>`;
  if(result.critical_misses && result.critical_misses.length){
    html += `<div class="onb-res-sec crit"><p class="onb-res-title">${svg('alert')} ${esc(c.onboardingCriticalMisses)}</p><ul>` +
      result.critical_misses.map(m => `<li>Q${esc(onbQNumber(m.id))} — ${esc(onbConceptLabel(m.concept))}</li>`).join('') +
      `</ul></div>`;
  }
  html += renderOnbReview(result);
  if(!passed) html += `<p class="insp-note-row">${esc(c.onboardingRetake)}</p>`;
  html += `<div class="insp-foot">${passed ? '' : `<button type="button" class="sa-btn" id="onb-retake">${esc(c.onboardingRetakeBtn)}</button>`}<button type="button" class="sa-btn primary" id="onb-done">${esc(c.onboardingDone)}</button></div>`;
  box.innerHTML = html;
  if($('#onb-quiz')) $('#onb-quiz').hidden = true;
  if($('#onb-intro')) $('#onb-intro').hidden = true;
  box.hidden = false;
  if($('#onb-close3')) $('#onb-close3').onclick = closeOnboarding;
  if($('#onb-done')) $('#onb-done').onclick = closeOnboarding;
  if($('#onb-retake')) $('#onb-retake').onclick = openOnboarding;
}
function reRenderOnboardingForLang(){
  if(!onbState) return;
  if($('#onb-quiz') && !$('#onb-quiz').hidden){ renderOnbQuestions(); return; }
  if($('#onb-result') && !$('#onb-result').hidden && onbState.lastResult){ renderOnbResult(onbState.lastResult); }
}
(function wireOnboarding(){
  const cta = $('#start-onboarding');
  if(cta) cta.onclick = openOnboarding;
  ['#onb-close', '#onb-close2'].forEach(sel => { const el = $(sel); if(el) el.onclick = closeOnboarding; });
  const begin = $('#onb-begin'); if(begin) begin.onclick = beginOnboarding;
  const submit = $('#onb-submit'); if(submit) submit.onclick = submitOnboarding;
  const overlay = $('#onb-overlay');
  if(overlay) overlay.addEventListener('click', e => { if(e.target === overlay) closeOnboarding(); });
  const staffIn = $('#onb-staff');
  if(staffIn) staffIn.addEventListener('keydown', e => { if(e.key === 'Enter') beginOnboarding(); });
  const qwrap = $('#onb-questions');
  if(qwrap) qwrap.addEventListener('change', e => {
    const r = e.target.closest('[data-onb-q]');
    if(!r || !r.checked || !onbState) return;
    onbState.answers[r.dataset.onbQ] = r.value;
    const qEl = r.closest('.onb-q');
    if(qEl){
      qEl.classList.add('answered');
      qEl.querySelectorAll('.onb-opt').forEach(l => { const inp = l.querySelector('input'); l.classList.toggle('sel', !!(inp && inp.checked)); });
    }
    updateOnbProgress();
  });
})();

/* ---------- Field Guide (bilingual SOP + operations reference) ----------
   Fetches /api/field-reference with the current language and, when staff access
   is unlocked, the staff token so staff-only sections (compensation detail, the
   site-access pointer) are included. No codes or passwords are ever returned;
   the server strips them and gates the staff sections. */
let fgOpen = false;

function fgVariantClass(v){
  return ({do:'fg-do', dont:'fg-dont', escalate:'fg-escalate', steps:'fg-steps', info:'fg-info'})[v] || 'fg-info';
}
function fgGroupHTML(g){
  const items = (g.items || []).map(i => `<li>${esc(i)}</li>`).join('');
  const tag = g.variant === 'steps' ? 'ol' : 'ul';
  return `<div class="fg-grp ${fgVariantClass(g.variant)}">
    ${g.heading ? `<p class="fg-grp-head">${esc(g.heading)}</p>` : ''}
    <${tag} class="fg-list">${items}</${tag}>
  </div>`;
}
function fgTableHTML(t){
  if(!t || !(t.rows || []).length) return '';
  const head = (t.columns || []).map(col => `<th>${esc(col)}</th>`).join('');
  const body = (t.rows || []).map(r => `<tr>${(r || []).map(cell => `<td>${esc(cell)}</td>`).join('')}</tr>`).join('');
  return `<div class="fg-table-wrap"><table class="fg-table"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
}
function fgSectionHTML(s, c){
  const groups = (s.groups || []).map(fgGroupHTML).join('');
  const lock = s.sensitivity === 'staff' ? ` <span class="fg-lock" aria-hidden="true">${svg('lock')}</span>` : '';
  return `<section class="fg-sec${s.sensitivity === 'staff' ? ' fg-sec-staff' : ''}">
    <div class="fg-sec-head">
      <span class="fg-sec-ico" aria-hidden="true">${svg(s.icon || 'shield')}</span>
      <div class="fg-sec-tx">
        <h3 class="fg-sec-title">${esc(s.title)}${lock}</h3>
        ${s.subtitle ? `<p class="fg-sec-sub">${esc(s.subtitle)}</p>` : ''}
      </div>
    </div>
    ${groups}
    ${fgTableHTML(s.table)}
    ${s.source ? `<p class="fg-src">${esc(c.fieldGuideSource)}: ${esc(s.source)}</p>` : ''}
  </section>`;
}
function renderFieldGuide(data){
  const c = copy();
  const wrap = $('#fg-sections');
  const note = $('#fg-staff-note');
  if(!wrap) return;
  const sections = (data && data.sections) || [];
  wrap.innerHTML = sections.map(s => fgSectionHTML(s, c)).join('');
  if(!note) return;
  const locked = (data && data.staff_locked_count) || 0;
  if(locked > 0){
    const msg = locked === 1 ? c.fieldGuideStaffLockedOne : c.fieldGuideStaffLockedMany.replace('{n}', locked);
    note.innerHTML = `<span class="fg-note-ico" aria-hidden="true">${svg('lock')}</span><span>${esc(msg)}</span>`;
    note.className = 'fg-staff-note locked';
    note.hidden = false;
  } else if(data && data.staff_unlocked){
    note.innerHTML = `<span class="fg-note-ico" aria-hidden="true">${svg('shield')}</span><span>${esc(c.fieldGuideStaffView)}</span>`;
    note.className = 'fg-staff-note unlocked';
    note.hidden = false;
  } else {
    note.hidden = true; note.innerHTML = '';
  }
}
async function loadFieldGuide(){
  const c = copy();
  const wrap = $('#fg-sections');
  if(wrap) wrap.innerHTML = `<p class="fg-loading">${esc(c.asking || '…')}</p>`;
  const tok = (typeof staffToken === 'function') ? staffToken() : '';
  const headers = tok ? {'X-Staff-Access-Token': tok} : {};
  try{
    const resp = await fetch(API_BASE + '/api/field-reference?lang=' + encodeURIComponent(selectedLang), { headers });
    if(!resp.ok) throw new Error('HTTP ' + resp.status);
    renderFieldGuide(await resp.json());
  }catch(e){
    if(wrap) wrap.innerHTML = `<p class="fg-error">${esc(c.fieldGuideLoadError)}</p>`;
  }
}
function openFieldGuide(){
  fgOpen = true;
  const ov = $('#fg-overlay');
  if(ov){ ov.hidden = false; ov.setAttribute('aria-hidden', 'false'); }
  loadFieldGuide();
}
function closeFieldGuide(){
  fgOpen = false;
  const ov = $('#fg-overlay');
  if(ov){ ov.hidden = true; ov.setAttribute('aria-hidden', 'true'); }
}
function refreshFieldGuideForLang(){ if(fgOpen) loadFieldGuide(); }

(function wireFieldGuide(){
  const cta = $('#start-fieldguide');
  if(cta) cta.onclick = openFieldGuide;
  const close = $('#fg-close');
  if(close) close.onclick = closeFieldGuide;
  const overlay = $('#fg-overlay');
  if(overlay) overlay.addEventListener('click', e => { if(e.target === overlay) closeFieldGuide(); });
  document.addEventListener('keydown', e => { if(e.key === 'Escape' && fgOpen) closeFieldGuide(); });
})();

/* ---------- manager review (staff-gated onboarding results) ----------
   Read-only. Nothing is shown until staff access is unlocked; the attempts list
   is fetched with the staff token in the X-Staff-Access-Token header and the
   backend refuses it without a valid token. Shows a summary only — no answer
   key, no candidate answer letters, no passcodes, no PIN. */
function onbFmtTime(iso){
  if(!iso) return '';
  try{ const d = new Date(iso); return isNaN(d) ? '' : d.toLocaleString(); }catch(e){ return ''; }
}
async function renderManagerReview(){
  const c = copy();
  const locked = $('#mgr-locked'), list = $('#mgr-list');
  if(!locked || !list) return;
  const tok = (typeof staffToken === 'function') ? staffToken() : '';
  if(!tok){
    locked.textContent = c.mgrLocked; locked.hidden = false;
    list.hidden = true; list.innerHTML = '';
    return;
  }
  try{
    const resp = await fetch(API_BASE + '/api/onboarding-attempts?limit=50', {
      headers: {'X-Staff-Access-Token': tok}
    });
    if(resp.status === 401){
      locked.textContent = c.mgrLocked; locked.hidden = false; list.hidden = true; list.innerHTML = '';
      return;
    }
    if(!resp.ok) throw new Error('HTTP ' + resp.status);
    const attempts = await resp.json();
    locked.hidden = true;
    if(!attempts.length){
      list.hidden = false; list.innerHTML = `<div class="log-empty">${esc(c.mgrEmpty)}</div>`;
      return;
    }
    list.hidden = false;
    list.innerHTML = attempts.map(a => {
      const passed = a.status === 'passed';
      const statusLabel = passed ? c.onboardingPassed
        : (a.status === 'failed_critical' ? c.onboardingCriticalFailed : c.onboardingFailed);
      const critN = (a.critical_misses || []).length;
      const when = onbFmtTime(a.created_at);
      return `<div class="mgr-row">
        <div class="mgr-row-top">
          <span class="mgr-name">${esc(a.staff || '—')}</span>
          <span class="mgr-badge ${passed ? 'pass' : 'fail'}">${esc(passed ? c.onboardingPassed : c.onboardingFailed)}</span>
        </div>
        <div class="mgr-meta">
          ${a.site ? `<span>${esc(a.site)}</span>` : ''}
          <span class="mgr-score">${esc(a.score)}/${esc(a.total)}</span>
          <span>${esc(statusLabel)}</span>
          ${critN ? `<span class="mgr-crit">${esc(c.onboardingCriticalMisses)}: ${critN}</span>` : ''}
          ${when ? `<span>${esc(when)}</span>` : ''}
        </div>
      </div>`;
    }).join('');
  }catch(e){
    locked.textContent = c.mgrLoadError; locked.hidden = false; list.hidden = true; list.innerHTML = '';
  }
}
(function wireManagerReview(){
  const refresh = $('#mgr-refresh');
  if(refresh) refresh.onclick = renderManagerReview;
})();

/* ---------- staff access (passcode unlock) ----------
   Token is kept in sessionStorage only (cleared when the tab closes); it is not
   persisted across sessions, and the raw PIN is never stored. */
const STAFF_TOKEN_KEY = 'allcpr_staff_token';
function staffToken(){ try{ return sessionStorage.getItem(STAFF_TOKEN_KEY) || ''; }catch(e){ return ''; } }
function setStaffToken(tok){
  try{ if(tok) sessionStorage.setItem(STAFF_TOKEN_KEY, tok); else sessionStorage.removeItem(STAFF_TOKEN_KEY); }catch(e){}
  updateStaffUI();
  renderManagerReview();   // reveal/hide the gated manager panel on unlock/lock
}
function updateStaffUI(){
  const unlocked = !!staffToken();
  const form = $('#sa-form');
  const editing = !!form && form.dataset.editing === '1';
  if($('#sa-badge')) $('#sa-badge').hidden = !unlocked;
  if($('#sa-controls')) $('#sa-controls').hidden = editing;
  if($('#sa-toggle')) $('#sa-toggle').hidden = unlocked || editing;
  if($('#sa-lock')) $('#sa-lock').hidden = !unlocked;
  if(form) form.hidden = !editing;
  // reflect staff state on the header Activity button's small lock badge
  if($('#act-lock')) $('#act-lock').classList.toggle('unlocked', unlocked);
}
/* Shared SMS-login API helpers + error mapping. Both the Activity-drawer login
   and the Full-Inspection gate use these; each context owns its own DOM/state. */
async function apiRequestCode(phone, lang){
  const resp = await fetch(API_BASE + '/api/staff-access/request-code', {
    method:'POST', headers:{'content-type':'application/json'}, body:JSON.stringify({phone, lang})
  });
  let data = {}; try{ data = await resp.json(); }catch(e){}
  return {status: resp.status, ok: resp.ok, data};
}
async function apiVerifyCode(phone, code){
  const resp = await fetch(API_BASE + '/api/staff-access/verify-code', {
    method:'POST', headers:{'content-type':'application/json'}, body:JSON.stringify({phone, code})
  });
  let data = {}; try{ data = await resp.json(); }catch(e){}
  return {status: resp.status, ok: resp.ok, data};
}
function smsErrorText(status, c){
  if(status === 503) return c.staffNotConfigured;
  if(status === 403) return c.smsNotAuthorized;
  if(status === 429) return c.smsCooldown;
  if(status === 502) return c.smsSendFailed;
  if(status === 410) return c.smsCodeExpired;
  if(status === 401) return c.smsCodeInvalid;
  if(status === 400) return c.smsSendFailed;
  return c.smsError;
}
function showDevCode(el, data, c){
  if(!el) return;
  if(data && data.dev_mode && data.dev_code){ el.textContent = c.smsDevCode.replace('{code}', data.dev_code); el.hidden = false; }
  else el.hidden = true;
}

// ----- Activity-drawer staff login (phone -> code) -----
let saPhone = '';
function saShowStep(step){
  if($('#sa-phone-step')) $('#sa-phone-step').hidden = step !== 'phone';
  if($('#sa-code-step')) $('#sa-code-step').hidden = step !== 'code';
}
async function saSendCode(){
  const c = copy();
  const phoneEl = $('#sa-phone'), err = $('#sa-err'), btn = $('#sa-send-code');
  const phone = phoneEl ? phoneEl.value.trim() : '';
  if(err) err.hidden = true;
  if(!phone){ if(phoneEl) phoneEl.focus(); return; }
  if(btn) btn.disabled = true;
  try{
    const r = await apiRequestCode(phone, selectedLang);
    if(!r.ok){ if(err){ err.textContent = smsErrorText(r.status, c); err.hidden = false; } return; }
    saPhone = phone;
    saShowStep('code');
    const sent = $('#sa-sent'); if(sent) sent.textContent = c.smsSentTo.replace('{phone}', phone);
    showDevCode($('#sa-devcode'), r.data, c);
    const codeEl = $('#sa-code'); if(codeEl){ codeEl.value = ''; codeEl.focus(); }
  }catch(e){ if(err){ err.textContent = c.smsError; err.hidden = false; } }
  finally{ if(btn) btn.disabled = false; }
}
async function saVerifyCode(){
  const c = copy();
  const codeEl = $('#sa-code'), err = $('#sa-err');
  const code = codeEl ? codeEl.value.trim() : '';
  if(err) err.hidden = true;
  if(!code){ if(codeEl) codeEl.focus(); return; }
  try{
    const r = await apiVerifyCode(saPhone, code);
    if(!r.ok){ if(err){ err.textContent = smsErrorText(r.status, c); err.hidden = false; } if(codeEl) codeEl.select(); return; }
    const form = $('#sa-form'); if(form) form.dataset.editing = '0';
    saPhone = ''; saShowStep('phone');
    if(codeEl) codeEl.value = '';
    const pe = $('#sa-phone'); if(pe) pe.value = '';
    setStaffToken(r.data.token || '');   // calls updateStaffUI()
    if($('#q').value.trim()) ask();      // refresh the current answer with codes revealed
  }catch(e){ if(err){ err.textContent = c.smsError; err.hidden = false; } }
}
(function wireStaffAccess(){
  const toggle = $('#sa-toggle'), lock = $('#sa-lock'), form = $('#sa-form');
  const phone = $('#sa-phone'), code = $('#sa-code');
  if(toggle) toggle.onclick = () => { if(form) form.dataset.editing = '1'; saShowStep('phone'); updateStaffUI(); if(phone) phone.focus(); };
  if($('#sa-send-code')) $('#sa-send-code').onclick = saSendCode;
  if($('#sa-verify')) $('#sa-verify').onclick = saVerifyCode;
  if($('#sa-resend')) $('#sa-resend').onclick = saSendCode;
  if(lock) lock.onclick = () => { if(form) form.dataset.editing = '0'; setStaffToken(''); saShowStep('phone'); if($('#q').value.trim()) ask(); };
  if(phone) phone.addEventListener('keydown', e => { if(e.key === 'Enter') saSendCode(); });
  if(code) code.addEventListener('keydown', e => { if(e.key === 'Enter') saVerifyCode(); });
  updateStaffUI();
})();

/* ---------- activity drawer: staff access + live log + manager review ----------
   Closed by default so the first-time view stays focused on the three modes.
   Opening it (re)loads the live log and the staff-gated manager review. */
function openDrawer(){
  const d = $('#activity-drawer'), b = $('#drawer-backdrop');
  if(d){ d.hidden = false; d.setAttribute('aria-hidden', 'false'); }
  if(b) b.hidden = false;
  loadLogs();
  renderManagerReview();
}
function closeDrawer(){
  const d = $('#activity-drawer'), b = $('#drawer-backdrop');
  if(d){ d.hidden = true; d.setAttribute('aria-hidden', 'true'); }
  if(b) b.hidden = true;
}
(function wireDrawer(){
  const btn = $('#activity-btn'), closeBtn = $('#drawer-close'), back = $('#drawer-backdrop');
  if(btn) btn.onclick = openDrawer;
  if(closeBtn) closeBtn.onclick = closeDrawer;
  if(back) back.onclick = closeDrawer;
  document.addEventListener('keydown', e => { if(e.key === 'Escape') closeDrawer(); });
})();

document.querySelectorAll('[data-lang]').forEach(btn => btn.addEventListener('click', () => applyLanguage(btn.dataset.lang)));
applyLanguage(selectedLang);
