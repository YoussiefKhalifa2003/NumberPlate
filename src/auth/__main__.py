"""Operator commands for desk accounts, for when nobody can sign in as admin.

    py -3.12 -m src.auth users
    py -3.12 -m src.auth set-role someone@example.com admin
    py -3.12 -m src.auth set-password someone@example.com
"""

from __future__ import annotations

import getpass
import sys

from .service import AuthError, list_users, set_password_by_email, set_role_by_email


def main(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__.strip())
        return 0
    cmd, rest = argv[0], argv[1:]
    try:
        if cmd == "users":
            for u in list_users():
                state = "active" if u["active"] else "disabled"
                print(f"{u['email']:<36} {u['role']:<12} {state:<9} {u['name']}")
            return 0
        if cmd == "set-role" and len(rest) == 2:
            u = set_role_by_email(rest[0], rest[1])
            print(f"{u['email']} is now {u['role']}")
            return 0
        if cmd == "set-password" and len(rest) == 1:
            first = getpass.getpass("New password: ")
            if first != getpass.getpass("Again: "):
                print("Passwords do not match.")
                return 1
            u = set_password_by_email(rest[0], first)
            print(f"Password changed for {u['email']}. Their other sessions were signed out.")
            return 0
    except AuthError as exc:
        print(f"error: {exc.code}")
        return 1
    print(__doc__.strip())
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
