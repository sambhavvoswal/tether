"""Voice journaling, exports, guardian portal, clinics, notifications, support,
timeline/insights and account deletion."""

from datetime import date, timedelta

from conftest import API, connect, last_email_token, new_http, register

from app.ai import transcription
from app.api.routes import voice as voice_routes
from app.services import storage

AUDIO = ("note.webm", b"\x1aE\xdf\xa3fake-webm-bytes", "audio/webm")


def test_failed_transcription_keeps_audio_then_retry_save_deletes_it(asha, monkeypatch):
    r = asha.post("/voice", files={"file": AUDIO}, data={"language": "hi"})
    assert r.status_code == 201
    rec = r.json()
    assert rec["status"] == "failed" and rec["audio_available"] is True
    key = _storage_key(rec["id"])
    assert storage.exists(key)

    monkeypatch.setattr(voice_routes, "transcribe", lambda audio, mime, lang: "आज मैं ठीक हूँ")
    rec = asha.post(f"/voice/{rec['id']}/retry").json()
    assert rec["status"] == "transcribed" and rec["transcript"] == "आज मैं ठीक हूँ"
    assert storage.exists(key)  # still kept until the transcript is saved

    rec = asha.post(f"/voice/{rec['id']}/save", {"transcript": "आज मैं ठीक हूँ (edited)"}).json()
    assert rec["status"] == "saved" and rec["audio_available"] is False
    assert not storage.exists(key)
    entry = asha.get(f"/journals/{rec['journal_entry_id']}").json()
    assert entry["kind"] == "voice_transcript" and entry["is_shared"] is False and entry["from_voice"] is True


def test_save_failure_does_not_delete_audio(asha, monkeypatch):
    monkeypatch.setattr(voice_routes, "transcribe", lambda *a: "hello")
    rec = asha.post("/voice", files={"file": AUDIO}).json()
    key = _storage_key(rec["id"])
    # An invalid save (empty transcript) must not remove the recording.
    assert asha.post(f"/voice/{rec['id']}/save", {"transcript": ""}).status_code == 422
    assert storage.exists(key)
    assert asha.delete(f"/voice/{rec['id']}").status_code == 204
    assert not storage.exists(key)


def test_voice_validation(asha):
    r = asha.post("/voice", files={"file": ("x.txt", b"hello", "text/plain")})
    assert r.json()["detail"]["code"] == "unsupported_audio"


def test_transcription_disabled_message():
    import pytest

    with pytest.raises(transcription.TranscriptionUnavailable):
        transcription.transcribe(b"x", "audio/webm", "en")


def _storage_key(recording_id):
    import uuid

    from app.db.session import SessionLocal
    from app.models import VoiceRecording

    with SessionLocal() as s:
        return s.get(VoiceRecording, uuid.UUID(recording_id)).storage_key


# ------------------------------------------------------------------ exports


def test_client_export_all_formats_and_audit(asha):
    from conftest import make_admin

    asha.post("/journals", {"body": "मेरी डायरी — my diary", "title": "Entry"})
    asha.post("/moods", {"mood": "good", "emotions": ["calm"]})
    asha.reauth()
    for fmt, magic in (("pdf", b"%PDF"), ("docx", b"PK"), ("csv", b"\xef\xbb\xbf")):
        r = asha.get(f"/exports/me?format={fmt}")
        assert r.status_code == 200 and r.content.startswith(magic), fmt
        assert "attachment" in r.headers["content-disposition"]
    csv_text = asha.get("/exports/me?format=csv").content.decode("utf-8-sig")
    assert "मेरी डायरी" in csv_text and "calm" in csv_text
    admin = make_admin()
    logs = admin.get("/admin/audit-logs?action=export.client").json()
    assert len(logs) == 4 and logs[0]["subject_user_id"] == asha.id


def test_therapist_export_contains_only_authorised_records(connected):
    asha, therapist = connected
    asha.post("/journals", {"body": "SHARED-ENTRY", "visibility": "shared"})
    asha.post("/journals", {"body": "PRIVATE-ENTRY"})
    therapist.reauth()
    text = therapist.get(f"/therapist/clients/{asha.id}/export?format=csv").content.decode("utf-8-sig")
    assert "SHARED-ENTRY" in text and "PRIVATE-ENTRY" not in text


# ------------------------------------------------------------------ guardian


