"""Small DB adapter. Azure SQL is explicit; SQLite is an isolated local/demo mode."""

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env", encoding="utf-8-sig")


def backend():
    value = os.getenv("DB_BACKEND", "sqlite").lower()
    if value not in ("sqlite", "sqlserver"):
        raise RuntimeError("DB_BACKEND must be sqlite or sqlserver")
    return value


def odbc_value(value):
    return "{" + str(value).replace("}", "}}") + "}"


def connect():
    if backend() == "sqlite":
        path = Path(os.getenv("SQLITE_PATH", str(ROOT / ".local" / "football.db")))
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(path, timeout=15)
        conn.execute("PRAGMA foreign_keys=ON")
        return conn
    import pyodbc

    password = os.getenv("SQL_PASSWORD", "")
    if not password:
        raise RuntimeError("Set SQL_PASSWORD in the project .env file")
    drivers = pyodbc.drivers()
    driver = os.getenv("SQL_DRIVER") or next(
        (d for d in reversed(drivers) if "ODBC Driver" in d and "SQL Server" in d), ""
    )
    if not driver:
        raise RuntimeError("Install Microsoft ODBC Driver 18 for SQL Server")
    server = os.getenv("SQL_SERVER", "").removeprefix("tcp:")
    parts = {
        "DRIVER": driver,
        "SERVER": "tcp:" + server,
        "DATABASE": os.getenv("SQL_DATABASE", ""),
        "UID": os.getenv("SQL_USER", ""),
        "PWD": password,
        "Encrypt": "yes",
        "TrustServerCertificate": "no",
        "Connection Timeout": "20",
    }
    return pyodbc.connect(";".join(k + "=" + odbc_value(v) for k, v in parts.items()))


@contextmanager
def connection():
    conn = connect()
    try:
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


def rows(cursor):
    while cursor.description is None:
        if not cursor.nextset():
            return []
    names = [c[0] for c in cursor.description]
    return [dict(zip(names, row)) for row in cursor.fetchall()]


def query(sql, args=(), conn=None):
    if conn is not None:
        return rows(conn.cursor().execute(sql, tuple(args)))
    with connection() as db:
        return rows(db.cursor().execute(sql, tuple(args)))


def command(sql, args=(), conn=None):
    if conn is not None:
        return conn.cursor().execute(sql, tuple(args)).rowcount
    with connection() as db:
        return db.cursor().execute(sql, tuple(args)).rowcount


def procedure(name, values):
    # Names are source-code constants, never request input.
    if not name.isidentifier() or any(not key.isidentifier() for key in values):
        raise ValueError("Invalid procedure identifier")
    sql = "EXEC dbo." + name + " " + ", ".join("@" + key + "=?" for key in values)
    return query(sql, list(values.values()))


def initialize():
    if backend() == "sqlite":
        from .local_data import initialize_local

        initialize_local()


def migrate():
    """Apply additive, repeatable app migration; never recreate the class tables."""
    if backend() == "sqlite":
        initialize()
        return
    import re

    script = (ROOT / "Programming Objects" / "ProgrammingObjects.sql").read_text(
        encoding="utf-8"
    )
    with connection() as conn:
        for batch in re.split(
            r"^\s*GO\s*$", script, flags=re.MULTILINE | re.IGNORECASE
        ):
            if batch.strip():
                conn.cursor().execute(batch)


if __name__ == "__main__":
    migrate()
    print("Database migration completed.")
