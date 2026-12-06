"""Consent enforcement and client-record isolation (PRD 5.14, 8, 13.2, 13.4)."""

import uuid

from conftest import connect, connect_code, register


def _journal(actor, body="Today was hard at work.", **kw):
    r = actor.post("/journals", {"body": body, **kw})
    assert r.status_code == 201, r.text
    return r.json()


def test_everything_private_by_default(connected):
    asha, therapist = connected
    _journal(asha)
    asha.post("/moods", {"mood": "low"})
    assert therapist.get(f"/therapist/clients/{asha.id}/journals").json() == []
    assert therapist.get(f"/therapist/clients/{asha.id}/moods").json() == []
    detail = therapist.get(f"/therapist/clients/{asha.id}").json()
    assert detail["shared_journal_count"] == 0 and detail["shared_mood_count"] == 0


def test_entry_level_sharing_and_unsharing(connected):
    asha, therapist = connected
    e = _journal(asha, visibility="shared")
    assert e["is_shared"] is True
    rows = therapist.get(f"/therapist/clients/{asha.id}/journals").json()
    assert [r["id"] for r in rows] == [e["id"]]
    # The therapist was notified discreetly (no journal content in the text).
    notes = therapist.get("/notifications").json()["items"]
    assert any(n["kind"] == "new_shared_entry" for n in notes)
    assert all("hard at work" not in (n["title"] + n["body"]) for n in notes)
    # Revoking stops access from now on.
    asha.patch(f"/journals/{e['id']}", {"visibility": "private"})
    assert therapist.get(f"/therapist/clients/{asha.id}/journals").json() == []
    history = asha.get("/sharing/history").json()
    assert [h["action"] for h in history][:2] == ["unshared", "shared"]


def test_drafts_are_never_shared(connected):
    asha, therapist = connected
    _journal(asha, visibility="shared", is_draft=True)
    assert therapist.get(f"/therapist/clients/{asha.id}/journals").json() == []


def test_category_default_with_entry_override(connected):
    asha, therapist = connected
    old = _journal(asha, body="written before the change")
    r = asha.put("/sharing/defaults/journal", {"share_by_default": True, "apply_to_existing": False})
    assert r.status_code == 200
    # Existing entries keep their state (pinned private) unless the client chooses otherwise.
    pinned = asha.get(f"/journals/{old['id']}").json()
    assert pinned["is_shared"] is False and pinned["visibility"] == "private"
    new = _journal(asha, body="written after")
    override = _journal(asha, body="keep this one", visibility="private")
    reflection = _journal(asha, body="session reflection", kind="session_reflection")
    ids = {r["id"] for r in therapist.get(f"/therapist/clients/{asha.id}/journals").json()}
    assert ids == {new["id"]}
    assert override["id"] not in ids and reflection["id"] not in ids  # reflections private unless agreed


def test_category_default_apply_to_existing(connected):
    asha, therapist = connected
    old = _journal(asha)
    asha.put("/sharing/defaults/journal", {"share_by_default": True, "apply_to_existing": True})
    ids = {r["id"] for r in therapist.get(f"/therapist/clients/{asha.id}/journals").json()}
    assert old["id"] in ids


def test_revoke_all_requires_reauth_and_makes_everything_private(connected):
    asha, therapist = connected
    _journal(asha, visibility="shared")
    asha.post("/moods", {"mood": "okay", "visibility": "shared"})
    asha.put("/sharing/defaults/mood_checkin", {"share_by_default": True})
    assert asha.post("/sharing/revoke-all").status_code == 403
    asha.reauth()
    r = asha.post("/sharing/revoke-all")
    assert r.status_code == 200
    assert therapist.get(f"/therapist/clients/{asha.id}/journals").json() == []
    assert therapist.get(f"/therapist/clients/{asha.id}/moods").json() == []
    overview = asha.get("/sharing/overview").json()
    assert all(not c["share_by_default"] for c in overview["categories"])
    # New entries stay private too.
    asha.post("/moods", {"mood": "good"})
    assert therapist.get(f"/therapist/clients/{asha.id}/moods").json() == []


