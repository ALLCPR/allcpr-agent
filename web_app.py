"""Standalone AllCPR Site Operations Agent web app.

This app is intentionally separate from maps-scraper-intel. It serves the
AllCPR-branded site-operations UI at both ``/`` and ``/agent`` and exposes the
deterministic local agent endpoint. No paid APIs, no secrets, no dashboard.
"""
from __future__ import annotations

import logging
import os
import threading
import time
from collections import deque
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.agents.autocpr_site_manager import answer_question
from app.agents.autocpr_site_manager.ai_orchestrator import (
    ai_enabled,
    ai_summary_payload,
    status_line as ai_status_line,
)
from app.agents.autocpr_site_manager.incident_logs import (
    append_answer_log,
    get_log,
    list_logs,
    patch_ai_metadata,
    patch_log,
)
from app.agents.autocpr_site_manager.sop_answer_engine import sop_assist_recommended
from app.agents.autocpr_site_manager.inspection_logs import (
    append_inspection_entry,
    get_inspection_log,
    list_inspection_logs,
    patch_inspection_log,
)
from app.agents.autocpr_site_manager.onboarding_attempts import (
    append_onboarding_attempt,
    list_onboarding_attempts,
)
from app.agents.autocpr_site_manager.onboarding_quiz import (
    PASSING_SCORE,
    TOTAL_QUESTIONS,
    public_questions,
    review_onboarding_attempt,
)
from app.agents.autocpr_site_manager.field_reference import build_field_reference
from app.agents.autocpr_site_manager.student_checks import (
    append_student_check,
    list_student_checks,
)
from app.agents.autocpr_site_manager import secure_access_media, sms_login, staff_access
from app.agents.autocpr_site_manager.schemas import (
    AgentAnswer,
    AgentAskRequest,
    IncidentLogPatch,
    InspectionLogPatch,
    InspectionLogRequest,
    OnboardingAttemptRequest,
    StaffAccessRequestCodeRequest,
    StaffAccessUnlockRequest,
    StaffAccessVerifyCodeRequest,
    StudentSiteCheckRequest,
)
from app.agents.autocpr_site_manager.sop_media_index import MEDIA_ROOT

ROOT = Path(__file__).resolve().parent
SITE_OPS_AGENT_HTML = ROOT / "app" / "web" / "site_ops_agent.html"
STATIC_ROOT = ROOT / "app" / "web" / "static"
VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip()

