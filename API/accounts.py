import hashlib
import hmac
import os
from fastapi import HTTPException
from Data.database import backend, command, connection, query
from .security import hash_password, issue_session, verify_password


def register_user(
    first_name,
    last_name,
    app_user_email,
    app_user_password,
    app_user_role="User",
    admin_code=None,
):
    first_name, last_name = first_name.strip(), last_name.strip()
    email = app_user_email.strip().lower()
    if (
        not first_name
        or not last_name
        or "@" not in email
        or "." not in email.rsplit("@", 1)[-1]
        or len(email) > 50
    ):
        raise HTTPException(
            400, "Enter your name and a valid email address (up to 50 characters)."
        )
    if app_user_role == "Admin":
        expected = os.getenv("ADMIN_REGISTRATION_CODE", "")
        if not expected or not hmac.compare_digest(admin_code or "", expected):
            raise HTTPException(
                403,
                "Admin registration requires the setup code configured by the app owner.",
            )
    encoded = hash_password(app_user_password)
    with connection() as conn:
        if query(
            "SELECT AppUserID FROM AppUser WHERE LOWER(AppUserEmail)=?", (email,), conn
        ):
            raise HTTPException(409, "An account with that email already exists.")
        if backend() == "sqlserver":
            from Data.database import rows

            users = rows(
                conn.cursor().execute(
                    "EXEC dbo.procRegisterUser @FirstName=?,@LastName=?,@Email=?,@PasswordHash=?,@Role=?",
                    first_name,
                    last_name,
                    email,
                    encoded,
                    app_user_role,
                )
            )
        else:
            conn.execute(
                "INSERT INTO AppUser (FirstName,LastName,AppUserEmail,AppUserPasswordHash,AppUserRole) VALUES (?,?,?,?,?)",
                (first_name, last_name, email, encoded, app_user_role),
            )
            users = query("SELECT * FROM AppUser WHERE AppUserEmail=?", (email,), conn)
    return issue_session(users[0])


def authenticate_user(app_user_email, app_user_password):
    users = query(
        "SELECT * FROM AppUser WHERE LOWER(AppUserEmail)=?",
        (app_user_email.strip().lower(),),
    )
    user = users[0] if users else None
    if user and not user.get("AppUserPasswordHash"):
        # One-time upgrade of a classroom plaintext account; remove plaintext after verification.
        legacy = user.get("AppUserPassword", "")
        valid = legacy != "<managed>" and hmac.compare_digest(
            app_user_password.encode(), legacy.encode()
        )
        if valid:
            command(
                "UPDATE AppUser SET AppUserPasswordHash=?,AppUserPassword=? WHERE AppUserID=?",
                (hash_password(app_user_password), "<managed>", user["AppUserID"]),
            )
    else:
        valid = verify_password(
            app_user_password, user.get("AppUserPasswordHash") if user else ""
        )
    if not valid:
        raise HTTPException(401, "Email or password is incorrect.")
    return issue_session(user)


def logout(authorization):
    if authorization and authorization.startswith("Bearer "):
        command(
            "DELETE FROM AppUserSession WHERE TokenHash=?",
            (hashlib.sha256(authorization[7:].encode()).hexdigest(),),
        )
    return {"message": "Signed out."}