def test_guardian_flow_and_boundaries(therapist):
    teen = register("client", "teen@example.com", dob=date.today() - timedelta(days=16 * 366))
    assert teen.get("/me").json()["client_profile"]["is_minor"] is True
    connect(teen, therapist)
    teen.post("/journals", {"body": "TEEN-PRIVATE-JOURNAL", "visibility": "shared"})
    therapist.post(f"/therapist/clients/{teen.id}/sessions", {"session_at": "2099-01-01T10:00:00Z"})

    r = teen.post("/guardian-links", {"email": "parent@example.com", "relationship_label": "mother"})
    assert r.status_code == 201
    token = last_email_token("parent@example.com", "guardian/accept")
    # Registration requires the token and matching email.
    http = new_http()
    bad = http.post(
        API + "/auth/register",
        json={
            "role": "guardian",
            "full_name": "P",
            "email": "x@example.com",
            "password": "Guardian-Pass-2026",
            "accept_terms": True,
            "guardian_invite_token": token,
        },
    )
    assert bad.status_code == 400
    guardian = register("guardian", "parent@example.com", guardian_invite_token=token, verify=False)
    views = guardian.get("/guardian/clients").json()
    assert len(views) == 1
    view = views[0]
    assert view["therapist_name"] == "Dr Meera" and len(view["upcoming_sessions"]) == 1
    assert "journals" in view["cannot_see"]
    assert "TEEN-PRIVATE-JOURNAL" not in str(views)
    # Guardians have no route to clinical or client content.
    for path in ("/journals", "/moods", "/ai/conversations", f"/therapist/clients/{teen.id}/journals"):
        assert guardian.get(path).status_code == 403, path
    # Transparency: the teen sees exactly the guardian view.
    preview = teen.get("/guardian-links/preview").json()
    assert preview == view
    link_id = teen.get("/guardian-links").json()[0]["id"]
    teen.delete(f"/guardian-links/{link_id}")
    assert guardian.get("/guardian/clients").json() == []


def test_adults_cannot_add_guardians(asha):
    r = asha.post("/guardian-links", {"email": "parent@example.com"})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "not_minor"


# ------------------------------------------------------------------ clinics


def test_clinic_admin_manages_roster_without_clinical_access(connected):
    asha, therapist = connected
    admin = register("clinic_admin", "clinic@example.com")
    clinic = admin.post("/clinics", {"name": "Sukoon Clinic", "city": "Pune"}).json()
    detail = admin.post(f"/clinics/{clinic['id']}/invitations", {"email": "meera@example.com"}).json()
    invite = [m for m in detail["members"] if m["role"] == "therapist"][0]
    assert invite["status"] == "invited" and invite["name"] is None
    membership = therapist.get("/therapist/clinics").json()[0]
    therapist.post(f"/therapist/clinics/{membership['membership_id']}/accept")
    detail = admin.get(f"/clinics/{clinic['id']}").json()
    assert detail["therapist_count"] == 1 and detail["active_client_count"] == 1
    for path in (f"/therapist/clients/{asha.id}/journals", "/therapist/clients", "/journals"):
        assert admin.get(path).status_code == 403
    # Another clinic admin can't see this clinic.
    other = register("clinic_admin", "other-clinic@example.com")
    assert other.get(f"/clinics/{clinic['id']}").status_code == 404


# ------------------------------------------------------------------ notifications & jobs


def test_notification_preferences_and_reminders(connected, db):
    from app.services.jobs import run_all

    asha, therapist = connected
    prefs = {p["kind"]: p for p in asha.get("/me/notification-preferences").json()}
    assert prefs["journal_reminder"]["enabled"] is False  # opt-in
    asha.put(
        "/me/notification-preferences",
        [{"kind": "journal_reminder", "enabled": True}, {"kind": "checkin_reminder", "enabled": True}],
    )
    from datetime import UTC, datetime

    soon = (datetime.now(UTC) + timedelta(hours=3)).isoformat()
    therapist.post(f"/therapist/clients/{asha.id}/sessions", {"session_at": soon})
    asha.post("/moods", {"mood": "okay"})  # already checked in today
    first = run_all(db)
    assert first["session_reminders"] == 1
    assert first["daily_reminders"] == 1  # journal reminder only
    second = run_all(db)
    assert second["session_reminders"] == 0 and second["daily_reminders"] == 0
    kinds = [n["kind"] for n in asha.get("/notifications").json()["items"]]
    assert "session_reminder" in kinds and "journal_reminder" in kinds and "checkin_reminder" not in kinds
    assert asha.post("/notifications/read-all").status_code == 204
    assert asha.get("/notifications").json()["unread"] == 0


def test_mandatory_notifications_cannot_be_disabled(therapist):
    therapist.put("/me/notification-preferences", [{"kind": "safety", "enabled": False}])
    prefs = {p["kind"]: p for p in therapist.get("/me/notification-preferences").json()}
    assert prefs["safety"]["enabled"] is True and prefs["safety"]["mandatory"] is True


# ------------------------------------------------------------------ support


