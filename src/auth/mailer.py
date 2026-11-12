"""Send account email through Gmail, Microsoft 365 / Outlook, or any SMTP server.

The administrator picks the provider on the desk (Account → Email). The choice and
its credentials live in the accounts database (``settings`` table, key ``mail``).

- Gmail / Google Workspace: smtp.gmail.com:587 with a 16-character App Password.
  The account needs 2-Step Verification; the normal password is refused.
- Microsoft 365 / Outlook: Microsoft Graph ``sendMail`` with an app registration
  (tenant ID, client ID, client secret, sender mailbox) that has the Mail.Send
  application permission. Graph is used because Exchange Online is switching off
  password SMTP (disabled by default from December 2026).
- Other SMTP: any host, port, STARTTLS / SSL / none, optional login.

With nothing configured (or SMTP_HOST unset in the environment) messages go to
data/auth/outbox.jsonl and the server log. A failed send is also kept there, and
the error is shown to the administrator on the Email tab.
"""

from __future__ import annotations

import json
import logging
from html import escape
import os
import smtplib
import ssl
import time
from email.message import EmailMessage
from email.utils import formataddr

import httpx

from .store import get_setting, outbox_path, put_setting

log = logging.getLogger("uvicorn.error")

PROVIDERS = ("off", "gmail", "microsoft", "smtp")
SECRET_FIELDS = {"gmail": ("app_password",), "microsoft": ("client_secret",), "smtp": ("password",)}
GMAIL_HOST, GMAIL_PORT = "smtp.gmail.com", 587
GRAPH = "https://graph.microsoft.com/v1.0"
LOGIN = "https://login.microsoftonline.com"

_token_cache: dict[str, tuple[str, float]] = {}


class MailError(RuntimeError):
    pass


def _default() -> dict:
    return {
        "provider": "off",
        "from_name": "Plates",
        "gmail": {"address": "", "app_password": ""},
        "microsoft": {"tenant_id": "", "client_id": "", "client_secret": "", "sender": ""},
        "smtp": {"host": "", "port": 587, "security": "starttls", "username": "", "password": "", "from_address": ""},
        "last": None,
    }


def load_config() -> dict:
    cfg = _default()
    saved = get_setting("mail", None)
    if isinstance(saved, dict):
        for key, value in saved.items():
            if isinstance(value, dict) and isinstance(cfg.get(key), dict):
                cfg[key].update(value)
            else:
                cfg[key] = value
    if cfg.get("provider") not in PROVIDERS:
        cfg["provider"] = "off"
    return cfg


def _env_smtp() -> dict | None:
    host = (os.environ.get("SMTP_HOST") or "").strip()
    if not host:
        return None
    return {
        "host": host,
        "port": int(os.environ.get("SMTP_PORT") or 587),
        "security": "none" if (os.environ.get("SMTP_TLS") or "1").strip() in ("0", "false", "no") else "starttls",
        "username": (os.environ.get("SMTP_USER") or "").strip(),
        "password": os.environ.get("SMTP_PASSWORD") or "",
        "from_address": (os.environ.get("SMTP_FROM") or os.environ.get("SMTP_USER") or "").strip(),
    }


def mail_mode() -> str:
    """Which route a message takes now: gmail, microsoft, smtp, or outbox."""
    cfg = load_config()
    if cfg["provider"] != "off":
        return cfg["provider"]
    return "smtp" if _env_smtp() else "outbox"


def public_config() -> dict:
    """What the admin page sees. Secrets are reported as present or not, never sent back."""
    cfg = load_config()
    out = json.loads(json.dumps(cfg))
    for provider, fields in SECRET_FIELDS.items():
        for field in fields:
            out[provider][f"has_{field}"] = bool(cfg[provider].get(field))
            out[provider].pop(field, None)
    out["mode"] = mail_mode()
    out["env_smtp"] = bool(_env_smtp())
    return out


def save_config(body: dict) -> dict:
    """Merge a form into the stored config. An empty secret keeps the one already saved."""
    cfg = load_config()
    provider = str(body.get("provider") or cfg["provider"]).strip()
    if provider not in PROVIDERS:
        raise MailError("unknown_provider")
    cfg["provider"] = provider
    name = " ".join(str(body.get("from_name") or cfg.get("from_name") or "Plates").split())[:60]
    cfg["from_name"] = name or "Plates"
    for section in ("gmail", "microsoft", "smtp"):
        incoming = body.get(section)
        if not isinstance(incoming, dict):
            continue
        for field, value in incoming.items():
            if field not in cfg[section]:
                continue
            if field in SECRET_FIELDS.get(section, ()):
                text = str(value or "")
                if section == "gmail":
                    text = text.replace(" ", "")  # Google shows app passwords in groups of four
                if text:
                    cfg[section][field] = text
                continue
            if field == "port":
                try:
                    port = int(value)
                except (TypeError, ValueError):
                    raise MailError("bad_port") from None
                if not 1 <= port <= 65535:
                    raise MailError("bad_port")
                cfg[section][field] = port
            elif field == "security":
                if value not in ("starttls", "ssl", "none"):
                    raise MailError("bad_security")
                cfg[section][field] = value
            else:
                cfg[section][field] = str(value or "").strip()
    _check_complete(cfg)
    _token_cache.clear()
    put_setting("mail", cfg)
    return public_config()


