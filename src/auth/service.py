"""Accounts: sign up, sign in, sessions, password reset, and the admin's user list.

Errors carry a short code (``AuthError.code``) that the browser maps to EN/AR copy.
The first account on a fresh desk becomes the administrator. Later sign-ups are
company accounts; the administrator assigns staff roles.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import threading
import time
import uuid

from .mailer import mail_mode, reset_email, send_mail
from .passwords import DUMMY_HASH, hash_password, verify_password
from .store import db

SESSION_IDLE_S = 8 * 60 * 60  # signed out after 8 hours without a request
SESSION_MAX_S = 7 * 24 * 60 * 60
REMEMBER_S = 30 * 24 * 60 * 60  # "keep me signed in"
TOUCH_EVERY_S = 60
MAX_FAILED = 5
LOCK_S = 15 * 60
CODE_TTL_S = 15 * 60
CODE_ATTEMPTS = 5
RESEND_GAP_S = 60

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class AuthError(ValueError):
    def __init__(self, code: str, status: int = 400):
        super().__init__(code)
        self.code = code
        self.status = status


def auth_enabled() -> bool:
    """PLATE_AUTH=off lets tests and scripted checks call the API without a session."""
    return (os.environ.get("PLATE_AUTH") or "on").strip().lower() not in ("off", "0", "false", "no")


# ---------------------------------------------------------------- helpers


def _now() -> float:
    return time.time()


def _iso(ts: float | None) -> str | None:
    if not ts:
        return None
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def normalize_email(raw) -> str:
    email = str(raw or "").strip().lower()
    if len(email) > 254 or not EMAIL_RE.match(email):
        raise AuthError("bad_email")
    return email


def check_password(pw) -> str:
    text = str(pw or "")
    if len(text) < 8 or len(text) > 128:
        raise AuthError("weak_password")
    if not re.search(r"[A-Za-z؀-ۿ]", text) or not re.search(r"\d", text):
        raise AuthError("weak_password")
    return text


def _clean_name(raw, *, field: str, lo: int, hi: int) -> str:
    text = " ".join(str(raw or "").split())
    if len(text) < lo or len(text) > hi:
        raise AuthError(f"bad_{field}")
    return text


def public_user(row, act_role: str | None = None) -> dict:
    """``role`` is the one the desk obeys. It differs from ``account_role`` only while an admin views as another role."""
    return {
        "id": row["id"],
        "email": row["email"],
        "name": row["name"],
        "org": row["org"] or "",
        "role": act_role or row["role"],
        "account_role": row["role"],
        "active": bool(row["active"]),
        "created_at": _iso(row["created_at"]),
        "last_login": _iso(row["last_login"]),
    }


def role_options() -> list[dict]:
    """Roles an administrator can hand out. Each committee member gets their own seat."""
    from src.mulkiya.settings import load_settings, reviewer_ids

    cfg = load_settings()
    names = cfg.get("reviewer_names") or []
    out = [{"id": "company", "seat": None}, {"id": "evaluator", "seat": None}]
    for i, rid in enumerate(reviewer_ids(cfg)):
        out.append({"id": rid, "seat": i + 1, "name": names[i] if i < len(names) else ""})
    out.append({"id": "dg", "seat": None})
    out.append({"id": "admin", "seat": None})
    return out


def _valid_roles() -> set[str]:
    return {r["id"] for r in role_options()}


# ---------------------------------------------------------------- accounts


def has_users() -> bool:
    with db() as conn:
        return conn.execute("SELECT 1 FROM users LIMIT 1").fetchone() is not None


def status() -> dict:
    return {"has_users": has_users(), "mail": mail_mode(), "enabled": auth_enabled()}


def signup(*, name, email, password, org="") -> dict:
    clean_name = _clean_name(name, field="name", lo=2, hi=80)
    clean_org = " ".join(str(org or "").split())[:120]
    addr = normalize_email(email)
    pw = check_password(password)
    pw_hash = hash_password(pw)
    with db() as conn:
        if conn.execute("SELECT 1 FROM users WHERE email = ?", (addr,)).fetchone():
            raise AuthError("email_taken", 409)
        first = conn.execute("SELECT 1 FROM users LIMIT 1").fetchone() is None
        uid = "u-" + uuid.uuid4().hex[:12]
        conn.execute(
            "INSERT INTO users (id, email, name, org, role, pw_hash, active, created_at) VALUES (?,?,?,?,?,?,1,?)",
            (uid, addr, clean_name, clean_org, "admin" if first else "company", pw_hash, _now()),
        )
        row = conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
    return public_user(row)


def _open_session(conn, user_id: str, *, remember: bool) -> tuple[str, int | None]:
    token = secrets.token_urlsafe(32)
    now = _now()
    idle = REMEMBER_S if remember else SESSION_IDLE_S
    life = REMEMBER_S if remember else SESSION_MAX_S
    conn.execute(
        "INSERT INTO sessions (token_hash, user_id, created_at, last_seen, idle_s, expires_at) VALUES (?,?,?,?,?,?)",
        (_sha(token), user_id, now, now, idle, now + life),
    )
    conn.execute("DELETE FROM sessions WHERE expires_at < ? OR last_seen + idle_s < ?", (now, now))
    return token, (REMEMBER_S if remember else None)


def login(*, email, password, remember: bool = False) -> tuple[str, int | None, dict]:
    """Returns (token, cookie max-age or None for a browser-session cookie, user)."""
    try:
        addr = normalize_email(email)
    except AuthError:
        raise AuthError("bad_credentials", 401) from None
    pw = str(password or "")
    now = _now()
    with db() as conn:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (addr,)).fetchone()
        if row is None:
            verify_password(pw, DUMMY_HASH)
            raise AuthError("bad_credentials", 401)
        if row["locked_until"] and row["locked_until"] > now:
            raise AuthError("locked", 429)
        if not verify_password(pw, row["pw_hash"]):
            failed = int(row["failed"] or 0) + 1
            if failed >= MAX_FAILED:
                conn.execute("UPDATE users SET failed = 0, locked_until = ? WHERE id = ?", (now + LOCK_S, row["id"]))
                conn.commit()
                raise AuthError("locked", 429)
            conn.execute("UPDATE users SET failed = ? WHERE id = ?", (failed, row["id"]))
            conn.commit()
            raise AuthError("bad_credentials", 401)
        if not row["active"]:
            raise AuthError("disabled", 403)
        conn.execute("UPDATE users SET failed = 0, locked_until = NULL, last_login = ? WHERE id = ?", (now, row["id"]))
        token, max_age = _open_session(conn, row["id"], remember=bool(remember))
        row = conn.execute("SELECT * FROM users WHERE id = ?", (row["id"],)).fetchone()
    return token, max_age, public_user(row)


def session_user(token: str | None) -> dict | None:
    """The signed-in user for a cookie token, or None. Slides the idle window."""
    if not token:
        return None
    key = _sha(token)
    now = _now()
    with db() as conn:
        sess = conn.execute("SELECT * FROM sessions WHERE token_hash = ?", (key,)).fetchone()
        if sess is None:
            return None
        if sess["expires_at"] < now or sess["last_seen"] + sess["idle_s"] < now:
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (key,))
            return None
        row = conn.execute("SELECT * FROM users WHERE id = ?", (sess["user_id"],)).fetchone()
        if row is None or not row["active"]:
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (key,))
            return None
        if now - sess["last_seen"] > TOUCH_EVERY_S:
            conn.execute("UPDATE sessions SET last_seen = ? WHERE token_hash = ?", (now, key))
    return public_user(row, _acting_role(row, sess["act_role"]))


def _acting_role(row, act_role: str | None) -> str | None:
    """Only an administrator's session can act as another role, and only as one that still exists."""
    if not act_role or row["role"] != "admin" or act_role == "admin":
        return None
    return act_role if act_role in _valid_roles() else None