# --- Observability -----------------------------------------------------------
# Structured-ish request logging so a real on-site incident is debuggable beyond
# the single boot line. Level is env-tunable; default INFO. We log method, path,
# status, and duration only — never request bodies (which can carry questions,
# attachment descriptions, or a staff token).
logging.basicConfig(
    level=os.environ.get("ALLCPR_LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("allcpr.agent")

# Optional Sentry error tracking — only if a DSN is set AND sentry_sdk is
# installed. Kept fully optional so the default local/deterministic deploy needs
# no extra dependency or secret.
_SENTRY_DSN = os.environ.get("SENTRY_DSN", "").strip()
if _SENTRY_DSN:
    try:
        import sentry_sdk

        sentry_sdk.init(dsn=_SENTRY_DSN, traces_sample_rate=0.0)
        logger.info("Sentry error tracking enabled")
    except Exception as exc:  # pragma: no cover - depends on optional dep
        logger.warning("Sentry DSN set but init failed: %s", exc)


# --- Simple in-process rate limiter for the paid AI endpoint -----------------
# /ai-summary calls the model (a billing credential), so an unauthenticated
# flood is a cost/abuse risk. This is a per-client sliding window kept in memory
# (correct for the single-process uvicorn deployment; swap for a shared store if
# the app ever scales to multiple workers).
_AI_RATE_MAX = int(os.environ.get("ALLCPR_AI_RATE_MAX", "20"))
_AI_RATE_WINDOW = float(os.environ.get("ALLCPR_AI_RATE_WINDOW_SECONDS", "60"))
_ai_rate_hits: dict[str, deque[float]] = {}
_ai_rate_lock = threading.Lock()


def _rate_limit_ok(client_key: str) -> bool:
    """Return True if ``client_key`` is under the AI-summary rate limit."""
    now = time.monotonic()
    with _ai_rate_lock:
        hits = _ai_rate_hits.setdefault(client_key, deque())
        while hits and now - hits[0] > _AI_RATE_WINDOW:
            hits.popleft()
        if len(hits) >= _AI_RATE_MAX:
            return False
        hits.append(now)
        return True


def _staff_gate(token: str | None) -> None:
    """Enforce the staff token on operational log reads/edits.

    Policy: when staff access is configured (a PIN is set — always the case in
    the Render deployment, see render.yaml), the incident / inspection /
    readiness log lists, details, and edits require a valid staff token, matching
    the onboarding-attempts management gate. When no PIN is configured (local dev
    / tests) the tool stays in open mode. ``/health`` reports which mode is live.
    """
    if not staff_access.staff_access_configured():
        return
    if not staff_access.verify_token(token):
        raise HTTPException(status_code=401, detail="staff access required")


@asynccontextmanager
async def _lifespan(_app: "FastAPI"):
    # One secret-free line so Render logs show which mode/model the app booted in.
    logger.info(ai_status_line())
    yield


app = FastAPI(title="AllCPR Site Operations Agent", lifespan=_lifespan)
STATIC_ROOT.mkdir(parents=True, exist_ok=True)
MEDIA_ROOT.mkdir(parents=True, exist_ok=True)
app.mount("/static/sop_media", StaticFiles(directory=str(MEDIA_ROOT)), name="sop_media")
app.mount("/static", StaticFiles(directory=str(STATIC_ROOT)), name="static")


@app.middleware("http")
async def _log_requests(request: Request, call_next):
    """Log one line per request: method, path, status, duration. No bodies."""
    start = time.monotonic()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception("%s %s -> unhandled error", request.method, request.url.path)
        raise
    elapsed_ms = (time.monotonic() - start) * 1000
    logger.info(
        "%s %s -> %s (%.1fms)",
        request.method,
        request.url.path,
        response.status_code,
        elapsed_ms,
    )
    return response


def _asset_version() -> str:
    """A cache-busting token derived from the JS/CSS mtimes so the browser always
    re-fetches those assets after an edit (they're referenced by a stable URL and
    would otherwise be served from the browser's heuristic cache)."""
    latest = 0
    for name in ("site_ops_agent.js", "site_ops_agent.css"):
        try:
            latest = max(latest, (STATIC_ROOT / name).stat().st_mtime_ns)
        except OSError:
            pass
    return str(latest or 1)


def _agent_page() -> HTMLResponse:
    if not SITE_OPS_AGENT_HTML.exists():
        return HTMLResponse(
            "<h1>Agent UI missing</h1>"
            f"<p>Expected {SITE_OPS_AGENT_HTML}</p>",
            status_code=500,
        )
    html = SITE_OPS_AGENT_HTML.read_text(encoding="utf-8")
    version = _asset_version()
    for name in ("site_ops_agent.css", "site_ops_agent.js"):
        html = html.replace(f"/static/{name}", f"/static/{name}?v={version}")
    return HTMLResponse(html)


def _data_dir_writable() -> bool:
    """Probe that the log data directory can actually be written to.

    On Render the JSONL stores live on the mounted persistent disk; if the mount
    is missing or read-only, writes fail silently at request time. This catches
    that at the health endpoint instead.
    """
    from app.agents.autocpr_site_manager import incident_logs

    data_dir = incident_logs._log_path().parent
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
        probe = data_dir / ".health_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


@app.get("/health")
def health() -> dict:
    """Readiness probe: version plus data-dir writability, AI mode, and whether
    staff access is configured. ``status`` is ``degraded`` if logs can't persist.
    """
    data_ok = _data_dir_writable()
    return {
        "status": "ok" if data_ok else "degraded",
        "product": "AllCPR Site Operations Agent",
        "version": VERSION,
        "checks": {
            "data_dir_writable": data_ok,
            "ai_enabled": ai_enabled(),
            "ai_status": ai_status_line(),
            "staff_access_configured": staff_access.staff_access_configured(),
            "sms_login_configured": sms_login.sms_login_configured(),
            "sms_transport": sms_login.sms_transport(),
        },
    }


@app.post("/api/staff-access/unlock")
def api_staff_access_unlock(req: StaffAccessUnlockRequest) -> dict:
    """Exchange a valid staff PIN for a short-lived signed access token.

    The PIN is never stored or logged; on success an HMAC-signed token (not the
    PIN) is returned for the frontend to keep in sessionStorage for the session.
    """
    if not staff_access.staff_access_configured():
        raise HTTPException(status_code=503, detail="staff access not configured")
    if not staff_access.verify_pin(req.pin):
        raise HTTPException(status_code=401, detail="invalid staff PIN")
    return {"ok": True, "token": staff_access.issue_token()}


@app.post("/api/staff-access/request-code")
def api_staff_access_request_code(req: StaffAccessRequestCodeRequest) -> dict:
    """Send a one-time SMS login code to an allowlisted staff phone.

    Real SMS is sent via Twilio when configured; otherwise the app runs in dev
    mode and returns the code in the response so the beta works without
    credentials. The code itself is never persisted or logged in production mode.
    """
    result = sms_login.request_code(req.phone, lang=(req.lang or "en"))
    if result.get("ok"):
        return result
    error = result.get("error")
    if error == "not_configured":
        raise HTTPException(status_code=503, detail="SMS staff login not configured")
    if error == "not_authorized":
        raise HTTPException(status_code=403, detail="phone not authorized for staff access")
    if error == "cooldown":
        raise HTTPException(
            status_code=429,
            detail="please wait before requesting another code",
            headers={"Retry-After": str(result.get("retry_after", sms_login.RESEND_COOLDOWN_SECONDS))},
        )
    if error == "send_failed":
        raise HTTPException(status_code=502, detail="could not send SMS code")
    raise HTTPException(status_code=400, detail="invalid phone number")


@app.post("/api/staff-access/verify-code")
def api_staff_access_verify_code(req: StaffAccessVerifyCodeRequest) -> dict:
    """Exchange a valid SMS login code for a short-lived signed staff token."""
    result = sms_login.verify_code(req.phone, req.code)
    if result.get("ok"):
        return {"ok": True, "token": result["token"]}
    error = result.get("error")
    if error in ("no_code", "expired"):
        raise HTTPException(status_code=410, detail="code expired — request a new one")
    if error == "too_many_attempts":
        raise HTTPException(status_code=429, detail="too many attempts — request a new code")
    raise HTTPException(status_code=401, detail="invalid code")


@app.get("/api/secure-media/{name}")
def api_secure_media(
    name: str,
    staff_access_token: str | None = Query(default=None),
    x_staff_access_token: str | None = Header(default=None),
) -> FileResponse:
    """Serve one ICPIS §21 access/wayfinding photo — staff token required.

    These images are deliberately NOT under /static (which is ungated). The
    token comes from the header or, for <img> tags, the query string. Only
    filenames present in the committed secure-media index resolve, so nothing
    outside the secure media directory can ever be served.
    """
    if not staff_access.verify_token(x_staff_access_token or staff_access_token):
        raise HTTPException(status_code=401, detail="staff access required")
    path = secure_access_media.resolve_file(name)
    if path is None:
        raise HTTPException(status_code=404, detail="unknown media")
    return FileResponse(path, media_type="image/jpeg")


@app.post("/api/agents/autocpr-site-manager/ask", response_model=AgentAnswer)
def api_agent_site_manager_ask(req: AgentAskRequest) -> AgentAnswer:
    # Fast path: return the deterministic, source-backed answer immediately so the
    # UI can render instructions without waiting on the AI. When AI is enabled,
    # ``ai_pending`` tells the client to fetch the summary separately (it "pops in"
    # on top when ready). AI never blocks or changes this answer.
    answer = answer_question(
        req.question, req.context, staff_access_token=req.staff_access_token
    )
    staff_unlocked = staff_access.verify_token(req.staff_access_token)
    answer.ai_pending = ai_enabled()
    # Even with AI off, a weak deterministic answer (messy wording the classifier
    # could not route) should trigger the deterministic SOP knowledge-base match.
    answer.sop_assist_pending = staff_unlocked and (not ai_enabled()) and sop_assist_recommended(answer)
    entry = append_answer_log(req.question, req.context, answer)
    answer.incident_log_id = str(entry.get("id", ""))
    return answer


@app.post("/api/agents/autocpr-site-manager/ai-summary")
def api_agent_site_manager_ai_summary(req: AgentAskRequest, request: Request) -> dict:
    """Optional AI summary for a question already answered by ``/ask``.

    Runs the interpret/summarize layer and returns only the AI fields. Slower than
    ``/ask`` (it calls the model), so the client fetches it after rendering the
    deterministic answer. Returns ``ai_used: false`` if AI is off or the call
    fails — the client then keeps the instructions it already showed.

    Rate-limited per client IP because this endpoint spends a paid model call.
    """
    client_key = request.client.host if request.client else "unknown"
    if not _rate_limit_ok(client_key):
        raise HTTPException(status_code=429, detail="too many AI summary requests; slow down")
    payload = ai_summary_payload(
        req.question, req.context, staff_access_token=req.staff_access_token
    )
    # Record the safe AI metadata onto the log entry created by /ask, if given.
    log_id = ""
    if isinstance(req.context, dict):
        log_id = str(req.context.get("incident_log_id") or "")
    if log_id and payload.get("ai_used"):
        patch_ai_metadata(log_id, payload)
    return payload


@app.post("/api/incident-logs")
def api_create_incident_log(req: AgentAskRequest) -> dict:
    answer = answer_question(req.question, req.context)
    return append_answer_log(req.question, req.context, answer)


@app.get("/api/incident-logs")
def api_list_incident_logs(
    limit: int = Query(default=50, ge=1, le=200),
    x_staff_access_token: str | None = Header(default=None),
) -> list[dict]:
    _staff_gate(x_staff_access_token)
    return list_logs(limit)


@app.get("/api/incident-logs/{log_id}")
def api_get_incident_log(
    log_id: str,
    x_staff_access_token: str | None = Header(default=None),
) -> dict:
    _staff_gate(x_staff_access_token)
    entry = get_log(log_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="incident log not found")
    return entry


@app.patch("/api/incident-logs/{log_id}")
def api_patch_incident_log(
    log_id: str,
    patch: IncidentLogPatch,
    x_staff_access_token: str | None = Header(default=None),
) -> dict:
    _staff_gate(x_staff_access_token)
    try:
        entry = patch_log(
            log_id,
            status=patch.status,
            note=patch.note,
            assigned_to=patch.assigned_to,
            created_by=patch.created_by or "staff",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if entry is None:
        raise HTTPException(status_code=404, detail="incident log not found")
    return entry


@app.post("/api/inspection-logs")
def api_create_inspection_log(req: InspectionLogRequest) -> dict:
    payload = req.model_dump() if hasattr(req, "model_dump") else req.dict()
    return append_inspection_entry(payload)


@app.get("/api/inspection-logs")
def api_list_inspection_logs(
    limit: int = Query(default=50, ge=1, le=200),
    x_staff_access_token: str | None = Header(default=None),
) -> list[dict]:
    _staff_gate(x_staff_access_token)
    return list_inspection_logs(limit)


@app.post("/api/student-site-checks")
def api_create_student_check(req: StudentSiteCheckRequest) -> dict:
    """Save a lightweight quick class-readiness report (report-only, no staff
    duties). A safety concern is stored with a ``safety_escalation`` status."""
    payload = req.model_dump() if hasattr(req, "model_dump") else req.dict()
    return append_student_check(payload)


@app.get("/api/student-site-checks")
def api_list_student_checks(
    limit: int = Query(default=50, ge=1, le=200),
    x_staff_access_token: str | None = Header(default=None),
) -> list[dict]:
    _staff_gate(x_staff_access_token)
    return list_student_checks(limit)


@app.get("/api/inspection-reference")
def api_inspection_reference(lang: str = Query(default="en")) -> list[dict]:
    """Source-backed SOP media for the guided inspection flow (equipment placement
    diagram). Metadata only — no image analysis. Each item carries title, image
    path, source, use_for, related_steps, and a "reference only; do not repair or
    dismantle" caution."""
    from app.agents.autocpr_site_manager.sop_workflows import build_inspection_reference

    return build_inspection_reference("zh" if lang == "zh" else "en")


@app.get("/api/inspection-logs/{log_id}")
def api_get_inspection_log(
    log_id: str,
    x_staff_access_token: str | None = Header(default=None),
) -> dict:
    _staff_gate(x_staff_access_token)
    entry = get_inspection_log(log_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="inspection log not found")
    return entry


@app.patch("/api/inspection-logs/{log_id}")
def api_patch_inspection_log(
    log_id: str,
    patch: InspectionLogPatch,
    x_staff_access_token: str | None = Header(default=None),
) -> dict:
    _staff_gate(x_staff_access_token)
    try:
        entry = patch_inspection_log(
            log_id,
            status=patch.status,
            note=patch.note,
            created_by=patch.created_by or "staff",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if entry is None:
        raise HTTPException(status_code=404, detail="inspection log not found")
    return entry


@app.get("/api/field-reference")
def api_field_reference(
    lang: str = Query(default="en"),
    x_staff_access_token: str | None = Header(default=None),
) -> dict:
    """Bilingual Field Guide reference drawn from the SOP + reviewed documents.

    Public sections (core rules, weekly inspection, device troubleshooting +
    escalation matrix, business-trip/mileage, venue sourcing, new-site
    assessment, KPI expectations) are always returned. Staff-only sections
    (compensation detail, the site-access pointer) are included only with a valid
    staff token — or in local open mode when no staff PIN is configured, matching
    the log endpoints' ``_staff_gate`` policy. No access codes, passwords, PINs,
    or credentials are ever emitted here.
    """
    unlocked = (not staff_access.staff_access_configured()) or staff_access.verify_token(
        x_staff_access_token
    )
    return build_field_reference(lang, staff_unlocked=unlocked)


@app.get("/api/onboarding-quiz")
def api_onboarding_quiz() -> dict:
    """Return the 40 onboarding questions for the browser — without the answer
    key. Scoring is server-side (POST /api/onboarding-attempts)."""
    return {
        "total": TOTAL_QUESTIONS,
        "passing_score": PASSING_SCORE,
        "questions": public_questions(),
    }


@app.post("/api/onboarding-attempts")
def api_create_onboarding_attempt(req: OnboardingAttemptRequest) -> dict:
    """Score a submitted attempt server-side and persist the result.

    The frontend never decides pass/fail — the score is recomputed from the
    answers in the storage layer, so a client-supplied score is ignored.

    The response also carries a per-question ``review`` (correct answer + the
    SOP-based explanation) so the candidate sees why each answer was right or
    wrong. The review is returned only here, after answers are committed — it is
    never persisted to the attempt log and never exposed by the pre-test
    ``/api/onboarding-quiz`` endpoint.
    """
    payload = req.model_dump() if hasattr(req, "model_dump") else req.dict()
    entry = append_onboarding_attempt(payload)
    # Attach the answer/explanation review to the response only (not persisted).
    return {**entry, "review": review_onboarding_attempt(payload.get("answers"))}


@app.get("/api/onboarding-attempts")
def api_list_onboarding_attempts(
    limit: int = Query(default=50, ge=1, le=200),
    x_staff_access_token: str | None = Header(default=None),
) -> list[dict]:
    """Management review of onboarding results — gated behind staff access.

    Requires a valid staff token (from POST /api/staff-access/unlock) in the
    ``X-Staff-Access-Token`` header. Without it (or if staff access is not
    configured) nothing is returned. The response is a read-only summary: it
    omits the candidate's raw answer letters and never contained the answer key,
    passcodes, or the staff PIN.
    """
    if not staff_access.verify_token(x_staff_access_token):
        raise HTTPException(status_code=401, detail="staff access required")
    return [
        {k: v for k, v in attempt.items() if k != "answers"}
        for attempt in list_onboarding_attempts(limit)
    ]


@app.get("/", response_class=HTMLResponse)
def home() -> HTMLResponse:
    return _agent_page()


@app.get("/agent", response_class=HTMLResponse)
def site_ops_agent_page() -> HTMLResponse:
    return _agent_page()
