"""Accounts: sign up, sign in, the gate in front of the desk, reset codes, and roles."""

from __future__ import annotations

import json
import re
import smtplib

import pytest

from src.auth import mailer, service, store

PW = "Plates2026"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app import app
    from src.mulkiya.store import reset_dir

    monkeypatch.setenv("PLATE_AUTH", "on")
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.setattr(service, "MAIL_IN_BACKGROUND", False)
    mailer._token_cache.clear()
    store.use_dir(tmp_path / "auth")
    reset_dir(tmp_path / "mulkiya")
    yield TestClient(app)
    store.use_dir(None)
    reset_dir(None)


def _signup(client, email, name="Test Person", org="", password=PW):
    return client.post("/api/auth/signup", json={"name": name, "email": email, "password": password, "org": org})


def _last_code(email: str) -> str:
    lines = store.outbox_path().read_text(encoding="utf-8").strip().splitlines()
    mine = [json.loads(line) for line in lines if json.loads(line)["to"] == email]
    return re.search(r"\b(\d{6})\b", mine[-1]["body"]).group(1)


def test_first_account_is_admin_and_later_ones_are_company(client):
    first = _signup(client, "Boss@Example.com", name="First Admin")
    assert first.status_code == 200
    assert first.json()["user"]["role"] == "admin"
    assert first.json()["user"]["email"] == "boss@example.com"
    client.cookies.clear()
    second = _signup(client, "co@example.com", org="Al Ain Motors")
    assert second.json()["user"]["role"] == "company"
    assert second.json()["user"]["org"] == "Al Ain Motors"


def test_signup_rejects_duplicates_weak_passwords_and_bad_email(client):
    assert _signup(client, "a@example.com").status_code == 200
    client.cookies.clear()
    dup = _signup(client, "A@example.com")
    assert dup.status_code == 409 and dup.json()["detail"] == "email_taken"
    assert _signup(client, "b@example.com", password="short1").json()["detail"] == "weak_password"
    assert _signup(client, "b@example.com", password="onlyletters").json()["detail"] == "weak_password"
    assert _signup(client, "not-an-email").json()["detail"] == "bad_email"
    assert _signup(client, "c@example.com", name="x").json()["detail"] == "bad_name"


def test_desk_and_api_need_a_session(client):
    page = client.get("/app", follow_redirects=False)
    assert page.status_code == 303 and page.headers["location"].startswith("/signin")
    assert client.get("/api/sold?limit=1").status_code == 401
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/meta").status_code == 200  # landing figures stay public
    assert client.get("/").status_code == 200
    assert client.get("/signin").status_code == 200

    _signup(client, "me@example.com", name="Mona Desk")
    page = client.get("/app")
    assert page.status_code == 200
    assert "window.__PLATE_USER__" in page.text and "Mona Desk" in page.text
    assert client.get("/api/auth/me").json()["user"]["email"] == "me@example.com"
    assert client.get("/signin", follow_redirects=False).status_code == 303


def test_login_logout_and_lockout(client):
    _signup(client, "lock@example.com")
    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").status_code == 401

    bad = client.post("/api/auth/login", json={"email": "lock@example.com", "password": "Wrong1234"})
    assert bad.status_code == 401 and bad.json()["detail"] == "bad_credentials"
    nobody = client.post("/api/auth/login", json={"email": "ghost@example.com", "password": PW})
    assert nobody.status_code == 401 and nobody.json()["detail"] == "bad_credentials"

    ok = client.post("/api/auth/login", json={"email": "LOCK@example.com", "password": PW, "remember": True})
    assert ok.status_code == 200
    assert "max-age" in ok.headers["set-cookie"].lower()
    assert "httponly" in ok.headers["set-cookie"].lower()
    client.post("/api/auth/logout")

    for _ in range(service.MAX_FAILED - 1):
        assert client.post("/api/auth/login", json={"email": "lock@example.com", "password": "Wrong1234"}).status_code == 401
    locked = client.post("/api/auth/login", json={"email": "lock@example.com", "password": "Wrong1234"})
    assert locked.status_code == 429 and locked.json()["detail"] == "locked"
    still = client.post("/api/auth/login", json={"email": "lock@example.com", "password": PW})
    assert still.status_code == 429