def view_as(token: str | None, role: str) -> dict:
    """An administrator sees and uses the desk as another role, in this session only.

    The account stays an administrator, so going back (role "admin") always works.
    """
    if role not in _valid_roles():
        raise AuthError("bad_role")
    user = session_user(token)
    if user is None:
        raise AuthError("auth_required", 401)
    if user["account_role"] != "admin":
        raise AuthError("admin_only", 403)
    with db() as conn:
        conn.execute(
            "UPDATE sessions SET act_role = ? WHERE token_hash = ?",
            (None if role == "admin" else role, _sha(token)),
        )
    return session_user(token)


def logout(token: str | None) -> None:
    if not token:
        return
    with db() as conn:
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_sha(token),))


def change_password(*, user_id: str, token: str | None, current, new) -> None:
    pw = check_password(new)
    with db() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if row is None:
            raise AuthError("auth_required", 401)
        if not verify_password(str(current or ""), row["pw_hash"]):
            raise AuthError("wrong_password", 400)
        if verify_password(pw, row["pw_hash"]):
            raise AuthError("same_password", 400)
        conn.execute("UPDATE users SET pw_hash = ? WHERE id = ?", (hash_password(pw), user_id))
        keep = _sha(token) if token else ""
        conn.execute("DELETE FROM sessions WHERE user_id = ? AND token_hash != ?", (user_id, keep))


# ---------------------------------------------------------------- password reset


def _code_hash(user_id: str, code: str) -> str:
    return _sha(f"{user_id}:{code}")


# Codes are mailed on a worker thread, so a known address answers as fast as an unknown one
# and a slow mail server does not hold up the page. Tests set this to False.
MAIL_IN_BACKGROUND = True


def _dispatch(to: str, subject: str, text: str, html: str) -> None:
    if MAIL_IN_BACKGROUND:
        threading.Thread(target=send_mail, args=(to, subject, text, html), daemon=True).start()
    else:
        send_mail(to, subject, text, html)