def _check_complete(cfg: dict) -> None:
    provider = cfg["provider"]
    if provider == "gmail":
        g = cfg["gmail"]
        if "@" not in g["address"]:
            raise MailError("need_gmail_address")
        if len(g["app_password"]) != 16:
            raise MailError("need_app_password")
    elif provider == "microsoft":
        m = cfg["microsoft"]
        if not (m["tenant_id"] and m["client_id"] and m["client_secret"] and "@" in m["sender"]):
            raise MailError("need_microsoft_fields")
    elif provider == "smtp":
        s = cfg["smtp"]
        if not s["host"] or "@" not in (s["from_address"] or s["username"]):
            raise MailError("need_smtp_fields")


def _record(ok: bool, provider: str, to: str, error: str | None) -> None:
    cfg = load_config()
    cfg["last"] = {
        "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ok": ok,
        "provider": provider,
        "to": to,
        "error": error,
    }
    put_setting("mail", cfg)


def _write_outbox(to: str, subject: str, body: str, note: str = "") -> None:
    record = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "to": to, "subject": subject, "body": body}
    if note:
        record["note"] = note
    with outbox_path().open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------- transports


def _message(from_addr: str, from_name: str, to: str, subject: str, text: str, html: str | None) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = formataddr((from_name, from_addr)) if from_name else from_addr
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(text)
    if html:
        msg.add_alternative(html, subtype="html")
    return msg


def _smtp_send(*, host, port, security, username, password, from_addr, from_name, to, subject, text, html) -> None:
    msg = _message(from_addr, from_name, to, subject, text, html)
    context = ssl.create_default_context()
    stage = "connect"
    try:
        if security == "ssl":
            server = smtplib.SMTP_SSL(host, int(port), timeout=20, context=context)
        else:
            server = smtplib.SMTP(host, int(port), timeout=20)
        with server:
            server.ehlo()
            if security == "starttls":
                server.starttls(context=context)
                server.ehlo()
            if username:
                stage = "login"
                server.login(username, password)
            stage = "send"
            server.send_message(msg)
    except (smtplib.SMTPAuthenticationError, smtplib.SMTPServerDisconnected) as exc:
        # Gmail often just hangs up on a wrong address or password instead of answering 535.
        if isinstance(exc, smtplib.SMTPServerDisconnected) and stage != "login":
            raise MailError(f"{host} closed the connection ({stage}). Try again, or check the server and port.") from exc
        if "gmail" in str(host):
            raise MailError(
                "Gmail refused the sign-in. Check the Gmail address and use a 16-character App Password "
                "(2-Step Verification must be on), not the normal password."
            ) from exc
        if "office365" in str(host) or "outlook" in str(host):
            raise MailError(
                "Microsoft refused the SMTP sign-in. Password SMTP is often turned off for Microsoft 365; use the Microsoft 365 option (Graph) instead."
            ) from exc
        detail = exc.smtp_error.decode(errors="ignore")[:200] if hasattr(exc, "smtp_error") else "the server hung up"
        raise MailError(f"The mail server refused the sign-in: {detail}") from exc
    except smtplib.SMTPRecipientsRefused as exc:
        raise MailError(f"The mail server refused the address {to}.") from exc
    except smtplib.SMTPException as exc:
        raise MailError(f"The mail server said: {str(exc)[:200]}") from exc
    except (OSError, ssl.SSLError) as exc:
        raise MailError(f"Could not reach {host}:{port} ({exc.__class__.__name__}: {str(exc)[:120]}).") from exc