def test_forgot_and_reset_with_a_code(client):
    _signup(client, "reset@example.com", name="Rania")
    client.post("/api/auth/logout")

    # Unknown email answers the same way and sends nothing.
    assert client.post("/api/auth/forgot", json={"email": "ghost@example.com"}).json()["ok"] is True
    assert not store.outbox_path().exists()

    sent = client.post("/api/auth/forgot", json={"email": "reset@example.com", "lang": "en"})
    assert sent.json() == {"ok": True, "mail": "outbox"}
    code = _last_code("reset@example.com")

    wrong = "000000" if code != "000000" else "111111"
    bad = client.post("/api/auth/reset", json={"email": "reset@example.com", "code": wrong, "password": "NewPass2026"})
    assert bad.status_code == 400 and bad.json()["detail"] == "code_invalid"

    good = client.post("/api/auth/reset", json={"email": "reset@example.com", "code": code, "password": "NewPass2026"})
    assert good.status_code == 200
    assert client.get("/api/auth/me").json()["user"]["email"] == "reset@example.com"

    client.post("/api/auth/logout")
    assert client.post("/api/auth/login", json={"email": "reset@example.com", "password": PW}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "reset@example.com", "password": "NewPass2026"}).status_code == 200
    # The code worked once.
    again = client.post("/api/auth/reset", json={"email": "reset@example.com", "code": code, "password": "Other2026x"})
    assert again.json()["detail"] == "code_expired"


def test_reset_code_dies_after_too_many_guesses(client):
    _signup(client, "guess@example.com")
    client.post("/api/auth/logout")
    client.post("/api/auth/forgot", json={"email": "guess@example.com"})
    code = _last_code("guess@example.com")
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(service.CODE_ATTEMPTS):
        client.post("/api/auth/reset", json={"email": "guess@example.com", "code": wrong, "password": "NewPass2026"})
    late = client.post("/api/auth/reset", json={"email": "guess@example.com", "code": code, "password": "NewPass2026"})
    assert late.json()["detail"] == "code_expired"


def test_change_password_keeps_this_session_only(client):
    _signup(client, "pw@example.com")
    assert client.post("/api/auth/password", json={"current": "nope", "new": "Another2026"}).json()["detail"] == "wrong_password"
    assert client.post("/api/auth/password", json={"current": PW, "new": "Another2026"}).status_code == 200
    assert client.get("/api/auth/me").status_code == 200
    client.post("/api/auth/logout")
    assert client.post("/api/auth/login", json={"email": "pw@example.com", "password": "Another2026"}).status_code == 200


def test_admin_assigns_roles_and_the_role_drives_ownership(client):
    _signup(client, "admin@example.com", name="Admin")
    admin_cookie = client.cookies.get("plate_sid")
    client.cookies.clear()
    company = _signup(client, "eval@example.com", name="Eve").json()["user"]

    # A company account cannot claim another role through the old header.
    forged = client.put("/api/mulkiya/settings", json={"support_contact": "x"}, headers={"X-Mulkiya-Role": "admin"})
    assert forged.status_code == 403
    assert client.get("/api/mulkiya/meta").json()["role"] == "company"
    assert client.get("/api/auth/users").status_code == 403
    eve_cookie = client.cookies.get("plate_sid")

    client.cookies.clear()
    client.cookies.set("plate_sid", admin_cookie)
    listed = client.get("/api/auth/users").json()
    assert {u["email"] for u in listed["users"]} == {"admin@example.com", "eval@example.com"}
    assert "reviewer-1" in [r["id"] for r in listed["roles"]]
    assert client.patch(f"/api/auth/users/{company['id']}", json={"role": "boss"}).json()["detail"] == "bad_role"
    assert client.patch(f"/api/auth/users/{company['id']}", json={"role": "evaluator"}).json()["user"]["role"] == "evaluator"

    me = client.get("/api/auth/me").json()["user"]
    last = client.patch(f"/api/auth/users/{me['id']}", json={"role": "company"})
    assert last.status_code == 409 and last.json()["detail"] == "last_admin"

    client.cookies.clear()
    client.cookies.set("plate_sid", eve_cookie)
    assert client.get("/api/mulkiya/meta").json()["role"] == "evaluator"

    client.cookies.clear()
    client.cookies.set("plate_sid", admin_cookie)
    client.patch(f"/api/auth/users/{company['id']}", json={"active": False})
    client.cookies.clear()
    client.cookies.set("plate_sid", eve_cookie)
    assert client.get("/api/auth/me").status_code == 401
    off = client.post("/api/auth/login", json={"email": "eval@example.com", "password": PW})
    assert off.status_code == 403 and off.json()["detail"] == "disabled"


