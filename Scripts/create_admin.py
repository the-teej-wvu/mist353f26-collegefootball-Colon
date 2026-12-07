"""Interactive owner setup: credentials stay on the local computer."""

import getpass
import os
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from API import accounts
from Data import database

if __name__ == "__main__":
    database.migrate()
    code = os.getenv("ADMIN_REGISTRATION_CODE") or secrets.token_urlsafe(24)
    os.environ["ADMIN_REGISTRATION_CODE"] = code
    first = input("First name: ").strip()
    last = input("Last name: ").strip()
    email = input("Admin email: ").strip()
    password = getpass.getpass("Admin password (at least 10 characters): ")
    if len(password) < 10 or len(password) > 128:
        raise SystemExit("Use a password between 10 and 128 characters.")
    if password != getpass.getpass("Confirm password: "):
        raise SystemExit("Passwords did not match.")
    try:
        accounts.register_user(first, last, email, password, "Admin", code)
    except Exception:
        raise SystemExit(
            "Account could not be created. Check for an existing email and verify the database connection."
        )
    print("Admin account created. Sign in through the app.")
