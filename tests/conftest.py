import os
import sys
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from Data import database
from API.app import app


def pytest_addoption(parser):
    parser.addoption(
        "--azure",
        action="store_true",
        help="Also test real SQL procedures inside rolled-back transactions",
    )


def pytest_generate_tests(metafunc):
    if "client" in metafunc.fixturenames:
        metafunc.parametrize(
            "client",
            ["sqlite", "sqlserver"]
            if metafunc.config.getoption("--azure")
            else ["sqlite"],
            indirect=True,
        )


@pytest.fixture
def client(request, monkeypatch, tmp_path):
    dialect = request.param
    monkeypatch.setenv("DB_BACKEND", dialect)
    monkeypatch.setenv("ADMIN_REGISTRATION_CODE", "test-admin-setup-code")
    real_conn = None
    if dialect == "sqlite":
        monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "test.db"))
    else:
        real_conn = database.connect()
        real_conn.cursor().execute("BEGIN TRANSACTION")

        class TransactionConnection:
            def cursor(self):
                return real_conn.cursor()

            def commit(self):
                pass

            def rollback(self):
                pass

            def close(self):
                pass

        monkeypatch.setattr(database, "connect", lambda: TransactionConnection())
    try:
        with TestClient(app, raise_server_exceptions=False) as test_client:
            yield test_client
    finally:
        if real_conn:
            real_conn.rollback()
            real_conn.close()


@pytest.fixture
def fan(client):
    import uuid

    response = client.post(
        "/register_user",
        params={
            "first_name": "Test",
            "last_name": "Fan",
            "app_user_email": f"test-{uuid.uuid4().hex[:12]}@example.com",
            "app_user_password": "TestPassword123!",
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def admin(client):
    import uuid

    response = client.post(
        "/register_user",
        params={
            "first_name": "Test",
            "last_name": "Admin",
            "app_user_email": f"admin-{uuid.uuid4().hex[:12]}@example.com",
            "app_user_password": "TestPassword123!",
            "app_user_role": "Admin",
            "admin_code": "test-admin-setup-code",
        },
    )
    assert response.status_code == 200, response.text
    return response.json()
