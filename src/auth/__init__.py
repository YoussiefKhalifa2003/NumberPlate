"""Desk accounts: sign up, sign in, sessions, password reset, roles, outgoing mail."""

from . import mailer, service
from .mailer import mail_mode
from .service import (
    AuthError,
    auth_enabled,
    change_password,
    has_users,
    list_users,
    login,
    logout,
    public_user,
    request_reset,
    reset_password,
    role_options,
    session_user,
    signup,
    status,
    update_user,
    view_as,
)
from .store import use_dir

COOKIE = "plate_sid"

__all__ = [
    "COOKIE",
    "AuthError",
    "auth_enabled",
    "change_password",
    "has_users",
    "list_users",
    "login",
    "logout",
    "mail_mode",
    "public_user",
    "request_reset",
    "reset_password",
    "role_options",
    "session_user",
    "signup",
    "status",
    "update_user",
    "use_dir",
    "view_as",
]