def test_shared_items_lists_exactly_what_therapist_sees(connected):
    asha, therapist = connected
    e = _journal(asha, visibility="shared", title="Shared one")
    _journal(asha, title="Private one")
    items = asha.get("/sharing/shared-items").json()
    assert [i["id"] for i in items] == [e["id"]]


# --------------------------------------------------------------- isolation / IDOR


def test_therapist_cannot_reach_another_therapists_client(connected, other_therapist):
    asha, therapist = connected
    e = _journal(asha, visibility="shared")
    s = therapist.post(f"/therapist/clients/{asha.id}/sessions", {"session_at": "2030-01-01T10:00:00Z"}).json()
    other_therapist.reauth()
    for path in (
        f"/therapist/clients/{asha.id}",
        f"/therapist/clients/{asha.id}/journals",
        f"/therapist/clients/{asha.id}/moods",
        f"/therapist/clients/{asha.id}/sessions",
        f"/therapist/clients/{asha.id}/insights",
        f"/therapist/clients/{asha.id}/export?format=csv",
    ):
        assert other_therapist.get(path).status_code == 404, path
    assert other_therapist.post(f"/therapist/clients/{asha.id}/insights/pre-session", {}).status_code == 404
    assert (
        other_therapist.post(
            f"/therapist/clients/{asha.id}/sessions", {"session_at": "2030-01-01T10:00:00Z"}
        ).status_code
        == 404
    )
    assert other_therapist.put(f"/therapist/sessions/{s['id']}/note", {"notes": "x"}).status_code == 404
    assert (
        other_therapist.post(
            f"/therapist/clients/{asha.id}/reviewed", {"resource_type": "journal_entry", "resource_id": e["id"]}
        ).status_code
        == 404
    )
    assert other_therapist.get("/therapist/clients").json() == []


def test_clients_cannot_read_each_others_records(asha):
    bob = register("client", "bob@example.com")
    e = _journal(asha)
    m = asha.post("/moods", {"mood": "low"}).json()
    assert bob.get(f"/journals/{e['id']}").status_code == 404
    assert bob.patch(f"/journals/{e['id']}", {"body": "x"}).status_code == 404
    assert bob.delete(f"/journals/{e['id']}").status_code == 404
    assert bob.patch(f"/moods/{m['id']}", {"context": "x"}).status_code == 404
    assert bob.get("/journals").json() == []


def test_role_boundaries(connected):
    asha, therapist = connected
    e = _journal(asha, visibility="shared")
    # Therapists can't use client endpoints to read journals.
    assert therapist.get(f"/journals/{e['id']}").status_code == 403
    assert therapist.get("/journals").status_code == 403
    # Clients can't use therapist endpoints.
    assert asha.get(f"/therapist/clients/{asha.id}/journals").status_code == 403
    assert asha.get("/admin/verifications").status_code == 403


def test_unverified_therapist_cannot_access_clinical_information(asha):
    t = register("therapist", "new@example.com")
    for path in ("/therapist/dashboard", "/therapist/clients", f"/therapist/clients/{asha.id}/journals"):
        r = t.get(path)
        assert r.status_code == 403 and r.json()["detail"]["code"] == "therapist_not_verified", path
    # Clients can't find or request unverified therapists.
    assert asha.get(f"/connections/lookup?code={connect_code(t.id)}").status_code == 404
    assert asha.post("/connections/request", {"connect_code": connect_code(t.id)}).status_code == 404


def test_verification_workflow():
    from conftest import make_admin

    admin = make_admin()
    t = register("therapist", "new@example.com")
    r = t.post("/therapist/profile/submit")
    assert r.status_code == 400 and r.json()["detail"]["code"] == "profile_incomplete"
    t.put(
        "/therapist/profile",
        {
            "professional_title": "Counselling Psychologist",
            "qualifications": "MA",
            "registration_body": "RCI",
            "registration_number": "A1",
        },
    )
    assert t.post("/therapist/profile/submit").json()["verification_status"] == "pending"
    # Credentials are locked while pending.
    assert t.put("/therapist/profile", {"registration_number": "B2"}).status_code == 400
    assert t.put("/therapist/profile", {"bio": "Hello"}).status_code == 200
    pending = admin.get("/admin/verifications").json()
    assert [p["user_id"] for p in pending] == [t.id]
    assert admin.post(f"/admin/verifications/{t.id}", {"decision": "reject"}).status_code == 400  # needs notes
    assert admin.post(f"/admin/verifications/{t.id}", {"decision": "approve"}).status_code == 200
    assert t.get("/therapist/dashboard").status_code == 200
    assert any(n["kind"] == "verification" for n in t.get("/notifications").json()["items"])