def test_expired_session_is_sent_back_to_sign_in(client, monkeypatch):
    _signup(client, "late@example.com")
    clock = [service._now()]
    monkeypatch.setattr(service, "_now", lambda: clock[0])
    clock[0] += service.SESSION_IDLE_S + 5
    res = client.get("/api/sold?limit=1")
    assert res.status_code == 401 and res.json()["detail"] == "session_expired"
    page = client.get("/app", follow_redirects=False)
    assert "expired=1" in page.headers["location"]


def test_password_hash_round_trip():
    from src.auth.passwords import hash_password, verify_password

    stored = hash_password("Secret123")
    assert stored.startswith("scrypt$")
    assert verify_password("Secret123", stored)
    assert not verify_password("secret123", stored)
    assert not verify_password("Secret123", "garbage")


# ---------------------------------------------------------------- outgoing mail

APP_PW = "abcdabcdabcdabcd"


class FakeSMTP:
    sent: list = []
    logins: list = []

    def __init__(self, host, port, timeout=None, context=None):
        self.host, self.port = host, port

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def ehlo(self):
        pass

    def starttls(self, context=None):
        self.tls = True

    def login(self, user, password):
        if password != APP_PW:
            raise smtplib.SMTPAuthenticationError(535, b"5.7.8 Username and Password not accepted")
        FakeSMTP.logins.append((self.host, self.port, user))

    def send_message(self, msg):
        FakeSMTP.sent.append(msg)


class FakeResponse:
    def __init__(self, status, payload=None):
        self.status_code = status
        self._payload = payload or {}
        self.content = b"x" if payload else b""
        self.text = str(payload)

    def json(self):
        return self._payload


@pytest.fixture()
def fake_smtp(monkeypatch):
    FakeSMTP.sent, FakeSMTP.logins = [], []
    monkeypatch.setattr(mailer.smtplib, "SMTP", FakeSMTP)
    return FakeSMTP


def _admin(client):
    _signup(client, "admin@example.com", name="Admin")


def test_mail_settings_are_admin_only_and_never_return_secrets(client):
    _admin(client)
    cfg = client.get("/api/auth/mail").json()
    assert cfg["mode"] == "outbox" and cfg["provider"] == "off"
    bad = client.put("/api/auth/mail", json={"provider": "gmail", "gmail": {"address": "desk@gmail.com", "app_password": "short"}})
    assert bad.status_code == 400 and bad.json()["detail"] == "need_app_password"
    ok = client.put(
        "/api/auth/mail",
        json={"provider": "gmail", "gmail": {"address": "desk@gmail.com", "app_password": "abcd abcd abcd abcd"}},
    ).json()
    assert ok["mode"] == "gmail" and ok["gmail"]["has_app_password"] is True
    assert "app_password" not in ok["gmail"]
    assert APP_PW not in json.dumps(client.get("/api/auth/mail").json())
    # A blank secret keeps the saved one.
    again = client.put("/api/auth/mail", json={"provider": "gmail", "gmail": {"address": "desk@gmail.com", "app_password": ""}})
    assert again.status_code == 200 and again.json()["gmail"]["has_app_password"] is True
    assert client.get("/api/auth/status").json()["mail"] == "gmail"

    client.cookies.clear()
    _signup(client, "co@example.com")
    assert client.get("/api/auth/mail").status_code == 403
    assert client.put("/api/auth/mail", json={"provider": "off"}).status_code == 403
    assert client.post("/api/auth/mail/test", json={"to": "x@example.com"}).status_code == 403


