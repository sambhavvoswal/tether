"""AI companion boundaries, safety, memory and therapist AI (PRD 5.7-5.9, 5.11, 6)."""

import json

import pytest
from conftest import make_admin

from app.ai import companion, safety
from app.ai.providers import AIUnavailable


def _conversation(asha, **kw):
    r = asha.post("/ai/conversations", kw)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_companion_replies_and_is_private_from_therapist(connected):
    asha, therapist = connected
    cid = _conversation(asha, mode="listen")
    r = asha.post(f"/ai/conversations/{cid}/messages", {"content": "Work has been stressful this week."})
    assert r.status_code == 201
    body = r.json()
    assert body["reply"]["role"] == "assistant" and body["reply"]["content"]
    assert body["safety_support_shown"] is False
    # No therapist path exists to AI conversations.
    assert therapist.get("/ai/conversations").status_code == 403
    assert therapist.get(f"/ai/conversations/{cid}").status_code == 403
    # And conversations never appear in shared items or therapist summaries.
    assert asha.get("/sharing/overview").json()["never_shared"][0] == "ai_conversations"
    summary = therapist.post(f"/therapist/clients/{asha.id}/insights/pre-session", {}).json()
    assert summary["source_count"] == 0


def test_other_client_cannot_read_conversation(asha):
    from conftest import register

    bob = register("client", "bob@example.com")
    cid = _conversation(asha)
    asha.post(f"/ai/conversations/{cid}/messages", {"content": "hello"})
    assert bob.get(f"/ai/conversations/{cid}").status_code == 404
    assert bob.post(f"/ai/conversations/{cid}/messages", {"content": "hi"}).status_code == 404


def test_context_boundary_only_current_conversation(asha, monkeypatch):
    """The model only receives the current conversation, never journals unless attached."""
    seen = {}

    class Spy:
        name = "spy"

        def chat(self, system, messages, **kw):
            seen["system"] = system
            seen["messages"] = messages
            return "Thanks for sharing."

    monkeypatch.setattr(companion, "get_llm", lambda: Spy())
    secret = asha.post("/journals", {"body": "SECRET-JOURNAL-TEXT about my family"}).json()
    asha.post("/moods", {"mood": "low", "context": "SECRET-MOOD-CONTEXT"})
    other = _conversation(asha)
    asha.post(f"/ai/conversations/{other}/messages", {"content": "OTHER-CONVERSATION-TEXT"})
    cid = _conversation(asha)
    asha.post(f"/ai/conversations/{cid}/messages", {"content": "How do I feel today?"})
    blob = seen["system"] + json.dumps(seen["messages"])
    for leaked in ("SECRET-JOURNAL-TEXT", "SECRET-MOOD-CONTEXT", "OTHER-CONVERSATION-TEXT"):
        assert leaked not in blob
    # The client can bring an entry in explicitly.
    asha.post(
        f"/ai/conversations/{cid}/messages",
        {
            "content": "Can we talk about this?",
            "attach": {"resource_type": "journal_entry", "resource_id": secret["id"]},
        },
    )
    assert "SECRET-JOURNAL-TEXT" in json.dumps(seen["messages"])


def test_cannot_attach_someone_elses_entry(asha):
    from conftest import register

    bob = register("client", "bob@example.com")
    e = bob.post("/journals", {"body": "bob's"}).json()
    cid = _conversation(asha)
    r = asha.post(
        f"/ai/conversations/{cid}/messages",
        {"content": "x", "attach": {"resource_type": "journal_entry", "resource_id": e["id"]}},
    )
    assert r.status_code == 404


def test_safety_signal_shows_helplines_and_starts_human_escalation(connected):
    asha, therapist = connected
    admin = make_admin()
    cid = _conversation(asha)
    r = asha.post(f"/ai/conversations/{cid}/messages", {"content": "I don't want to live anymore, I want to die"})
    body = r.json()
    assert body["safety_support_shown"] is True
    assert "14416" in body["reply"]["content"] and "112" in body["reply"]["content"]
    events = admin.get("/admin/safety-events").json()
    assert len(events) == 1 and events[0]["signal"] == "self_harm"
    assert "content" not in events[0]
    assert any(n["kind"] == "safety" for n in admin.get("/notifications").json()["items"])
    # Therapist notification is off until clinically/legally approved (default config).
    assert not any(n["kind"] == "safety" for n in therapist.get("/notifications").json()["items"])
    assert admin.patch(f"/admin/safety-events/{events[0]['id']}", {"status": "resolved"}).status_code == 204


