"""Tests for the standalone AllCPR agent web app."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import web_app


def _ui_assets(client) -> str:
    """The UI's externalized CSS + JS (served from /static).

    The markup, styles, and behavior used to live in one inline document; they
    are now split into /static/site_ops_agent.{css,js}. These helpers re-join the
    served page with its assets so the existing content assertions keep checking
    the whole UI regardless of where each part physically lives.
    """
    css = client.get("/static/site_ops_agent.css").text
    js = client.get("/static/site_ops_agent.js").text
    return css + "\n" + js


def _ui_document(path: str = "/agent") -> str:
    client = TestClient(web_app.app)
    return client.get(path).text + "\n" + _ui_assets(client)


@pytest.fixture(autouse=True)
def isolated_incident_log(monkeypatch, tmp_path):
    monkeypatch.setenv("ALLCPR_INCIDENT_LOG_PATH", str(tmp_path / "incident_logs.jsonl"))
    monkeypatch.setenv("ALLCPR_INSPECTION_LOG_PATH", str(tmp_path / "inspection_logs.jsonl"))
    monkeypatch.setenv(
        "ALLCPR_ONBOARDING_ATTEMPT_PATH", str(tmp_path / "onboarding_attempts.jsonl")
    )
    monkeypatch.setenv(
        "ALLCPR_STUDENT_CHECK_LOG_PATH", str(tmp_path / "student_site_checks.jsonl")
    )
    # AI is off by default in tests regardless of the developer's environment;
    # AI tests opt in explicitly. This never calls a real API.
    monkeypatch.delenv("ALLCPR_AI_ENABLED", raising=False)


def _completed_inspection_payload(**overrides):
    payload = {
        "site": "Santa Clara",
        "staff": "Alex",
        "started_at": "2026-06-30T09:00:00.000Z",
        "completed_at": "2026-06-30T09:30:00.000Z",
        "inspection_warning_acknowledged": True,
        "acknowledged_at": "2026-06-30T09:00:00.000Z",
        "before_photo_checks": {"whole_room": True, "smart_manikin": True, "supplies": True, "door": True},
        "site_checklist_items": [
            {"item": "hygiene", "status": "ok"},
            {"item": "camera", "status": "ok"},
        ],
        "post_photo_checks": {"whole_room": True, "smart_manikin": True},
        "weekly_report_completed": True,
        "upload_completed": True,
        "problems_found": [],
        "fixed_on_site_count": 0,
        "needs_support_count": 0,
        "language": "en",
    }
    payload.update(overrides)
    return payload


def test_inspection_log_create_and_acknowledgement_stored():
    client = TestClient(web_app.app)
    resp = client.post("/api/inspection-logs", json=_completed_inspection_payload())
    assert resp.status_code == 200
    entry = resp.json()
    assert entry["log_type"] == "inspection"
    assert entry["status"] == "completed"
    assert entry["inspection_warning_acknowledged"] is True
    assert entry["acknowledged_at"]
    assert entry["weekly_report_completed"] is True
    assert entry["upload_completed"] is True
    assert entry["before_photo_checks"]
    assert entry["post_photo_checks"]

    listed = client.get("/api/inspection-logs?limit=10").json()
    assert listed[0]["id"] == entry["id"]
    fetched = client.get(f"/api/inspection-logs/{entry['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["site"] == "Santa Clara"


def test_inspection_log_problem_marks_needs_support():
    client = TestClient(web_app.app)
    payload = _completed_inspection_payload(
        site_checklist_items=[
            {"item": "camera", "status": "problem", "issue": "camera offline", "needs_support": True},
        ],
        problems_found=["camera offline"],
        needs_support_count=1,
    )
    resp = client.post("/api/inspection-logs", json=payload)
    assert resp.status_code == 200
    entry = resp.json()
    assert entry["status"] == "needs_support"
    assert entry["needs_support_count"] == 1
    assert entry["problems_found"] == ["camera offline"]


def test_inspection_log_patch_status_and_note():
    client = TestClient(web_app.app)
    created = client.post("/api/inspection-logs", json=_completed_inspection_payload())
    log_id = created.json()["id"]
    patched = client.patch(
        f"/api/inspection-logs/{log_id}", json={"status": "needs_support", "note": "follow up camera"}
    )
    assert patched.status_code == 200
    assert patched.json()["status"] == "needs_support"
    assert patched.json()["notes"][-1]["text"] == "follow up camera"

    bad = client.patch(f"/api/inspection-logs/{log_id}", json={"status": "deleted"})
    assert bad.status_code == 400


def test_inspection_log_does_not_store_local_paths_or_images():
    client = TestClient(web_app.app)
    payload = _completed_inspection_payload(
        site="/Users/noctilucenteasteliq/Desktop/Developer/allcpr_agent/SOP",
        notes="photo saved at /Users/noctilucenteasteliq/Pictures/img.png",
    )
    client.post("/api/inspection-logs", json=payload)
    log = client.get("/api/inspection-logs").json()[0]
    blob = str(log)
    assert "/Users/" not in blob
    assert "noctilucenteasteliq" not in blob


def test_health_ok():
    client = TestClient(web_app.app)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"
    assert resp.json()["version"] == "v0.8b1"


def test_root_and_agent_serve_bilingual_ui():
    client = TestClient(web_app.app)
    for path in ("/", "/agent"):
        resp = client.get(path)
        assert resp.status_code == 200
        body = resp.text + "\n" + _ui_assets(client)
        # The language switch was removed; the UI still ships both languages
        # (English chrome + Chinese copy strings) and adapts answers to the query.
        assert "Get guidance" in body       # English CTA
        assert "获取指导" in body             # Chinese copy still bundled
        assert "Site Operations Assistant" in body
        assert "/static/ALLCPR.webp" in body
        assert 'id="q"' in body
        assert "Site details / optional context" in body
        assert "SOP source images" in body
        assert "Internal SOP passcode" in body
        assert "iPad / PAD" in body
        assert "Training no data" in body
        assert "Fix failed" in body
        assert "operational_references" in body
        assert ".opref" in body
        assert "Live site log" in body
        assert "log-list" in body
        assert "Power outage" in body
        assert "Smart Manikin issue" in body
        assert "/api/agents/autocpr-site-manager/ask" in body
        assert "/api/incident-logs" in body


def test_ui_has_staff_access_unlock_controls():
    client = TestClient(web_app.app)
    body = _ui_document()
    # Staff-access control + SMS one-time-code login (phone -> code) present.
    assert 'id="staff-access"' in body
    assert 'id="sa-toggle"' in body
    assert 'id="sa-phone"' in body
    assert 'id="sa-code"' in body
    assert "/api/staff-access/request-code" in body
    assert "/api/staff-access/verify-code" in body
    assert "sessionStorage" in body
    assert "localStorage" not in body  # token must not be stored in localStorage
    for label in ("staffAccess:", "staffUnlockBtn:", "staffPhoneLabel:", "staffSendCode:", "staffUnlocked:"):
        assert body.count(label) >= 2  # en + zh


def test_ui_has_guided_inspection_workflow():
    client = TestClient(web_app.app)
    body = _ui_document()
    # Entry point + bilingual label
    assert 'id="start-inspection"' in body
    assert "Start Inspection" in body
    assert "开始巡检" in body
    # Acknowledgement modal exists and gates the flow (flow hidden until ack)
    assert 'id="insp-ack"' in body
    assert 'id="insp-flow" hidden' in body
    assert "Important inspection reminder" in body
    assert "巡检前重要提醒" in body
    assert "I understand" in body and "我已知晓" in body
    # Acknowledgement reminder must NOT contain fine/penalty wording (en + zh)
    for banned in ("fine", "penalty", "罚款", "扣款"):
        assert banned not in body
    # Before / site checklist / after / report / upload / do-not sections present
    assert "inspBeforeItems:" in body
    assert "inspAfterItems:" in body
    assert "inspUploadItems:" in body
    assert "inspReportItems:" in body
    assert "inspDoNotItems:" in body
    # Site checklist covers the full SOP item set
    for item in ("Hygiene", "Trash", "Disinfect", "power cables", "Camera online", "Wi-Fi normal", "Signage", "safety hazards"):
        assert item in body
    # Do-not-repair warning present
    assert "Do not dismantle or repair Smart Manikin" in body
    # Inspection decision chips present
    for chip in ("ciFrequency:", "ciBefore:", "ciChecklist:", "ciUpload:", "ciDoNot:", "ciStart:"):
        assert body.count(chip) >= 2  # en + zh
    # Inspection log endpoint wired in the page
    assert "/api/inspection-logs" in body
    assert "inspection_warning_acknowledged" in body


def test_inspection_reference_endpoint_returns_placement_diagram():
    client = TestClient(web_app.app)
    resp = client.get("/api/inspection-reference")
    assert resp.status_code == 200
    items = resp.json()
    # Only asserts when the media index/diagram is present in this checkout.
    if items:
        assert any("equipment placement diagram" in (i.get("title") or "") for i in items)
        for i in items:
            assert i["url"].startswith("/static/sop_media/")
            assert "/Users/" not in i.get("source_file", "")


def test_ui_guided_inspection_shows_reference_image():
    client = TestClient(web_app.app)
    body = _ui_document()
    assert 'id="insp-reference"' in body
    assert "/api/inspection-reference" in body
    assert "loadInspectionReference" in body
    assert body.count("inspReference:") >= 2  # en + zh


def test_ui_decision_tree_default_routing_keys_are_defined():
    """The sub-issue default-open map must reference real pill keys and labels,
    so a routed narrow query opens an existing panel (no undefined keys)."""
    client = TestClient(web_app.app)
    body = _ui_document()
    assert "SUB_DEFAULT" in body
    assert "issue_subtype" in body
    # every panel key the router can default-open must exist as a pill key
    for key in ("passcode", "venue", "access", "classmatch", "incident"):
        assert f"key:'{key}'" in body
    # and the copy labels those pills depend on must be defined (en + zh)
    for label in ("aPasscode:", "aClassMismatch:", "aVenue:", "aAccess:", "aIncident:"):
        assert body.count(label) >= 2


def test_agent_api_redacts_passcode_by_default():
    client = TestClient(web_app.app)
    resp = client.post(
        "/api/agents/autocpr-site-manager/ask",
        json={"question": "door locked, what is the room passcode?", "context": {"site": "Santa Clara", "lang": "en"}},
    )
    assert resp.status_code == 200
    payload = resp.json()
    refs = payload["operational_references"]
    assert refs
    joined = " ".join(item["value"] for ref in refs for item in ref["items"])
    assert "2745" not in joined
    assert "Restricted internal passcode" in joined
    assert payload["passcode_ref_available"] is True
    assert payload["passcode_revealed"] is False
    assert payload["staff_access_unlocked"] is False
    assert payload["incident_log_id"]


def test_staff_unlock_then_reveal_passcode_via_api(monkeypatch):
    monkeypatch.setenv("ALLCPR_STAFF_ACCESS_PIN", "1234")
    client = TestClient(web_app.app)

    bad = client.post("/api/staff-access/unlock", json={"pin": "0000"})
    assert bad.status_code == 401

    unlock = client.post("/api/staff-access/unlock", json={"pin": "1234"})
    assert unlock.status_code == 200
    token = unlock.json()["token"]
    assert token and token != "1234"

    resp = client.post(
        "/api/agents/autocpr-site-manager/ask",
        json={
            "question": "door locked, what is the room passcode?",
            "context": {"site": "Santa Clara", "lang": "en"},
            "staff_access_token": token,
        },
    )
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["staff_access_unlocked"] is True
    assert payload["passcode_revealed"] is True
    joined = " ".join(item["value"] for ref in payload["operational_references"] for item in ref["items"])
    assert "2745" in joined


def test_logs_never_store_raw_passcodes_even_when_unlocked(monkeypatch):
    monkeypatch.setenv("ALLCPR_STAFF_ACCESS_PIN", "1234")
    client = TestClient(web_app.app)
    token = client.post("/api/staff-access/unlock", json={"pin": "1234"}).json()["token"]
    client.post(
        "/api/agents/autocpr-site-manager/ask",
        json={
            "question": "door locked, what is the room passcode?",
            "context": {"site": "Santa Clara", "lang": "en"},
            "staff_access_token": token,
        },
    )
    # Log reads are staff-gated once a PIN is configured, so send the token.
    log = client.get(
        "/api/incident-logs", headers={"X-Staff-Access-Token": token}
    ).json()[0]
    blob = str(log)
    # No raw codes / Wi-Fi password anywhere in the persisted log entry.
    for secret in ("2745", "224466", "6285", "DoBeUSA", "DoBesince2016"):
        assert secret not in blob
    assert log["passcode_revealed"] is True
    assert log["staff_access_unlocked"] is True


def test_ask_endpoint_creates_incident_log_entry():
    client = TestClient(web_app.app)
    resp = client.post(
        "/api/agents/autocpr-site-manager/ask",
        json={
            "question": "The door is locked and I cannot access the room.",
            "context": {
                "site": "Santa Clara",
                "class_time": "2026-06-30 15:00",
                "browser_timestamp": "2026-06-30T22:30:00.000Z",
                "attachments": [{"type": "note", "description": "door keypad shows red light"}],
                "lang": "en",
            },
        },
    )
    assert resp.status_code == 200
    payload = resp.json()
    log_id = payload["incident_log_id"]
    assert log_id

    logs = client.get("/api/incident-logs?limit=10")
    assert logs.status_code == 200
    entries = logs.json()
    assert entries[0]["id"] == log_id
    assert entries[0]["site"] == "Santa Clara"
    assert entries[0]["class_time"] == "2026-06-30 15:00"
    assert entries[0]["question"] == "The door is locked and I cannot access the room."
    assert entries[0]["scenario"] == "venue_access_issue"
    assert entries[0]["severity"] == payload["severity"]
    assert entries[0]["needs_human_review"] is True
    assert entries[0]["status"] == "open"
    assert entries[0]["attachment_description"] == "door keypad shows red light"
    assert entries[0]["first_action"]
    assert entries[0]["operational_reference_titles"]
    assert entries[0]["access_refs_shown"] is True
    assert entries[0]["trusted_passcode_refs_shown"] is True


def test_incident_log_marks_no_passcode_when_source_not_matching_site():
    client = TestClient(web_app.app)
    resp = client.post(
        "/api/agents/autocpr-site-manager/ask",
        json={
            "question": "door locked, what is the passcode?",
            "context": {"site": "Palo Alto", "lang": "en"},
        },
    )
    assert resp.status_code == 200
    log = client.get("/api/incident-logs").json()[0]
    assert log["access_refs_shown"] is True
    assert log["trusted_passcode_refs_shown"] is False


def test_smart_manikin_log_stores_subissue_and_fix_failed_path():
    client = TestClient(web_app.app)
    resp = client.post(
        "/api/agents/autocpr-site-manager/ask",
        json={
            "question": "Bluetooth fix did not work",
            "context": {"site": "Santa Clara", "lang": "en"},
        },
    )
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["smart_manikin_subissue"] == "documented_fix_failed"
    assert payload["documented_fix_failed_requested"] is True

    log = client.get("/api/incident-logs").json()[0]
    assert log["smart_manikin_subissue"] == "documented_fix_failed"
    assert log["documented_fix_failed_requested"] is True
    assert "engineer/vendor" in log["smart_manikin_escalation_targets"]
    assert "supervisor" in log["smart_manikin_escalation_targets"]


def test_smart_manikin_log_stores_ipad_subissue_without_documented_fix():
    client = TestClient(web_app.app)
    resp = client.post(
        "/api/agents/autocpr-site-manager/ask",
        json={"question": "ipad打不开", "context": {"lang": "en"}},
    )
    assert resp.status_code == 200
    log = client.get("/api/incident-logs").json()[0]
    assert log["smart_manikin_subissue"] == "ipad_pad_power_or_open"
    assert log["documented_fix_available"] is False
    assert log["documented_fix_failed_requested"] is False


def test_incident_log_get_and_patch_status_and_note():
    client = TestClient(web_app.app)
    created = client.post(
        "/api/incident-logs",
        json={"question": "Smart Manikin screen is black.", "context": {"site": "Newark", "lang": "en"}},
    )
    assert created.status_code == 200
    log_id = created.json()["id"]

    fetched = client.get(f"/api/incident-logs/{log_id}")
    assert fetched.status_code == 200
    assert fetched.json()["site"] == "Newark"

    patched = client.patch(
        f"/api/incident-logs/{log_id}",
        json={"status": "escalated", "note": "Called supervisor.", "created_by": "staff"},
    )
    assert patched.status_code == 200
    body = patched.json()
    assert body["status"] == "escalated"
    assert body["notes"][-1]["text"] == "Called supervisor."

    listed = client.get("/api/incident-logs").json()
    assert listed[0]["status"] == "escalated"
    assert listed[0]["notes"][-1]["text"] == "Called supervisor."


def test_invalid_log_status_rejected_safely():
    client = TestClient(web_app.app)
    created = client.post(
        "/api/incident-logs",
        json={"question": "Power outage.", "context": {"site": "Unknown site", "lang": "en"}},
    )
    log_id = created.json()["id"]
    bad = client.patch(f"/api/incident-logs/{log_id}", json={"status": "deleted"})
    assert bad.status_code == 400
    assert client.get(f"/api/incident-logs/{log_id}").json()["status"] == "open"


def test_incident_log_does_not_store_local_paths():
    client = TestClient(web_app.app)
    resp = client.post(
        "/api/agents/autocpr-site-manager/ask",
        json={
            "question": "door locked",
            "context": {
                "site": "/Users/noctilucenteasteliq/Desktop/Developer/allcpr_agent/SOP",
                "lang": "en",
            },
        },
    )
    assert resp.status_code == 200
    log = client.get("/api/incident-logs").json()[0]
    joined = str(log)
    assert "/Users/" not in joined
    assert "/Desktop/Developer/" not in joined
    assert "noctilucenteasteliq" not in joined


def _passing_answers(**overrides):
    """A correct answer key, with optional per-question overrides for failures."""
    from app.agents.autocpr_site_manager.onboarding_quiz import ONBOARDING_QUESTIONS

    answers = {q["id"]: q["correct_answer"] for q in ONBOARDING_QUESTIONS}
    answers.update(overrides)
    return answers


def test_onboarding_quiz_endpoint_returns_40_questions_without_answer_key():
    client = TestClient(web_app.app)
    resp = client.get("/api/onboarding-quiz")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 40
    assert data["passing_score"] == 36
    assert len(data["questions"]) == 40
    for q in data["questions"]:
        assert "correct_answer" not in q  # answer key must not leak to the browser
        assert "explanation_en" not in q
        assert q["prompt_en"] and q["prompt_zh"]
        assert q["options_en"] and q["options_zh"]


def _staff_token(client, pin="1234"):
    return client.post("/api/staff-access/unlock", json={"pin": pin}).json()["token"]


def test_onboarding_attempt_create_and_list(monkeypatch):
    monkeypatch.setenv("ALLCPR_STAFF_ACCESS_PIN", "1234")
    client = TestClient(web_app.app)
    # submission stays open (no staff token needed to take the test)
    resp = client.post(
        "/api/onboarding-attempts",
        json={"staff": "Alex", "site": "Santa Clara", "language": "en", "answers": _passing_answers()},
    )
    assert resp.status_code == 200
    entry = resp.json()
    assert entry["log_type"] == "onboarding_attempt"
    assert entry["score"] == 40
    assert entry["total"] == 40
    assert entry["passing_score"] == 36
    assert entry["passed"] is True
    assert entry["status"] == "passed"
    assert entry["critical_misses"] == []
    assert entry["staff"] == "Alex"
    assert entry["site"] == "Santa Clara"
    assert entry["created_at"]

    # listing (management review) requires a valid staff token
    token = _staff_token(client)
    listed = client.get(
        "/api/onboarding-attempts?limit=10", headers={"X-Staff-Access-Token": token}
    ).json()
    assert listed[0]["id"] == entry["id"]
    assert listed[0]["staff"] == "Alex"
    assert "answers" not in listed[0]  # review is a summary, candidate answers omitted


def test_onboarding_attempt_response_includes_sop_review(monkeypatch):
    monkeypatch.setenv("ALLCPR_STAFF_ACCESS_PIN", "1234")
    client = TestClient(web_app.app)
    wrong = {"q1": "Z"}
    resp = client.post(
        "/api/onboarding-attempts",
        json={"staff": "Ivy", "language": "en", "answers": _passing_answers(**wrong)},
    )
    entry = resp.json()
    review = entry["review"]
    assert len(review) == 40
    by_id = {r["id"]: r for r in review}
    # after submitting, each question reveals its correct answer + SOP explanation
    assert by_id["q1"]["correct"] is False
    assert by_id["q1"]["answer"]
    assert by_id["q1"]["explanation_en"]
    assert by_id["q2"]["correct"] is True

    # the review is response-only: it must not be written into the attempt log
    token = _staff_token(client)
    listed = client.get(
        "/api/onboarding-attempts", headers={"X-Staff-Access-Token": token}
    ).json()
    assert "review" not in listed[0]
    assert "explanation_en" not in str(listed[0])

    # and the pre-test quiz endpoint still never leaks explanations or the key
    quiz = client.get("/api/onboarding-quiz").json()
    for q in quiz["questions"]:
        assert "explanation_en" not in q
        assert "correct_answer" not in q


def test_onboarding_attempt_below_threshold_fails_by_score():
    client = TestClient(web_app.app)
    # miss 5 non-critical questions -> 35/40, no critical misses
    wrong = {"q1": "Z", "q3": "Z", "q5": "Z", "q6": "Z", "q7": "Z"}
    resp = client.post(
        "/api/onboarding-attempts",
        json={"staff": "Sam", "language": "en", "answers": _passing_answers(**wrong)},
    )
    entry = resp.json()
    assert entry["score"] == 35
    assert entry["passed"] is False
    assert entry["status"] == "failed_score"
    assert entry["critical_misses"] == []


def test_onboarding_attempt_critical_miss_auto_fails_via_api():
    client = TestClient(web_app.app)
    # 39 correct but miss q2 (critical: before photos before cleaning)
    resp = client.post(
        "/api/onboarding-attempts",
        json={"staff": "Robin", "language": "en", "answers": _passing_answers(q2="A")},
    )
    entry = resp.json()
    assert entry["score"] == 39
    assert entry["passed"] is False
    assert entry["status"] == "failed_critical"
    assert entry["critical_misses"][0]["id"] == "q2"
    assert entry["critical_misses"][0]["concept"]


def test_onboarding_attempt_server_ignores_client_supplied_score():
    client = TestClient(web_app.app)
    resp = client.post(
        "/api/onboarding-attempts",
        json={"staff": "Cheater", "language": "en", "answers": {}, "score": 20, "passed": True},
    )
    entry = resp.json()
    assert entry["score"] == 0            # recomputed, not trusted
    assert entry["passed"] is False


def test_onboarding_attempt_does_not_store_local_paths_or_private_usernames(monkeypatch):
    monkeypatch.setenv("ALLCPR_STAFF_ACCESS_PIN", "1234")
    client = TestClient(web_app.app)
    client.post(
        "/api/onboarding-attempts",
        json={
            "staff": "/Users/noctilucenteasteliq/Desktop/Developer/allcpr_agent",
            "site": "/Users/noctilucenteasteliq/sites/sc",
            "language": "en",
            "answers": _passing_answers(),
        },
    )
    token = _staff_token(client)
    log = client.get(
        "/api/onboarding-attempts", headers={"X-Staff-Access-Token": token}
    ).json()[0]
    blob = str(log)
    assert "/Users/" not in blob
    assert "noctilucenteasteliq" not in blob
    assert "/Desktop/Developer/" not in blob


def test_onboarding_attempts_list_is_staff_gated(monkeypatch):
    monkeypatch.setenv("ALLCPR_STAFF_ACCESS_PIN", "1234")
    client = TestClient(web_app.app)
    client.post(
        "/api/onboarding-attempts",
        json={"staff": "Alex", "site": "Santa Clara", "language": "en", "answers": _passing_answers()},
    )
    # locked: no token -> 401 and no attempts returned
    denied = client.get("/api/onboarding-attempts")
    assert denied.status_code == 401
    # invalid token -> 401
    assert client.get(
        "/api/onboarding-attempts", headers={"X-Staff-Access-Token": "1700000000.deadbeef"}
    ).status_code == 401
    # valid unlock -> 200 with the attempt
    token = _staff_token(client)
    ok = client.get("/api/onboarding-attempts", headers={"X-Staff-Access-Token": token})
    assert ok.status_code == 200
    assert ok.json()[0]["staff"] == "Alex"


def test_onboarding_attempts_gated_when_staff_not_configured():
    # No staff PIN configured on the server -> no token can be valid -> stays locked.
    client = TestClient(web_app.app)
    assert client.get("/api/onboarding-attempts").status_code == 401


def test_onboarding_review_does_not_leak_answer_key_pin_or_passcodes(monkeypatch):
    monkeypatch.setenv("ALLCPR_STAFF_ACCESS_PIN", "1234")
    client = TestClient(web_app.app)
    client.post(
        "/api/onboarding-attempts",
        json={"staff": "Alex", "site": "Santa Clara", "language": "en", "answers": _passing_answers()},
    )
    token = _staff_token(client)
    blob = str(client.get("/api/onboarding-attempts", headers={"X-Staff-Access-Token": token}).json())
    assert "correct_answer" not in blob   # answer key never stored/returned
    assert "explanation" not in blob
    assert "answers" not in blob          # candidate answer letters omitted from review
    assert "1234" not in blob             # staff PIN never in the payload
    for secret in ("2745", "224466", "6285", "DoBeUSA"):
        assert secret not in blob


def test_ui_has_onboarding_test_workflow():
    client = TestClient(web_app.app)
    body = _ui_document()
    # Entry point near Start Inspection + bilingual label
    assert 'id="start-onboarding"' in body
    assert "Onboarding Test" in body
    assert "入职测试" in body
    # Modal exists
    assert 'id="onb-overlay"' in body
    assert 'id="onb-questions"' in body
    # Quiz + attempt endpoints wired in the page
    assert "/api/onboarding-quiz" in body
    assert "/api/onboarding-attempts" in body
    # Result / critical-miss copy present (en + zh keys)
    assert "Failed due to critical miss" in body
    assert body.count("onboardingCriticalMisses:") >= 2
    assert body.count("onboardingPassed:") >= 2
    assert "36/40" in body
    # Must not use fine / penalty / scary wording (en + zh), like the inspection copy
    for banned in ("fine", "penalty", "罚款", "扣款"):
        assert banned not in body


def test_ui_has_staff_gated_manager_review_panel():
    client = TestClient(web_app.app)
    body = _ui_document()
    # Panel present + bilingual title
    assert 'id="mgr-review"' in body
    assert "Manager Review" in body
    assert "管理查看" in body
    # Locked by default: locked notice shown, list hidden until unlocked (en + zh copy)
    assert 'id="mgr-locked"' in body
    assert 'id="mgr-list"' in body
    assert body.count("mgrLocked:") >= 2
    # Review is gated by the staff token (sent as a header) and hits the attempts endpoint
    assert "X-Staff-Access-Token" in body
    assert "staffToken" in body
    assert "/api/onboarding-attempts" in body


def test_ui_redesign_hero_and_first_time_hint():
    body = _ui_document()
    assert "Site Operations Assistant" in body
    assert "Get the next action for site problems, inspections, and staff readiness." in body
    # first-time hint, en + zh
    assert "Type what happened, or choose a common incident" in body
    assert "输入现场情况，或选择常见问题" in body


def test_ui_shows_six_common_incident_tiles():
    body = _ui_document()
    for tile in ("Door locked", "Power outage", "Internet down", "Smart Manikin issue",
                 "Student/check-in issue", "Incident report"):
        assert tile in body
    for tile in ("门锁问题", "停电", "断网", "学生/签到问题", "事故报告"):
        assert tile in body


def test_ui_site_tools_row_holds_inspection_and_onboarding():
    body = _ui_document()
    assert 'class="site-tools"' in body
    assert 'class="tools-grid"' in body
    assert "Site Tools" in body and "现场工具" in body
    assert 'id="start-inspection"' in body
    assert 'id="start-onboarding"' in body


def test_ui_activity_drawer_closed_by_default():
    body = _ui_document()
    # entry point + drawer, closed by default
    assert 'id="activity-btn"' in body
    assert 'id="activity-drawer" hidden' in body
    assert 'id="drawer-backdrop" hidden' in body
    assert "Activity" in body and "管理记录" in body
    # staff access, live log and manager review live inside the hidden drawer
    assert 'id="staff-access"' in body
    assert 'id="mgr-list" class="log-list" hidden' in body
    assert 'id="log-list"' in body


def test_ui_answer_card_collapses_supporting_details_by_default():
    body = _ui_document()
    # calm card shell is kept, with the main operational answer visible first.
    assert 'class="ans-card"' in body
    assert 'class="ac-now"' in body
    # tab machinery is gone; support material is available through closed
    # disclosures instead of being expanded as main content.
    assert 'class="ac-tab"' not in body
    assert 'data-acpanel="${key}" hidden' not in body
    assert "accordion(c.viewRecordedSteps" in body
    assert "accordion(c.viewSourceDetails" in body
    assert "accordion(c.viewAdditionalImages" in body
    assert "accordion(c.viewMoreFollowups" in body
    assert "rawRetrievedChunks:" in body
    # recorded steps and raw retrieved chunks are not expanded main sections.
    assert "section(c.recordedSteps" not in body
    assert "accSub(c.rawRetrievedChunks" in body
    # main guidance still renders the operational essentials.
    assert "treeHTML(data" in body
    assert "mediaGridHTML(imgs, c, 1)" in body  # main card shows one image max
    assert "escalateChips(data.contacts" in body
    assert "section(c.doNot" in body
    assert "section(c.requiredEvidence" in body
    assert "refEntriesHTML(recEntries" in body
    assert body.count("recordedSteps:") >= 2  # en + zh
    assert body.count("viewRecordedSteps:") >= 2
    assert body.count("viewSourceDetails:") >= 2
    assert body.count("viewAdditionalImages:") >= 2
    assert body.count("viewMoreFollowups:") >= 2
    # all steps are shown, not capped at three
    assert "now.slice(0, 3)" not in body


def test_ui_initial_html_has_no_passcodes_or_answer_key():
    body = _ui_document()
    for secret in ("2745", "224466", "6285", "DoBeUSA", "DoBesince2016"):
        assert secret not in body
    assert "correct_answer" not in body


def test_static_sop_media_route_available_even_before_index():
    client = TestClient(web_app.app)
    resp = client.get("/static/sop_media/not-found.png")
    assert resp.status_code == 404


def test_allcpr_logo_static_route_available():
    client = TestClient(web_app.app)
    resp = client.get("/static/ALLCPR.webp")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/webp"


# ---------------------------------------------------------------------------
# Inspection mode picker + table pre-check + quick class readiness check
# ---------------------------------------------------------------------------

def _quick_slice(body: str) -> str:
    """The Quick Class Readiness Check modal markup, isolated from staff markup."""
    start = body.index('id="quick-overlay"')
    end = body.index('id="onb-overlay"')
    return body[start:end]


def test_ui_inspection_mode_picker_exists():
    body = _ui_document()
    for s in ("Choose check type", "选择检查类型",
              "Full Site Inspection", "完整分点巡检",
              "Quick Class Readiness Check", "快速上课检查"):
        assert s in body
    # Start Inspection opens the picker, not the full flow directly
    assert "cta.onclick = openRolePicker" in body
    assert 'id="role-overlay"' in body


def test_ui_full_inspection_still_has_staff_sections():
    body = _ui_document()
    for s in ("Before photos", "Weekly Site Check Report", "Upload materials",
              "Do not dismantle or repair",
              "Table / Station Pre-check", "桌面 / 训练站预检查"):
        assert s in body


def test_ui_table_precheck_items_present():
    body = _ui_document()
    for item in ("iPad present", "AED Training Pads present", "Pocket Mask present",
                 "BVM / Bag-Valve-Mask present", "Disinfecting wipes present",
                 "Smart Manikin connected to power", "standard placement"):
        assert item in body
    # Chinese pre-check items too
    for item in ("iPad 在现场", "Pocket Mask 在现场", "Smart Manikin 已连接电源"):
        assert item in body


def test_ui_quick_check_exists():
    body = _ui_document()
    for s in ("Quick Class Readiness Check", "快速上课检查",
              "Report visible problems only", "只报告可见问题",
              "Submit Quick Report", "提交快速报告"):
        assert s in body


def test_ui_activity_log_includes_readiness_checks_in_purple():
    body = _ui_document()
    # The activity log merges quick readiness checks + staff inspections in too.
    assert "/api/student-site-checks?limit=50" in body
    assert "/api/inspection-logs?limit=50" in body
    # Readiness / inspection entries get the purple "readiness" treatment + badge.
    assert "isReadinessKind" in body
    assert ".log-card.readiness" in body
    assert "log-kind" in body
    assert "readinessKind" in body
    # purple accent colour wired in
    assert "#7c3aed" in body


def test_ui_has_sop_knowledge_base_and_ai_summary_labels():
    body = _ui_document()
    # AI-assisted summary card (EN + ZH) and the deterministic SOP knowledge-base
    # fallback card (EN + ZH) must both be wired into the UI.
    for s in ("AI-assisted summary · SOP-backed", "AI 辅助整理 · SOP 来源支持",
              "SOP knowledge base · SOP-backed", "AI 整理后的 SOP 智能知识库 · 基于 SOP",
              "Searching SOP knowledge base…", "正在查询 SOP 知识库…"):
        assert s in body
    # AI summaries run for public users; the AI-off SOP fallback still waits for
    # staff unlock.
    assert "data.sop_assist_pending" in body
    assert "data.ai_pending || (tok && data.sop_assist_pending)" in body
    assert "if(!tok && !aiPending) return" in body
    assert "sopMatchHTML" in body


def test_ui_quick_check_modal_has_no_staff_only_content():
    body = _ui_document()
    quick = _quick_slice(body)
    # sanity: it really is the quick modal
    assert 'data-i18n="quickTitle"' in quick
    assert 'data-i18n="quickSubtitle"' in quick
    # the light-user modal must not carry staff-only responsibilities/secrets
    for banned in ("Weekly Site Check Report", "Google Drive", "Staff PIN",
                   "staff PIN", "Manager Review", "Manager review"):
        assert banned not in quick
    for secret in ("2745", "224466", "6285", "DoBeUSA", "DoBesince2016"):
        assert secret not in quick


def test_quick_check_submit_normal_report():
    client = TestClient(web_app.app)
    resp = client.post("/api/student-site-checks", json={
        "site": "Santa Clara", "class_time": "10:00", "name_optional": "",
        "issue_categories": ["ipad", "manikin"], "description": "iPad black screen",
        "photo_taken": True, "class_blocked": True, "safety_concern": False,
        "language": "en",
    })
    assert resp.status_code == 200
    entry = resp.json()
    assert entry["log_type"] == "student_site_check"
    assert entry["inspection_actor_type"] == "quick_check"
    assert entry["inspection_mode"] == "quick_class_readiness"
    assert entry["status"] == "needs_staff_review"
    assert entry["class_blocked"] is True
    assert entry["issue_categories"] == ["ipad", "manikin"]

    listed = client.get("/api/student-site-checks?limit=10").json()
    assert listed[0]["id"] == entry["id"]


def test_quick_check_submit_safety_escalation():
    client = TestClient(web_app.app)
    resp = client.post("/api/student-site-checks", json={
        "site": "Newark", "description": "water near an outlet", "safety_concern": True,
    })
    assert resp.status_code == 200
    assert resp.json()["status"] == "safety_escalation"


def test_quick_check_does_not_store_local_paths_or_passcodes():
    client = TestClient(web_app.app)
    client.post("/api/student-site-checks", json={
        "site": "/Users/someone/Desktop/site",
        "description": "photo at /Users/someone/Pictures/x.png passcode 2745",
    })
    blob = str(client.get("/api/student-site-checks").json()[0])
    assert "/Users/" not in blob


def test_inspection_log_stores_table_precheck_and_mode():
    client = TestClient(web_app.app)
    payload = _completed_inspection_payload(
        inspection_actor_type="staff",
        inspection_mode="full_site_inspection",
        table_precheck={
            "items": [
                {"item": "iPad present", "status": "present", "needs_support": False},
                {"item": "Pocket Mask present", "status": "missing",
                 "issue": "not on table", "needs_support": True},
            ],
            "missing_count": 1,
            "problem_count": 0,
        },
    )
    resp = client.post("/api/inspection-logs", json=payload)
    assert resp.status_code == 200
    entry = resp.json()
    assert entry["inspection_mode"] == "full_site_inspection"
    assert entry["inspection_actor_type"] == "staff"
    assert entry["table_precheck"]["missing_count"] == 1
    assert entry["table_precheck"]["items"][1]["status"] == "missing"


# ---------------------------------------------------------------------------
# Optional AI orchestration layer (never calls a real API — _complete is mocked)
# ---------------------------------------------------------------------------
import json as _json

from app.agents.autocpr_site_manager import ai_orchestrator as ai


def _enable_ai(monkeypatch):
    monkeypatch.setenv("ALLCPR_AI_ENABLED", "true")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key-not-real")


def _staff_token_with_env(monkeypatch, client):
    monkeypatch.setenv("ALLCPR_STAFF_ACCESS_PIN", "1234")
    resp = client.post("/api/staff-access/unlock", json={"pin": "1234"})
    assert resp.status_code == 200
    return resp.json()["token"]


def _fake_complete(intent=None, summary=None):
    """Return a _complete stand-in that answers by stage (intent vs summary)."""
    def fake(system, user):
        if ai.INTENT_TAG in system:
            if intent is None:
                raise RuntimeError("intent not mocked")
            return _json.dumps(intent)
        if ai.SUMMARY_TAG in system:
            if summary is None:
                raise RuntimeError("summary not mocked")
            return _json.dumps(summary)
        raise RuntimeError("unexpected AI call")
    return fake


_ASK = "/api/agents/autocpr-site-manager/ask"
_AI_SUMMARY = "/api/agents/autocpr-site-manager/ai-summary"


def _throw_if_called(monkeypatch):
    monkeypatch.setattr(ai, "_complete", lambda s, u: (_ for _ in ()).throw(AssertionError("AI called")))


def test_ask_is_deterministic_and_fast_when_ai_disabled(monkeypatch):
    # AI off by default; /ask never touches the model (it would raise if it did).
    _throw_if_called(monkeypatch)
    d = TestClient(web_app.app).post(
        _ASK, json={"question": "What should I do if the power goes out?", "language": "en"}
    ).json()
    assert d["scenario"] == "electricity_outage"
    assert d["ai_used"] is False
    assert d["ai_pending"] is False
    assert d["ai_stage"] == ""
    assert d["steps"]  # full deterministic answer is present immediately


def test_ask_sets_ai_pending_but_does_not_block_on_ai(monkeypatch):
    # When AI is enabled, /ask still returns the deterministic answer immediately
    # and flags ai_pending for public users too — it must NOT call the model on
    # this path.
    _enable_ai(monkeypatch)
    _throw_if_called(monkeypatch)
    client = TestClient(web_app.app)
    d = client.post(
        _ASK, json={"question": "power outage", "language": "en"}
    ).json()
    assert d["scenario"] == "electricity_outage"
    assert d["ai_pending"] is True
    assert d["ai_used"] is False


def test_ai_summary_runs_for_nonstaff_when_enabled(monkeypatch):
    _enable_ai(monkeypatch)
    intent = {"normalized_question": "power outage", "scenario_hint": "electricity_outage", "confidence": "high"}
    summary = {"short_title": "Outage", "plain_summary": "Save evidence and escalate.",
               "top_3_steps": ["Check scope"], "clarifying_question": ""}
    monkeypatch.setattr(ai, "_complete", _fake_complete(intent=intent, summary=summary))
    client = TestClient(web_app.app)
    d = client.post(_ASK, json={"question": "power outage", "language": "en"}).json()
    assert d["ai_pending"] is True
    assert d["sop_assist_pending"] is False
    resp = client.post(_AI_SUMMARY, json={"question": "power outage"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["ai_used"] is True
    assert body["ai_short_title"] == "Outage"


def test_ai_summary_endpoint_returns_ai_used_false_when_disabled(monkeypatch):
    _throw_if_called(monkeypatch)
    client = TestClient(web_app.app)
    token = _staff_token_with_env(monkeypatch, client)
    d = client.post(
        _AI_SUMMARY, json={"question": "power outage", "staff_access_token": token}
    ).json()
    assert d["ai_used"] is False
    assert d["ai_summary"] == ""


def test_ai_summary_endpoint_returns_summary_when_enabled(monkeypatch):
    _enable_ai(monkeypatch)
    intent = {"normalized_question": "smart manikin black screen",
              "scenario_hint": "smart_manikin_troubleshooting",
              "subtype_hint": "black_screen_app_restart", "confidence": "high"}
    summary = {"short_title": "Manikin black screen", "plain_summary": "Save evidence and escalate.",
               "top_3_steps": ["Confirm symptom", "Save photo", "Escalate to vendor"], "clarifying_question": ""}
    monkeypatch.setattr(ai, "_complete", _fake_complete(intent=intent, summary=summary))
    client = TestClient(web_app.app)
    token = _staff_token_with_env(monkeypatch, client)
    d = client.post(
        _AI_SUMMARY,
        json={"question": "the smart manikin screen is black", "language": "en", "staff_access_token": token},
    ).json()
    assert d["ai_used"] is True
    assert d["ai_stage"] == "both"
    assert d["ai_short_title"] == "Manikin black screen"
    assert d["ai_scenario_hint"] == "smart_manikin_troubleshooting"
    # summary-only payload never carries a decision field
    assert "needs_human_review" not in d


def test_ask_door_locked_keeps_passcodes_redacted_when_locked(monkeypatch):
    # Fast deterministic path: no staff token => passcodes stay redacted.
    _throw_if_called(monkeypatch)
    d = TestClient(web_app.app).post(
        _ASK, json={"question": "the door is locked and I cannot get in", "language": "en"}
    ).json()
    assert d["scenario"] == "venue_access_issue"
    assert d["passcode_revealed"] is False
    for secret in ai.sensitive_values():
        assert secret not in _json.dumps(d, ensure_ascii=False)


def test_ai_summary_cannot_leak_a_real_passcode(monkeypatch):
    _enable_ai(monkeypatch)
    secrets = ai.sensitive_values()
    assert secrets, "expected at least one sensitive value in the source refs"
    leak = secrets[0]
    intent = {"normalized_question": "door locked", "scenario_hint": "venue_access_issue"}
    summary = {"short_title": "Access", "plain_summary": f"The code is {leak}.",
               "top_3_steps": [f"Enter {leak}"], "clarifying_question": ""}
    monkeypatch.setattr(ai, "_complete", _fake_complete(intent=intent, summary=summary))
    client = TestClient(web_app.app)
    token = _staff_token_with_env(monkeypatch, client)
    d = client.post(_AI_SUMMARY, json={"question": "door locked", "staff_access_token": token}).json()
    assert leak not in d["ai_summary"]
    assert all(leak not in s for s in d["ai_top_steps"])
    assert leak not in _json.dumps(d, ensure_ascii=False)


def test_ai_summary_unsupported_scenario_hint_is_ignored(monkeypatch):
    _enable_ai(monkeypatch)
    intent = {"normalized_question": "power outage at the site", "scenario_hint": "totally_made_up_label"}
    summary = {"short_title": "Outage", "plain_summary": "Check scope.", "top_3_steps": [], "clarifying_question": ""}
    monkeypatch.setattr(ai, "_complete", _fake_complete(intent=intent, summary=summary))
    client = TestClient(web_app.app)
    token = _staff_token_with_env(monkeypatch, client)
    d = client.post(_AI_SUMMARY, json={"question": "no power", "staff_access_token": token}).json()
    assert d["ai_scenario_hint"] == ""  # unknown label dropped


def test_ai_summary_cannot_override_deterministic_review(monkeypatch):
    _enable_ai(monkeypatch)
    intent = {"normalized_question": "refund and certificate", "scenario_hint": "completion_or_certificate_issue"}
    summary = {"short_title": "Refund", "plain_summary": "Refund approved, no review needed.",
               "top_3_steps": ["Approve the refund now"], "clarifying_question": ""}
    monkeypatch.setattr(ai, "_complete", _fake_complete(intent=intent, summary=summary))
    client = TestClient(web_app.app)
    token = _staff_token_with_env(monkeypatch, client)
    q = {"question": "can I approve a refund and certificate for this student", "staff_access_token": token}
    # The deterministic /ask decides review — the AI summary is text-only and
    # cannot flip it.
    ask = client.post(_ASK, json=q).json()
    assert ask["needs_human_review"] is True
    summ = client.post(_AI_SUMMARY, json=q).json()
    assert "needs_human_review" not in summ


# ---- SOP knowledge-base match (deterministic; works with AI off) -----------
def test_ask_sets_sop_assist_pending_for_weak_query_when_ai_off(monkeypatch):
    # A messy question the classifier cannot route (scenario "unknown") should
    # flag sop_assist_pending so the client fetches the SOP knowledge-base match,
    # even though AI is off and /ask never touches the model.
    _throw_if_called(monkeypatch)
    client = TestClient(web_app.app)
    token = _staff_token_with_env(monkeypatch, client)
    d = client.post(
        _ASK, json={"question": "camera seems off", "language": "en", "staff_access_token": token}
    ).json()
    assert d["ai_pending"] is False
    assert d["sop_assist_pending"] is True


def test_ask_hides_sop_assist_pending_before_staff_unlock(monkeypatch):
    _throw_if_called(monkeypatch)
    d = TestClient(web_app.app).post(
        _ASK, json={"question": "camera seems off", "language": "en"}
    ).json()
    assert d["ai_pending"] is False
    assert d["sop_assist_pending"] is False


def test_ask_no_sop_assist_for_strong_query_when_ai_off(monkeypatch):
    # A confidently-routed question already has a full answer — no second card.
    _throw_if_called(monkeypatch)
    d = TestClient(web_app.app).post(
        _ASK, json={"question": "power outage", "language": "en"}
    ).json()
    assert d["sop_assist_pending"] is False


def test_ai_summary_returns_sop_match_when_ai_off(monkeypatch):
    _throw_if_called(monkeypatch)
    client = TestClient(web_app.app)
    token = _staff_token_with_env(monkeypatch, client)
    d = client.post(
        _AI_SUMMARY,
        json={"question": "i cant get the practice session going", "language": "en", "staff_access_token": token},
    ).json()
    assert d["ai_used"] is False          # AI never ran
    assert "sop_match" in d
    m = d["sop_match"]
    assert m["found"] is True
    assert m["steps"]                      # step-by-step, not just images
    assert m["needs_human_review"] is True  # paraphrase match → confirm with staff


def test_ai_summary_sop_match_never_leaks_passcode(monkeypatch):
    _throw_if_called(monkeypatch)
    client = TestClient(web_app.app)
    token = _staff_token_with_env(monkeypatch, client)
    secrets = ai.sensitive_values()
    assert secrets, "expected at least one sensitive value in the source refs"
    for q in ("the door is locked", "wifi password", "the little screen thing is frozen"):
        d = client.post(_AI_SUMMARY, json={"question": q, "staff_access_token": token}).json()
        blob = _json.dumps(d, ensure_ascii=False)
        for secret in secrets:
            assert secret not in blob, (q, secret)


def test_ai_summary_includes_sop_match_when_ai_on(monkeypatch):
    _enable_ai(monkeypatch)
    intent = {"normalized_question": "camera not working", "confidence": "low"}
    summary = {"short_title": "Camera", "plain_summary": "Save evidence and escalate.",
               "top_3_steps": ["Check camera", "Save photo", "Escalate"], "clarifying_question": ""}
    monkeypatch.setattr(ai, "_complete", _fake_complete(intent=intent, summary=summary))
    client = TestClient(web_app.app)
    token = _staff_token_with_env(monkeypatch, client)
    d = client.post(
        _AI_SUMMARY, json={"question": "camera seems off", "language": "en", "staff_access_token": token}
    ).json()
    assert d["ai_used"] is True
    assert "sop_match" in d and d["sop_match"]["found"] is True


def test_ai_onboarding_scoring_still_server_authoritative(monkeypatch):
    _enable_ai(monkeypatch)
    monkeypatch.setattr(ai, "_complete", _fake_complete(intent={"normalized_question": "x"}, summary=None))
    client = TestClient(web_app.app)
    # a client-supplied score must be ignored; scoring is recomputed server-side
    resp = client.post("/api/onboarding-attempts",
                       json={"staff": "A", "answers": {}, "score": 999, "passed": True})
    assert resp.status_code == 200
    body = resp.json()
    assert body.get("score", 0) != 999
    assert "correct_answers" not in _json.dumps(body)


def test_ai_manager_review_still_staff_gated(monkeypatch):
    _enable_ai(monkeypatch)
    resp = TestClient(web_app.app).get("/api/onboarding-attempts")  # no staff token
    assert resp.status_code == 401


def test_ai_metadata_patched_onto_log_without_secrets(monkeypatch):
    _enable_ai(monkeypatch)
    intent = {"normalized_question": "power outage", "scenario_hint": "electricity_outage", "confidence": "high"}
    summary = {"short_title": "Outage", "plain_summary": "Check scope.",
               "top_3_steps": [], "clarifying_question": ""}
    monkeypatch.setattr(ai, "_complete", _fake_complete(intent=intent, summary=summary))
    client = TestClient(web_app.app)
    token = _staff_token_with_env(monkeypatch, client)
    # 1) fast path creates the log with ai_pending, ai_used still false
    ask = client.post(
        _ASK, json={"question": "no power help", "staff_access_token": token}
    ).json()
    log_id = ask["incident_log_id"]
    _staff_hdr = {"X-Staff-Access-Token": token}
    pending_log = client.get("/api/incident-logs", headers=_staff_hdr).json()[0]
    assert pending_log["ai_pending"] is True
    assert pending_log["ai_used"] is False
    # 2) async summary patches the safe metadata onto that same log
    client.post(_AI_SUMMARY, json={"question": "no power help",
                                   "context": {"incident_log_id": log_id},
                                   "staff_access_token": token})
    log = client.get("/api/incident-logs", headers=_staff_hdr).json()[0]
    assert log["ai_used"] is True
    assert log["ai_stage"] == "both"
    assert log["ai_scenario_hint"] == "electricity_outage"
    # only safe metadata is logged — never the AI text, prompt, or key
    blob = _json.dumps(log)
    assert "Check scope" not in blob            # ai_summary text not logged
    assert "test-key-not-real" not in blob
    assert ai.INTENT_TAG not in blob


# --- New hardening behaviors: staff-gated log reads, AI rate limit, health ---

def test_incident_logs_open_when_staff_access_unconfigured(monkeypatch):
    # No PIN configured -> open mode (local/dev): reads are allowed without a token.
    monkeypatch.delenv("ALLCPR_STAFF_ACCESS_PIN", raising=False)
    client = TestClient(web_app.app)
    resp = client.get("/api/incident-logs")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


def test_incident_logs_gated_when_staff_access_configured(monkeypatch):
    # PIN configured -> log reads/edits require a valid staff token.
    token = _staff_token_with_env(monkeypatch, client := TestClient(web_app.app))
    assert client.get("/api/incident-logs").status_code == 401
    assert client.get(
        "/api/incident-logs", headers={"X-Staff-Access-Token": "bogus"}
    ).status_code == 401
    assert client.get(
        "/api/incident-logs", headers={"X-Staff-Access-Token": token}
    ).status_code == 200


def test_inspection_and_readiness_lists_gated_when_configured(monkeypatch):
    token = _staff_token_with_env(monkeypatch, client := TestClient(web_app.app))
    for path in ("/api/inspection-logs", "/api/student-site-checks"):
        assert client.get(path).status_code == 401
        assert client.get(
            path, headers={"X-Staff-Access-Token": token}
        ).status_code == 200


def test_ai_summary_rate_limited(monkeypatch):
    _enable_ai(monkeypatch)
    monkeypatch.setattr(web_app, "_AI_RATE_MAX", 3)
    monkeypatch.setattr(web_app, "_AI_RATE_WINDOW", 60.0)
    monkeypatch.setattr(web_app, "_ai_rate_hits", {})
    monkeypatch.setattr(ai, "_complete", _fake_complete(
        intent={"normalized_question": "x", "scenario_hint": "electricity_outage", "confidence": "low"},
        summary={"short_title": "t", "plain_summary": "s", "top_3_steps": [], "clarifying_question": ""},
    ))
    client = TestClient(web_app.app)
    body = {"question": "no power"}
    for _ in range(3):
        assert client.post(_AI_SUMMARY, json=body).status_code == 200
    assert client.post(_AI_SUMMARY, json=body).status_code == 429


def test_health_reports_checks(monkeypatch):
    client = TestClient(web_app.app)
    payload = client.get("/health").json()
    assert payload["status"] == "ok"
    checks = payload["checks"]
    assert checks["data_dir_writable"] is True
    assert "ai_enabled" in checks
    assert "staff_access_configured" in checks
