import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from Data.database import command, query


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def hash_password(password):
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), salt.encode(), 600_000
    ).hex()
    return f"pbkdf2_sha256$600000${salt}${digest}"


def verify_password(password, encoded):
    try:
        algorithm, iterations, salt, expected = encoded.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        actual = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), salt.encode(), int(iterations)
        ).hex()
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError, AttributeError):
        return False


def issue_session(user):
    token = secrets.token_urlsafe(40)
    command(
        "INSERT INTO AppUserSession (TokenHash, AppUserID, ExpiresAt) VALUES (?, ?, ?)",
        (
            hashlib.sha256(token.encode()).hexdigest(),
            user["AppUserID"],
            (utcnow() + timedelta(hours=12)).isoformat(),
        ),
    )
    public = {
        k: user[k]
        for k in ("AppUserID", "FirstName", "LastName", "AppUserEmail", "AppUserRole")
    }
    return {**public, "SessionToken": token}


def session_user(authorization):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Please sign in.")
    hashed = hashlib.sha256(authorization[7:].encode()).hexdigest()
    users = query(
        """SELECT u.AppUserID, u.FirstName, u.LastName, u.AppUserEmail, u.AppUserRole
        FROM AppUserSession s JOIN AppUser u ON u.AppUserID=s.AppUserID
        WHERE s.TokenHash=? AND s.ExpiresAt>?""",
        (hashed, utcnow().isoformat()),
    )
    if not users:
        raise HTTPException(401, "Your session has expired. Please sign in again.")
    return users[0]