def test_reset_code_goes_out_through_gmail(client, fake_smtp):
    _admin(client)
    client.put("/api/auth/mail", json={"provider": "gmail", "gmail": {"address": "desk@gmail.com", "app_password": APP_PW}})
    client.post("/api/auth/logout")
    client.post("/api/auth/forgot", json={"email": "admin@example.com", "lang": "ar"})
    assert fake_smtp.logins == [("smtp.gmail.com", 587, "desk@gmail.com")]
    msg = fake_smtp.sent[-1]
    assert msg["To"] == "admin@example.com" and "desk@gmail.com" in msg["From"]
    html = msg.get_body(("html",)).get_content()
    text = msg.get_body(("plain",)).get_content()
    code = re.search(r"\b(\d{6})\b", text).group(1)
    assert f"{code[:3]} {code[3:]}" in html and 'dir="rtl"' in html
    assert not store.outbox_path().exists()
    res = client.post("/api/auth/reset", json={"email": "admin@example.com", "code": code, "password": "Brand2026new"})
    assert res.status_code == 200


def test_wrong_gmail_password_is_explained_and_kept_in_outbox(client, fake_smtp):
    _admin(client)
    client.put("/api/auth/mail", json={"provider": "gmail", "gmail": {"address": "desk@gmail.com", "app_password": "zzzzzzzzzzzzzzzz"}})
    test = client.post("/api/auth/mail/test", json={"to": "me@outlook.com"}).json()
    assert test["ok"] is False and "App Password" in test["error"]
    assert test["config"]["last"]["ok"] is False
    assert "me@outlook.com" in store.outbox_path().read_text(encoding="utf-8")


def test_microsoft_365_sends_through_graph(client, monkeypatch):
    calls = []

    def fake_post(url, **kw):
        calls.append((url, kw))
        if "oauth2/v2.0/token" in url:
            assert kw["data"]["grant_type"] == "client_credentials"
            return FakeResponse(200, {"access_token": "tok-123", "expires_in": 3600})
        return FakeResponse(202)

    monkeypatch.setattr(mailer.httpx, "post", fake_post)
    _admin(client)
    saved = client.put(
        "/api/auth/mail",
        json={
            "provider": "microsoft",
            "microsoft": {"tenant_id": "tid", "client_id": "cid", "client_secret": "sec", "sender": "no-reply@tatweermea.com"},
        },
    ).json()
    assert saved["mode"] == "microsoft" and saved["microsoft"]["has_client_secret"] is True
    out = client.post("/api/auth/mail/test", json={"to": "someone@gmail.com"}).json()
    assert out["ok"] is True and out["via"] == "microsoft"
    send_url, send_kw = calls[-1]
    assert send_url.endswith("/users/no-reply@tatweermea.com/sendMail")
    assert send_kw["headers"]["Authorization"] == "Bearer tok-123"
    assert send_kw["json"]["message"]["toRecipients"][0]["emailAddress"]["address"] == "someone@gmail.com"


def test_microsoft_permission_error_is_explained(client, monkeypatch):
    def fake_post(url, **kw):
        if "oauth2/v2.0/token" in url:
            return FakeResponse(200, {"access_token": "tok", "expires_in": 3600})
        return FakeResponse(403, {"error": {"code": "ErrorAccessDenied", "message": "Access is denied."}})

    monkeypatch.setattr(mailer.httpx, "post", fake_post)
    _admin(client)
    client.put(
        "/api/auth/mail",
        json={"provider": "microsoft", "microsoft": {"tenant_id": "t", "client_id": "c", "client_secret": "s", "sender": "a@b.com"}},
    )
    out = client.post("/api/auth/mail/test", json={"to": "x@example.com"}).json()
    assert out["ok"] is False and "Mail.Send" in out["error"]


def test_reset_email_escapes_the_name():
    _, _, html = mailer.reset_email("<b>Evil</b>", "123456", 15, "en")
    assert "<b>Evil</b>" not in html and "&lt;b&gt;Evil" in html