def _graph_token(tenant: str, client_id: str, secret: str) -> str:
    key = f"{tenant}|{client_id}"
    hit = _token_cache.get(key)
    if hit and hit[1] > time.time() + 60:
        return hit[0]
    try:
        res = httpx.post(
            f"{LOGIN}/{tenant}/oauth2/v2.0/token",
            data={
                "grant_type": "client_credentials",
                "client_id": client_id,
                "client_secret": secret,
                "scope": "https://graph.microsoft.com/.default",
            },
            timeout=20,
        )
    except httpx.HTTPError as exc:
        raise MailError(f"Could not reach Microsoft sign-in ({exc.__class__.__name__}).") from exc
    data = res.json() if res.content else {}
    if res.status_code != 200 or "access_token" not in data:
        desc = str(data.get("error_description") or data.get("error") or res.text)[:300]
        if "AADSTS7000215" in desc:
            raise MailError("Microsoft rejected the client secret. Copy the secret Value (not the Secret ID) again.")
        if "AADSTS700016" in desc:
            raise MailError("Microsoft cannot find that client ID in this tenant.")
        if "AADSTS90002" in desc or "AADSTS900023" in desc:
            raise MailError("Microsoft cannot find that tenant ID.")
        raise MailError(f"Microsoft sign-in failed: {desc}")
    _token_cache[key] = (data["access_token"], time.time() + int(data.get("expires_in") or 3000))
    return data["access_token"]


def _graph_send(*, tenant, client_id, secret, sender, to, subject, text, html) -> None:
    token = _graph_token(tenant, client_id, secret)
    body = {
        "message": {
            "subject": subject,
            "body": {"contentType": "HTML" if html else "Text", "content": html or text},
            "toRecipients": [{"emailAddress": {"address": to}}],
        },
        "saveToSentItems": False,
    }
    try:
        res = httpx.post(
            f"{GRAPH}/users/{sender}/sendMail",
            json=body,
            headers={"Authorization": f"Bearer {token}"},
            timeout=20,
        )
    except httpx.HTTPError as exc:
        raise MailError(f"Could not reach Microsoft Graph ({exc.__class__.__name__}).") from exc
    if res.status_code == 202:
        return
    try:
        err = (res.json().get("error") or {}) if res.content else {}
    except ValueError:
        err = {}
    code = str(err.get("code") or res.status_code)
    msg = str(err.get("message") or res.text)[:200]
    if res.status_code == 403 or code in ("ErrorAccessDenied", "Authorization_RequestDenied"):
        raise MailError(
            "Microsoft refused to send. The app needs the Mail.Send application permission with admin consent "
            "(and must be allowed to send as that mailbox)."
        )
    if res.status_code == 404 or code in ("ErrorInvalidUser", "MailboxNotEnabledForRESTAPI", "ResourceNotFound"):
        raise MailError(f"Microsoft cannot find the sender mailbox {sender}.")
    raise MailError(f"Microsoft Graph said {code}: {msg}")


def _deliver(cfg: dict, to: str, subject: str, text: str, html: str | None) -> str:
    provider = cfg["provider"]
    name = cfg.get("from_name") or "Plates"
    if provider == "gmail":
        g = cfg["gmail"]
        _smtp_send(
            host=GMAIL_HOST, port=GMAIL_PORT, security="starttls", username=g["address"], password=g["app_password"],
            from_addr=g["address"], from_name=name, to=to, subject=subject, text=text, html=html,
        )
        return "gmail"
    if provider == "microsoft":
        m = cfg["microsoft"]
        _graph_send(
            tenant=m["tenant_id"], client_id=m["client_id"], secret=m["client_secret"], sender=m["sender"],
            to=to, subject=subject, text=text, html=html,
        )
        return "microsoft"
    smtp = cfg["smtp"] if provider == "smtp" else _env_smtp()
    if not smtp:
        raise MailError("not_configured")
    _smtp_send(
        host=smtp["host"], port=smtp["port"], security=smtp.get("security") or "starttls",
        username=smtp.get("username") or "", password=smtp.get("password") or "",
        from_addr=smtp.get("from_address") or smtp.get("username"), from_name=name,
        to=to, subject=subject, text=text, html=html,
    )
    return "smtp"


def send_mail(to: str, subject: str, text: str, html: str | None = None) -> dict:
    """Never raises. Returns {"ok", "via", "error"}. A failed or unconfigured send lands in the outbox."""
    cfg = load_config()
    if mail_mode() == "outbox":
        _write_outbox(to, subject, text)
        log.warning("Account email for %s written to %s (no mail provider set). %s", to, outbox_path(), subject)
        return {"ok": False, "via": "outbox", "error": None}
    try:
        via = _deliver(cfg, to, subject, text, html)
    except MailError as exc:
        _write_outbox(to, subject, text, note=f"send failed: {exc}")
        _record(False, mail_mode(), to, str(exc))
        log.error("Account email to %s failed (%s). Kept in %s", to, exc, outbox_path())
        return {"ok": False, "via": "outbox", "error": str(exc)}
    _record(True, via, to, None)
    return {"ok": True, "via": via, "error": None}