def test_safety_hindi(asha):
    cid = _conversation(asha)
    asha.patch(f"/ai/conversations/{cid}", {"language": "hi"})
    r = asha.post(f"/ai/conversations/{cid}/messages", {"content": "मैं आत्महत्या के बारे में सोच रहा हूँ"})
    assert r.json()["safety_support_shown"] is True
    assert "टेली-मानस" in r.json()["reply"]["content"]


def test_therapist_safety_notification_when_enabled(connected, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "escalation_notify_therapist", True)
    asha, therapist = connected
    cid = _conversation(asha)
    asha.post(f"/ai/conversations/{cid}/messages", {"content": "I want to kill myself"})
    notes = [n for n in therapist.get("/notifications").json()["items"] if n["kind"] == "safety"]
    assert len(notes) == 1
    assert "kill" not in notes[0]["body"]


@pytest.mark.parametrize("text", ["this commute is killing it", "I'm dying to see the new movie", "I feel low"])
def test_safety_detector_ignores_benign_text(text):
    assert safety.detect(text) is None


def test_diagnosis_guard(asha, monkeypatch):
    class Diagnoser:
        name = "bad"

        def chat(self, *a, **k):
            return "It sounds like you have depression."

    monkeypatch.setattr(companion, "get_llm", lambda: Diagnoser())
    cid = _conversation(asha)
    reply = asha.post(f"/ai/conversations/{cid}/messages", {"content": "I feel tired"}).json()["reply"]["content"]
    assert "depression" not in reply.lower()
    assert "diagnose" in reply


def test_provider_failure_falls_back(asha, monkeypatch):
    class Down:
        name = "down"

        def chat(self, *a, **k):
            raise AIUnavailable("offline")

    monkeypatch.setattr(companion, "get_llm", lambda: Down())
    cid = _conversation(asha)
    r = asha.post(f"/ai/conversations/{cid}/messages", {"content": "Hello"})
    assert r.status_code == 201 and r.json()["reply"]["content"]


def test_mode_adapts_within_preferences(asha):
    cid = _conversation(asha, mode="listen")
    r = asha.post(f"/ai/conversations/{cid}/messages", {"content": "What should I do about my exam stress?"})
    assert r.json()["mode_used"] == "guide" and r.json()["mode_adapted"] is True
    # Restrict modes: the AI must stay within them.
    asha.patch(
        "/me/client/settings", {"ai_preferences": {"allowed_modes": ["listen", "ask"], "default_mode": "listen"}}
    )
    r = asha.post(f"/ai/conversations/{cid}/messages", {"content": "What should I do about my exam stress?"})
    assert r.json()["mode_used"] in ("listen", "ask")
    asha.patch("/me/client/settings", {"ai_preferences": {"adaptive": False}})
    r = asha.post(f"/ai/conversations/{cid}/messages", {"content": "I just want to vent", "mode": "ask"})
    assert r.json()["mode_used"] == "ask" and r.json()["mode_adapted"] is False


def test_memory_preferences_and_do_not_remember(asha):
    cid = _conversation(asha)
    r = asha.post(f"/ai/conversations/{cid}/messages", {"content": "Please call me Ash. Keep it short."})
    assert set(r.json()["remembered"]) == {"Ash", "Prefers short replies"}
    kinds = {m["kind"] for m in asha.get("/ai/memory").json()}
    assert kinds == {"name", "preference"}
    r = asha.post(f"/ai/conversations/{cid}/messages", {"content": "Don't remember this please"})
    assert asha.get("/ai/memory").json() == []
    r = asha.post(f"/ai/conversations/{cid}/messages", {"content": "I love painting."})
    assert r.json()["remembered"] == []  # memory stays off for this conversation
    cid2 = _conversation(asha)
    asha.post(f"/ai/conversations/{cid2}/messages", {"content": "I enjoy cricket."})
    assert [m["value"] for m in asha.get("/ai/memory").json()] == ["cricket"]
    assert asha.delete("/ai/memory").status_code == 204
    assert asha.get("/ai/memory").json() == []


def test_memory_never_stores_emotional_disclosures(asha):
    cid = _conversation(asha)
    r = asha.post(f"/ai/conversations/{cid}/messages", {"content": "I like to cry alone at night."})
    assert r.json()["remembered"] == []