def request_reset(*, email, lang: str = "en") -> dict:
    """Always answers the same way so the form cannot tell which emails have accounts."""
    out = {"ok": True, "mail": mail_mode()}
    addr = normalize_email(email)
    now = _now()
    with db() as conn:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (addr,)).fetchone()
        if row is None or not row["active"]:
            return out
        prev = conn.execute("SELECT * FROM resets WHERE user_id = ?", (row["id"],)).fetchone()
        if prev is not None and now - prev["sent_at"] < RESEND_GAP_S and prev["expires_at"] > now:
            return out
        code = f"{secrets.randbelow(10**6):06d}"
        conn.execute(
            "INSERT OR REPLACE INTO resets (user_id, code_hash, sent_at, expires_at, attempts) VALUES (?,?,?,?,0)",
            (row["id"], _code_hash(row["id"], code), now, now + CODE_TTL_S),
        )
        name = row["name"]
    subject, text, html = reset_email(name, code, CODE_TTL_S // 60, "ar" if lang == "ar" else "en")
    _dispatch(addr, subject, text, html)
    return out


def reset_password(*, email, code, password) -> tuple[str, int | None, dict]:
    pw = check_password(password)
    digits = "".join(ch for ch in str(code or "") if ch.isdigit())
    try:
        addr = normalize_email(email)
    except AuthError:
        raise AuthError("code_invalid") from None
    now = _now()
    with db() as conn:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (addr,)).fetchone()
        if row is None or not row["active"]:
            raise AuthError("code_invalid")
        pending = conn.execute("SELECT * FROM resets WHERE user_id = ?", (row["id"],)).fetchone()
        if pending is None or pending["expires_at"] < now or pending["attempts"] >= CODE_ATTEMPTS:
            conn.execute("DELETE FROM resets WHERE user_id = ?", (row["id"],))
            conn.commit()
            raise AuthError("code_expired")
        if len(digits) != 6 or not hmac.compare_digest(pending["code_hash"], _code_hash(row["id"], digits)):
            conn.execute("UPDATE resets SET attempts = attempts + 1 WHERE user_id = ?", (row["id"],))
            conn.commit()
            raise AuthError("code_invalid")
        conn.execute(
            "UPDATE users SET pw_hash = ?, failed = 0, locked_until = NULL, last_login = ? WHERE id = ?",
            (hash_password(pw), now, row["id"]),
        )
        conn.execute("DELETE FROM resets WHERE user_id = ?", (row["id"],))
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (row["id"],))
        token, max_age = _open_session(conn, row["id"], remember=False)
        row = conn.execute("SELECT * FROM users WHERE id = ?", (row["id"],)).fetchone()
    return token, max_age, public_user(row)


# ---------------------------------------------------------------- administrator


def list_users() -> list[dict]:
    with db() as conn:
        rows = conn.execute("SELECT * FROM users ORDER BY created_at").fetchall()
    return [public_user(r) for r in rows]


def update_user(user_id: str, *, role: str | None = None, active: bool | None = None, actor_id: str | None = None) -> dict:
    if role is not None and role not in _valid_roles():
        raise AuthError("bad_role")
    with db() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if row is None:
            raise AuthError("no_user", 404)
        new_role = role if role is not None else row["role"]
        new_active = bool(row["active"]) if active is None else bool(active)
        losing_admin = row["role"] == "admin" and row["active"] and (new_role != "admin" or not new_active)
        if losing_admin:
            admins = conn.execute("SELECT COUNT(*) FROM users WHERE role = 'admin' AND active = 1").fetchone()[0]
            if admins <= 1:
                raise AuthError("last_admin", 409)
        if actor_id and user_id == actor_id and not new_active:
            raise AuthError("self_disable", 409)
        if actor_id and user_id == actor_id and new_role != row["role"]:
            raise AuthError("self_role", 409)  # they could not undo it; "view as" is the way to try a role
        conn.execute("UPDATE users SET role = ?, active = ? WHERE id = ?", (new_role, int(new_active), user_id))
        if not new_active:
            conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return public_user(row)


def set_password_by_email(email, password) -> dict:
    """Operator command for a desk without email. Signs the user out everywhere."""
    addr = normalize_email(email)
    pw = check_password(password)
    with db() as conn:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (addr,)).fetchone()
        if row is None:
            raise AuthError("no_user", 404)
        conn.execute(
            "UPDATE users SET pw_hash = ?, failed = 0, locked_until = NULL WHERE id = ?",
            (hash_password(pw), row["id"]),
        )
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (row["id"],))
        row = conn.execute("SELECT * FROM users WHERE id = ?", (row["id"],)).fetchone()
    return public_user(row)


def set_role_by_email(email, role: str) -> dict:
    addr = normalize_email(email)
    with db() as conn:
        row = conn.execute("SELECT id FROM users WHERE email = ?", (addr,)).fetchone()
    if row is None:
        raise AuthError("no_user", 404)
    return update_user(row["id"], role=role)