def send_test(to: str) -> dict:
    """Admin button. Sends now and reports exactly what happened."""
    if mail_mode() == "outbox":
        return {"ok": False, "via": "outbox", "error": "not_configured"}
    subject = "Plates: test email"
    text = (
        "This is a test from the Plates desk.\n\n"
        "If you can read this, password reset codes will reach this inbox.\n"
    )
    html = _wrap_html(
        "Email is connected",
        "<p style=\"margin:0 0 12px\">This is a test from the Plates desk.</p>"
        "<p style=\"margin:0\">If you can read this, password reset codes will reach this inbox.</p>",
        rtl=False,
    )
    return send_mail(to, subject, text, html)


def _wrap_html(title: str, inner: str, *, rtl: bool) -> str:
    direction = "rtl" if rtl else "ltr"
    align = "right" if rtl else "left"
    font = "'Segoe UI',Tahoma,Arial,sans-serif"
    return f"""<!doctype html>
<html dir="{direction}"><body style="margin:0;padding:0;background:#eef2f1;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#eef2f1;padding:28px 12px;">
<tr><td align="center">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:520px;background:#ffffff;border-radius:16px;overflow:hidden;border:1px solid #dfe7e4;">
<tr><td style="background:#0f4c43;padding:18px 24px;text-align:{align};">
<span style="display:inline-block;width:30px;height:30px;line-height:30px;border-radius:8px;background:#c9a45c;color:#0b2f2a;font:800 16px {font};text-align:center;">P</span>
<span style="font:700 17px {font};color:#ffffff;vertical-align:middle;padding:0 10px;">Plates</span>
</td></tr>
<tr><td style="padding:26px 24px 8px;text-align:{align};font:600 20px {font};color:#0e1a17;">{title}</td></tr>
<tr><td style="padding:4px 24px 26px;text-align:{align};font:15px/1.55 {font};color:#33413d;">{inner}</td></tr>
<tr><td style="padding:14px 24px;background:#f5f7f6;text-align:{align};font:12px/1.5 {font};color:#6b7774;">Abu Dhabi distinctive plates desk</td></tr>
</table></td></tr></table></body></html>"""


def reset_email(name: str, code: str, minutes: int, lang: str) -> tuple[str, str, str]:
    """(subject, text, html) for a reset code, in the language the person used."""
    spaced = f"{code[:3]} {code[3:]}"
    safe = escape(name)
    code_box = (
        f"<div style=\"margin:18px 0;padding:16px;border-radius:12px;background:#f2f7f5;border:1px solid #d5e6e0;"
        f"text-align:center;font:700 32px 'Consolas','Courier New',monospace;letter-spacing:8px;color:#0f4c43;\" dir=\"ltr\">{spaced}</div>"
    )
    if lang == "ar":
        subject = f"رمز إعادة تعيين كلمة المرور: {code}"
        text = (
            f"مرحباً {name}،\n\n"
            f"رمز إعادة تعيين كلمة المرور لحسابك في مكتب اللوحات هو: {code}\n"
            f"الرمز صالح لمدة {minutes} دقيقة ولمرة واحدة.\n\n"
            "إذا لم تطلب ذلك، تجاهل هذه الرسالة. كلمة المرور الحالية لم تتغير.\n"
        )
        inner = (
            f"<p style=\"margin:0\">مرحباً {safe}،</p>"
            "<p style=\"margin:8px 0 0\">استخدم هذا الرمز لإعادة تعيين كلمة المرور:</p>"
            f"{code_box}"
            f"<p style=\"margin:0;color:#6b7774;font-size:13px\">الرمز صالح لمدة {minutes} دقيقة ولمرة واحدة. "
            "إذا لم تطلب ذلك، تجاهل هذه الرسالة؛ كلمة المرور الحالية لم تتغير.</p>"
        )
        return subject, text, _wrap_html("إعادة تعيين كلمة المرور", inner, rtl=True)
    subject = f"Your Plates password reset code: {code}"
    text = (
        f"Hello {name},\n\n"
        f"Your code to reset the password on your Plates desk account is: {code}\n"
        f"It works once and expires in {minutes} minutes.\n\n"
        "If you did not ask for this, ignore this email. Your password has not changed.\n"
    )
    inner = (
        f"<p style=\"margin:0\">Hello {safe},</p>"
        "<p style=\"margin:8px 0 0\">Use this code to reset your password:</p>"
        f"{code_box}"
        f"<p style=\"margin:0;color:#6b7774;font-size:13px\">It works once and expires in {minutes} minutes. "
        "If you did not ask for this, ignore this email; your password has not changed.</p>"
    )
    return subject, text, _wrap_html("Reset your password", inner, rtl=False)
