from datetime import date, timedelta
import logging

import psycopg
import pytest

from app.config import settings
from app.rate_limit import clear_limiter


@pytest.fixture()
def db_conn():
    with psycopg.connect(settings.TEST_DATABASE_URL) as conn:
        yield conn


@pytest.fixture(autouse=True)
def _reset_limiter():
    clear_limiter()
    yield
    clear_limiter()


def _create_employee(db_conn, name="Alice", role_name="Annotator", code="123456", revoked=False, left=False):
    with db_conn.cursor() as cur:
        cur.execute(
            "INSERT INTO roles (name) VALUES (%s) ON CONFLICT (name) DO UPDATE SET name = EXCLUDED.name RETURNING id",
            (role_name,),
        )
        role_id = cur.fetchone()[0]
        cur.execute(
            """
            INSERT INTO employees (name, role_id, code, revoked_at, left_at)
            VALUES (
                %s,
                %s,
                %s,
                CASE WHEN %s THEN now() ELSE NULL END,
                CASE WHEN %s THEN now() ELSE NULL END
            )
            RETURNING id
            """,
            (name, role_id, code, revoked, left),
        )
        emp_id = cur.fetchone()[0]
    db_conn.commit()
    return emp_id


def test_api_me_auth_cases(client, db_conn):
    _create_employee(db_conn, name="Alice", role_name="Annotator", code="111111")
    _create_employee(db_conn, name="Bob", role_name="Annotator", code="222222", revoked=True)
    _create_employee(db_conn, name="Carol", role_name="Annotator", code="333333", left=True)

    # Missing header
    r = client.get("/api/me")
    assert r.status_code == 401
    assert r.json() == {"error": "invalid_code"}

    # Unknown code
    r = client.get("/api/me", headers={"X-Employee-Code": "999999"})
    assert r.status_code == 401
    assert r.json() == {"error": "invalid_code"}

    # Revoked code
    r = client.get("/api/me", headers={"X-Employee-Code": "222222"})
    assert r.status_code == 401
    assert r.json() == {"error": "invalid_code"}

    # Left employee
    r = client.get("/api/me", headers={"X-Employee-Code": "333333"})
    assert r.status_code == 401
    assert r.json() == {"error": "invalid_code"}

    # Valid code
    r = client.get("/api/me", headers={"X-Employee-Code": "111111"})
    assert r.status_code == 200
    assert r.json() == {"name": "Alice", "role": "Annotator"}


def test_api_usage_validation_errors(client, db_conn):
    _create_employee(db_conn, code="123456")
    headers = {"X-Employee-Code": "123456"}
    today = date.today().isoformat()

    bad_payloads = [
        # install_id too short
        {"install_id": "short", "ext_version": "0.1.0", "days": []},
        # install_id bad chars
        {"install_id": "bad$chars!123", "ext_version": "0.1.0", "days": []},
        # > 7 days
        {
            "install_id": "install-1234",
            "ext_version": "0.1.0",
            "days": [{"day": today, "sites": {}} for _ in range(8)],
        },
        # future day (> tomorrow)
        {
            "install_id": "install-1234",
            "ext_version": "0.1.0",
            "days": [{"day": (date.today() + timedelta(days=2)).isoformat(), "sites": {}}],
        },
        # > 500 hosts
        {
            "install_id": "install-1234",
            "ext_version": "0.1.0",
            "days": [
                {"day": today, "sites": {f"site{i}.com": 10 for i in range(501)}}
            ],
        },
        # uppercase host
        {
            "install_id": "install-1234",
            "ext_version": "0.1.0",
            "days": [{"day": today, "sites": {"YouTube.com": 10}}],
        },
        # invalid host
        {
            "install_id": "install-1234",
            "ext_version": "0.1.0",
            "days": [{"day": today, "sites": {"https://youtube.com": 10}}],
        },
        # negative seconds
        {
            "install_id": "install-1234",
            "ext_version": "0.1.0",
            "days": [{"day": today, "sites": {"youtube.com": -1}}],
        },
        # > 86400 seconds
        {
            "install_id": "install-1234",
            "ext_version": "0.1.0",
            "days": [{"day": today, "sites": {"youtube.com": 86401}}],
        },
    ]

    for payload in bad_payloads:
        r = client.post("/api/usage", headers=headers, json=payload)
        assert r.status_code == 422, f"Expected 422 for {payload}, got {r.status_code}"


def test_api_usage_upsert_greatest_and_install_ids(client, db_conn):
    emp_id = _create_employee(db_conn, code="123456")
    headers = {"X-Employee-Code": "123456"}
    today = date.today().isoformat()

    # Initial upload: 600s
    r = client.post(
        "/api/usage",
        headers=headers,
        json={
            "install_id": "browser-one-1",
            "ext_version": "0.1.0",
            "days": [{"day": today, "sites": {"youtube.com": 600}}],
        },
    )
    assert r.status_code == 200
    assert r.json() == {"ok": True, "rows": 1}

    # Smaller upload: 300s -> GREATEST keeps 600s
    r = client.post(
        "/api/usage",
        headers=headers,
        json={
            "install_id": "browser-one-1",
            "ext_version": "0.1.0",
            "days": [{"day": today, "sites": {"youtube.com": 300}}],
        },
    )
    assert r.status_code == 200

    with db_conn.cursor() as cur:
        cur.execute(
            "SELECT seconds FROM site_usage WHERE employee_id = %s AND install_id = %s",
            (emp_id, "browser-one-1"),
        )
        assert cur.fetchone()[0] == 600

    # Second install_id: 400s -> both rows exist and sum to 1000s
    r = client.post(
        "/api/usage",
        headers=headers,
        json={
            "install_id": "browser-two-2",
            "ext_version": "0.1.0",
            "days": [{"day": today, "sites": {"youtube.com": 400}}],
        },
    )
    assert r.status_code == 200

    with db_conn.cursor() as cur:
        cur.execute(
            "SELECT SUM(seconds) FROM site_usage WHERE employee_id = %s AND host = %s",
            (emp_id, "youtube.com"),
        )
        assert cur.fetchone()[0] == 1000

        cur.execute("SELECT last_upload_at FROM employees WHERE id = %s", (emp_id,))
        assert cur.fetchone()[0] is not None


def test_wrong_code_limiter(client, db_conn):
    _create_employee(db_conn, code="123456")

    # 30 wrong attempts
    for _ in range(30):
        r = client.get("/api/me", headers={"X-Employee-Code": "000000"})
        assert r.status_code == 401

    # 31st attempt is rate-limited
    r = client.get("/api/me", headers={"X-Employee-Code": "000000"})
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) >= 1

    # Clear and verify valid code does not count against limiter
    clear_limiter()
    for _ in range(35):
        r = client.get("/api/me", headers={"X-Employee-Code": "123456"})
        assert r.status_code == 200


def test_no_code_in_logs(client, db_conn, caplog):
    secret_code = "654321"
    _create_employee(db_conn, code=secret_code)

    with caplog.at_level(logging.INFO):
        client.get("/api/me", headers={"X-Employee-Code": secret_code})
        client.post(
            "/api/usage",
            headers={"X-Employee-Code": secret_code},
            json={
                "install_id": "browser-log-test",
                "ext_version": "0.1.0",
                "days": [{"day": date.today().isoformat(), "sites": {"example.com": 10}}],
            },
        )
        client.get("/api/me", headers={"X-Employee-Code": "987654"})

    for record in caplog.records:
        msg = record.getMessage()
        assert secret_code not in msg
        assert "987654" not in msg
