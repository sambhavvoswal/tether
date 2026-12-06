from datetime import date

from conftest import API, PASSWORD, Actor, last_email_token, last_sms_code, new_http, register

from app.core import totp


def test_register_verify_login_and_me(client):
    asha = register("client", "asha@example.com", verify=False)
    assert asha.get("/me").json()["email_verified"] is False
    token = last_email_token("asha@example.com")
    assert client.post(API + "/auth/verify-email", json={"token": token}).status_code == 200
    # Tokens are single-use.
    assert client.post(API + "/auth/verify-email", json={"token": token}).status_code == 400
    r = client.post(API + "/auth/login", json={"email": "ASHA@example.com", "password": PASSWORD})
    assert r.status_code == 200
    me = client.get(API + "/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"}).json()
    assert me["email_verified"] is True
    assert me["client_profile"]["ai_enabled"] is True
    assert me["client_profile"]["is_minor"] is False


def test_password_rules_and_duplicates(client):
    body = {
        "role": "client",
        "full_name": "A",
        "email": "a@example.com",
        "password": "short",
        "accept_terms": True,
        "date_of_birth": "1990-01-01",
    }
    r = client.post(API + "/auth/register", json=body)
    assert r.status_code == 400 and r.json()["detail"]["code"] == "weak_password"
    body["password"] = PASSWORD
    assert client.post(API + "/auth/register", json=body).status_code == 201
    assert client.post(API + "/auth/register", json=body).status_code == 409
    # Staff need longer passwords.
    staff = {**body, "role": "therapist", "email": "t@example.com", "password": "Abcdefgh123"}
    staff.pop("date_of_birth")
    assert client.post(API + "/auth/register", json=staff).json()["detail"]["code"] == "weak_password"


def test_minimum_age_and_terms(client):
    body = {
        "role": "client",
        "full_name": "Kid",
        "email": "kid@example.com",
        "password": PASSWORD,
        "accept_terms": True,
        "date_of_birth": date.today().replace(year=date.today().year - 10).isoformat(),
    }
    r = client.post(API + "/auth/register", json=body)
    assert r.status_code == 400 and r.json()["detail"]["code"] == "too_young"
    body["accept_terms"] = False
    body["date_of_birth"] = "1990-01-01"
    assert client.post(API + "/auth/register", json=body).status_code == 422


def test_platform_admin_cannot_self_register(client):
    r = client.post(
        API + "/auth/register",
        json={
            "role": "platform_admin",
            "full_name": "x",
            "email": "x@e.com",
            "password": PASSWORD + "xx",
            "accept_terms": True,
        },
    )
    assert r.status_code == 422


def test_wrong_password_and_lockout(client):
    register("client", "asha@example.com")
    for _ in range(5):
        r = client.post(API + "/auth/login", json={"email": "asha@example.com", "password": "wrong-password-1"})
        assert r.status_code == 401
    r = client.post(API + "/auth/login", json={"email": "asha@example.com", "password": PASSWORD})
    assert r.status_code == 423


def test_unknown_email_gives_same_error(client):
    r = client.post(API + "/auth/login", json={"email": "nobody@example.com", "password": PASSWORD})
    assert r.status_code == 401 and r.json()["detail"]["code"] == "invalid_credentials"


def test_refresh_rotates_and_logout_revokes():
    asha = register("client", "asha@example.com")
    old_cookie = asha.http.cookies.get("tether_refresh")
    r = asha.http.post(API + "/auth/refresh")
    assert r.status_code == 200
    assert asha.http.cookies.get("tether_refresh") != old_cookie
    asha.token = r.json()["access_token"]
    assert asha.post("/auth/logout").status_code == 200
    assert asha.get("/me").status_code == 401
    assert asha.http.post(API + "/auth/refresh").status_code == 401


def test_password_reset_revokes_sessions(client):
    asha = register("client", "asha@example.com")
    assert client.post(API + "/auth/password/forgot", json={"email": "asha@example.com"}).status_code == 202
    # Unknown emails get the same response.
    assert client.post(API + "/auth/password/forgot", json={"email": "no@example.com"}).status_code == 202
    token = last_email_token("asha@example.com", "reset-password")
    r = client.post(API + "/auth/password/reset", json={"token": token, "new_password": "New-Password-2026"})
    assert r.status_code == 200
    assert asha.get("/me").status_code == 401
    r = client.post(API + "/auth/login", json={"email": "asha@example.com", "password": "New-Password-2026"})
    assert r.status_code == 200


def test_phone_otp_registration_and_login(client):
    r = client.post(API + "/auth/otp/request", json={"phone": "98765 43210", "purpose": "register"})
    assert r.status_code == 202
    code = last_sms_code("+919876543210")
    body = {
        "role": "client",
        "full_name": "Ravi",
        "phone": "+91 98765 43210",
        "otp_code": "000000",
        "accept_terms": True,
        "date_of_birth": "1992-02-02",
    }
    if code == "000000":
        body["otp_code"] = "111111"
    assert client.post(API + "/auth/register", json=body).status_code == 400
    body["otp_code"] = code
    r = client.post(API + "/auth/register", json=body)
    assert r.status_code == 201, r.text
    assert r.json()["user"]["phone_verified"] is True

    client.post(API + "/auth/otp/request", json={"phone": "9876543210", "purpose": "login"})
    code = last_sms_code("+919876543210")
    r = client.post(API + "/auth/login/otp", json={"phone": "9876543210", "code": code})
    assert r.status_code == 200
    # OTPs are single-use.
    assert client.post(API + "/auth/login/otp", json={"phone": "9876543210", "code": code}).status_code == 400


def test_sensitive_actions_require_reauth():
    asha = register("client", "asha@example.com")
    r = asha.get("/exports/me?format=csv")
    assert r.status_code == 403 and r.json()["detail"]["code"] == "reauth_required"
    assert asha.post("/auth/reauth", {"password": "wrong-password"}).status_code == 401
    asha.reauth()
    assert asha.get("/exports/me?format=csv").status_code == 200


def test_totp_enrolment_and_login(client):
    t = register("therapist", "t@example.com")
    assert t.post("/auth/mfa/setup").status_code == 403  # needs re-auth
    t.reauth()
    secret = t.post("/auth/mfa/setup").json()["secret"]
    assert (
        t.post("/auth/mfa/enable", {"code": "000000" if totp.now_code(secret) != "000000" else "111111"}).status_code
        == 400
    )
    r = t.post("/auth/mfa/enable", {"code": totp.now_code(secret)})
    assert r.status_code == 200
    r = client.post(API + "/auth/login", json={"email": "t@example.com", "password": t.password})
    assert r.status_code == 401 and r.json()["detail"]["code"] == "mfa_code_required"
    r = client.post(
        API + "/auth/login", json={"email": "t@example.com", "password": t.password, "totp_code": totp.now_code(secret)}
    )
    assert r.status_code == 200


def test_staff_mfa_required_setting(monkeypatch):
    from app.core.config import settings

    t = register("therapist", "t@example.com")
    monkeypatch.setattr(settings, "staff_mfa_required", True)
    r = t.get("/therapist/profile")
    assert r.status_code == 403 and r.json()["detail"]["code"] == "mfa_required"
    # Clients are unaffected.
    assert register("client", "c@example.com").get("/journals").status_code == 200


def test_tampered_token_rejected():
    asha = register("client", "asha@example.com")
    forged = Actor(new_http(), {"access_token": asha.token[:-4] + "abcd", "user": asha.user}, None, None)
    assert forged.get("/me").status_code == 401