# --------------------------------------------------------------- connections


def test_one_primary_therapist(connected, other_therapist):
    asha, _ = connected
    r = asha.post("/connections/request", {"connect_code": connect_code(other_therapist.id)})
    assert r.status_code == 409


def test_connection_requires_verified_contact(therapist):
    c = register("client", "c@example.com", verify=False)
    r = c.post("/connections/request", {"connect_code": connect_code(therapist.id)})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "contact_unverified"


def test_therapist_invitation_flow(therapist):
    # Invitation to someone without an account is claimed when they verify that email.
    r = therapist.post("/therapist/connections/invite", {"email": "future@example.com"})
    assert r.status_code == 201
    assert r.json()["client_name"] is None
    future = register("client", "future@example.com")
    conns = future.get("/connections").json()
    assert len(conns) == 1 and conns[0]["awaiting"] == "client"
    r = future.post(f"/connections/{conns[0]['id']}/accept")
    assert r.status_code == 200 and r.json()["status"] == "active"
    assert [c["client_id"] for c in therapist.get("/therapist/clients").json()] == [future.id]


def test_pending_invite_does_not_reveal_existing_account(therapist, asha):
    r = therapist.post("/therapist/connections/invite", {"email": "asha@example.com"})
    assert r.status_code == 201
    body = r.json()
    assert body["client_name"] is None and body["client_id"] is None


def test_disconnection_flow(connected):
    asha, therapist = connected
    _journal(asha, visibility="shared")
    s = therapist.post(f"/therapist/clients/{asha.id}/sessions", {"session_at": "2020-01-01T10:00:00Z"}).json()
    therapist.put(f"/therapist/sessions/{s['id']}/note", {"notes": "Discussed sleep.", "approve": True})
    conn_id = asha.get("/connections").json()[0]["id"]
    r = asha.post(f"/connections/{conn_id}/disconnect", {"reason": "moving cities"})
    assert r.json()["status"] == "disconnect_requested"
    # Access to shared content stops immediately...
    assert therapist.get(f"/therapist/clients/{asha.id}/journals").status_code == 404
    # ...while the therapist's own clinical records remain readable (retention).
    sessions = therapist.get(f"/therapist/clients/{asha.id}/sessions").json()
    assert sessions[0]["note"]["notes"] == "Discussed sleep."
    # ...but are read-only.
    assert therapist.put(f"/therapist/sessions/{s['id']}/note", {"notes": "edit"}).status_code == 403
    r = therapist.post(f"/therapist/connections/{conn_id}/process-disconnect")
    assert r.json()["status"] == "ended"
    # Consent resets so it never carries over to a future therapist.
    assert asha.get("/sharing/shared-items").json() == []
    # The client can connect to someone new.
    t2 = register("therapist", "t2@example.com")
    from conftest import approve_therapist

    approve_therapist(t2.id)
    connect(asha, t2)
    assert t2.get(f"/therapist/clients/{asha.id}/journals").json() == []


def test_unanswered_disconnection_is_auto_processed(connected, db):
    from datetime import timedelta

    from app.core.security import utcnow
    from app.models import ClientAssignment
    from app.services.jobs import run_all

    asha, therapist = connected
    conn_id = asha.get("/connections").json()[0]["id"]
    asha.post(f"/connections/{conn_id}/disconnect", {})
    a = db.get(ClientAssignment, uuid.UUID(conn_id))
    a.disconnect_requested_at = utcnow() - timedelta(days=8)
    db.commit()
    assert run_all(db)["disconnections_processed"] == 1
    assert asha.get("/connections").json()[0]["status"] == "ended"