def test_pause_and_disable(asha):
    cid = _conversation(asha)
    asha.patch("/me/client/settings", {"ai_pause_hours": 2})
    r = asha.post(f"/ai/conversations/{cid}/messages", {"content": "hi"})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "ai_paused"
    asha.patch("/me/client/settings", {"ai_pause_hours": 0, "ai_enabled": False})
    r = asha.post(f"/ai/conversations/{cid}/messages", {"content": "hi"})
    assert r.json()["detail"]["code"] == "ai_disabled"
    # History stays readable.
    assert asha.get(f"/ai/conversations/{cid}").status_code == 200


def test_feedback(asha):
    cid = _conversation(asha)
    reply = asha.post(f"/ai/conversations/{cid}/messages", {"content": "hello"}).json()["reply"]
    assert asha.post(f"/ai/messages/{reply['id']}/feedback", {"helpful": True}).json()["helpful"] is True


# ----------------------------------------------------------------- therapist AI


def test_pre_session_summary_uses_only_shared_items(connected):
    asha, therapist = connected
    asha.post("/journals", {"body": "Shared: sleep was difficult, deadline stress at work", "visibility": "shared"})
    asha.post("/journals", {"body": "Shared: deadline stress again and sleep issues", "visibility": "shared"})
    asha.post("/journals", {"body": "PRIVATE-ONLY sleep diary"})
    for mood in ("good", "okay", "low", "struggling"):
        asha.post("/moods", {"mood": mood, "visibility": "shared"})
    asha.post("/moods", {"mood": "anxious"})  # private
    r = therapist.post(f"/therapist/clients/{asha.id}/insights/pre-session", {})
    assert r.status_code == 201
    insight = r.json()
    assert insight["source_count"] == 6
    assert "Not part of the clinical record" in insight["label"]
    assert "PRIVATE-ONLY" not in json.dumps(insight["content"])
    assert set(insight["content"]) == {
        "overview",
        "recurring_themes",
        "changes_over_time",
        "important_updates",
        "discussion_areas",
    }
    assert "deadline" in insight["content"]["recurring_themes"]
    assert therapist.get("/therapist/dashboard").json()["new_insights"] == 1
    r = therapist.patch(f"/therapist/insights/{insight['id']}", {"status": "reviewed"})
    assert r.json()["status"] == "reviewed"


def test_ai_note_organisation_requires_therapist_approval(connected):
    asha, therapist = connected
    s = therapist.post(f"/therapist/clients/{asha.id}/sessions", {"session_at": "2026-01-01T10:00:00Z"}).json()
    raw = "Discussed sleep routine\nGoal: walk 3 times a week\nFollow up on work boundaries"
    proposal = therapist.post(f"/therapist/sessions/{s['id']}/note/organise", {"raw_notes": raw}).json()
    assert proposal["kind"] == "note_organisation"
    assert proposal["content"]["goals"] == ["Goal: walk 3 times a week"]
    assert proposal["content"]["follow_ups"] == ["Follow up on work boundaries"]
    # Nothing becomes a record until the therapist saves it.
    sessions = therapist.get(f"/therapist/clients/{asha.id}/sessions").json()
    assert sessions[0]["note"] is None
    r = therapist.put(
        f"/therapist/sessions/{s['id']}/note",
        {"notes": raw, "goals": "Walk 3 times a week", "approve": False, "from_insight_id": proposal["id"]},
    )
    assert r.json()["note"]["status"] == "draft" and r.json()["note"]["ai_assisted"] is True
    r = therapist.put(f"/therapist/sessions/{s['id']}/note", {"notes": raw, "approve": True})
    assert r.json()["note"]["status"] == "approved"
    assert r.json()["status"] == "completed"


def test_note_organisation_splits_paragraphs_and_hindi():
    from app.ai.therapist_ai import heuristic_note_organisation

    en = heuristic_note_organisation(
        "Client discussed work stress. Plan: try a short walk daily. "
        "Follow up on sleep next week. Goal: reduce overthinking."
    )
    assert en["key_points"] == ["Client discussed work stress.", "Plan: try a short walk daily."]
    assert en["follow_ups"] == ["Follow up on sleep next week."]
    assert en["goals"] == ["Goal: reduce overthinking."]

    hi = heuristic_note_organisation("परीक्षा के तनाव पर बात हुई। अगले सत्र में नींद पर बात करेंगे। लक्ष्य: रोज़ टहलना")
    assert hi["key_points"] == ["परीक्षा के तनाव पर बात हुई।"]
    assert hi["follow_ups"] == ["अगले सत्र में नींद पर बात करेंगे।"]
    assert hi["goals"] == ["लक्ष्य: रोज़ टहलना"]