def test_support_discourages_clinical_details(asha, client):
    body = {"category": "technical", "subject": "App issue", "message": "My medication list won't load"}
    r = asha.post("/support", body)
    assert r.status_code == 400 and r.json()["detail"]["code"] == "sensitive_content"
    r = asha.post("/support", {**body, "acknowledge_sensitive": True})
    assert r.status_code == 201
    r = client.post(
        API + "/support", json={"category": "account", "subject": "Login", "message": "I cannot log in to my account."}
    )
    assert r.status_code == 400  # anonymous needs an email
    r = client.post(
        API + "/support",
        json={
            "category": "account",
            "subject": "Login",
            "contact_email": "a@b.com",
            "message": "I cannot log in to my account.",
        },
    )
    assert r.status_code == 201
    t = register("therapist", "t@example.com")
    t.post("/support", {"category": "verification", "subject": "Docs", "message": "How long does review take?"})
    from conftest import make_admin

    admin = make_admin()
    assert len(admin.get("/admin/support?queue=therapists").json()) == 1
    assert len(admin.get("/admin/support?queue=clients").json()) == 1
    assert len(admin.get("/admin/support?queue=public").json()) == 1


# ------------------------------------------------------------------ timeline & insights


def test_timeline_and_insights(connected):
    asha, therapist = connected
    asha.post("/journals", {"body": "Walked by the river, felt calmer about exams", "visibility": "shared"})
    asha.post("/journals", {"body": "Exams again, but the river walk helped", "kind": "milestone"})
    asha.post("/moods", {"mood": "good", "emotions": ["calm", "hopeful"]})
    asha.post("/moods", {"mood": "anxious", "emotions": ["calm"]})
    therapist.post(f"/therapist/clients/{asha.id}/sessions", {"session_at": "2099-01-01T10:00:00Z"})
    items = asha.get("/timeline?days=3650").json()
    types = {i["type"] for i in items}
    assert {"journal", "milestone", "mood_checkin", "session"} <= types
    assert any(i["shared"] for i in items if i["type"] == "journal")
    data = asha.get("/insights").json()
    assert data["checkins"] == 2 and data["mood_distribution"] == {"good": 1, "anxious": 1}
    assert data["themes_enabled"] is False and data["themes"] == []  # opt-in
    asha.patch("/me/client/settings", {"insights_use_journals": True})
    data = asha.get("/insights").json()
    assert {"river", "exams"} <= {t["word"] for t in data["themes"]}


# ------------------------------------------------------------------ deletion


def test_account_deletion_erases_client_data_but_keeps_clinical_records(connected, client):
    asha, therapist = connected
    asha.post("/journals", {"body": "to be erased", "visibility": "shared"})
    cid = asha.post("/ai/conversations", {}).json()["id"]
    asha.post(f"/ai/conversations/{cid}/messages", {"content": "hello"})
    s = therapist.post(f"/therapist/clients/{asha.id}/sessions", {"session_at": "2020-01-01T10:00:00Z"}).json()
    therapist.put(f"/therapist/sessions/{s['id']}/note", {"notes": "Retained note", "approve": True})
    assert asha.delete("/me").status_code == 403  # re-auth first
    asha.reauth()
    assert asha.delete("/me").status_code == 200
    assert asha.get("/me").status_code == 401
    r = client.post(API + "/auth/login", json={"email": "asha@example.com", "password": asha.password})
    assert r.status_code == 401

    from app.db.session import SessionLocal
    from app.models import AIConversation, JournalEntry

    with SessionLocal() as s_:
        assert s_.query(JournalEntry).count() == 0
        assert s_.query(AIConversation).count() == 0
    sessions = therapist.get(f"/therapist/clients/{asha.id}/sessions").json()
    assert sessions[0]["note"]["notes"] == "Retained note"
    assert therapist.get("/therapist/clients?scope=past").json()[0]["full_name"] == "Deleted user"


def test_onboarding_requires_privacy_and_safety_review(asha):
    r = asha.patch("/me/client/onboarding", {"complete": True})
    assert r.status_code == 400
    asha.patch("/me/client/onboarding", {"privacy_reviewed": True, "safety_info_acknowledged": True})
    me = asha.patch("/me/client/onboarding", {"complete": True, "preferred_name": "Ash"}).json()
    assert me["client_profile"]["onboarding_completed_at"] and me["client_profile"]["preferred_name"] == "Ash"


def test_encryption_at_rest(asha, db):
    from sqlalchemy import text

    asha.post("/journals", {"body": "PLAINTEXT-MUST-NOT-BE-STORED"})
    raw = db.execute(text("SELECT body FROM journal_entries")).scalar()
    assert "PLAINTEXT" not in raw and raw.startswith("gAAAA")
