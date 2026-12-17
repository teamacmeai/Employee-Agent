from datetime import date, datetime
from zoneinfo import ZoneInfo

import psycopg
import pytest

from app.config import settings
from app.facts import daily_facts
from app.rate_limit import clear_limiter


@pytest.fixture()
def db_conn():
    with psycopg.connect(settings.TEST_DATABASE_URL) as conn:
        yield conn


def _seed_employee(conn, name: str, role_name: str, code: str) -> tuple[int, int]:
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO roles (name) VALUES (%s) ON CONFLICT (name) DO NOTHING",
            (role_name,),
        )
        cur.execute("SELECT id FROM roles WHERE name = %s", (role_name,))
        role_id = cur.fetchone()[0]
        cur.execute(
            "INSERT INTO employees (name, role_id, code) VALUES (%s, %s, %s) RETURNING id",
            (name, role_id, code),
        )
        emp_id = cur.fetchone()[0]
    conn.commit()
    return emp_id, role_id


def _seed_report(conn, emp_id: int, day_str: str) -> int:
    facts = daily_facts(conn, emp_id, date.fromisoformat(day_str))
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO reports (employee_id, kind, period_start, period_end, facts, narrative, narrative_status, model)
            VALUES (%s, 'daily', %s, %s, %s::jsonb, NULL, 'disabled', 'qwen2.5:7b')
            RETURNING id
            """,
            (emp_id, day_str, day_str, __import__("json").dumps(facts)),
        )
        report_id = cur.fetchone()[0]
    conn.commit()
    return report_id


def test_employee_login_logout_and_cookie_flags(client, db_conn):
    clear_limiter()
    emp_id, _ = _seed_employee(db_conn, "Alice", "Annotator", "111222")

    resp = client.post("/login", data={"code": "111222"}, follow_redirects=False)
    assert resp.status_code == 303
    assert resp.headers["location"] == "/today"
    set_cookie = resp.headers.get("set-cookie", "").lower()
    assert "httponly" in set_cookie
    assert "samesite=strict" in set_cookie

    session_id = resp.cookies.get("session_id")
    assert session_id
    with db_conn.cursor() as cur:
        cur.execute("SELECT kind, user_id FROM sessions WHERE id = %s", (session_id,))
        row = cur.fetchone()
    assert row == ("employee", emp_id)

    logout_resp = client.post("/logout", follow_redirects=False)
    assert logout_resp.status_code == 303
    assert logout_resp.headers["location"] == "/login"
    with db_conn.cursor() as cur:
        cur.execute("SELECT 1 FROM sessions WHERE id = %s", (session_id,))
        assert cur.fetchone() is None


def test_employee_login_wrong_code_rate_limit(client, db_conn):
    clear_limiter()
    _seed_employee(db_conn, "Alice", "Annotator", "111222")

    for _ in range(30):
        resp = client.post("/login", data={"code": "999999"}, follow_redirects=False)
        assert resp.status_code == 401
        assert "Invalid code" in resp.text

    resp31 = client.post("/login", data={"code": "999999"}, follow_redirects=False)
    assert resp31.status_code == 429
    assert "Retry-After" in resp31.headers
    clear_limiter()


def test_employee_today_and_reports_isolation(client, db_conn):
    clear_limiter()
    emp_a, role_id = _seed_employee(db_conn, "Alice", "Annotator", "111222")
    emp_b, _ = _seed_employee(db_conn, "Bob", "Annotator", "333444")

    today = datetime.now(ZoneInfo(settings.TIMEZONE)).date()
    with db_conn.cursor() as cur:
        cur.execute(
            "INSERT INTO work_sites (role_id, domain) VALUES (%s, %s)",
            (role_id, "superannotate.com"),
        )
        cur.execute(
            """
            INSERT INTO site_usage (employee_id, install_id, day, host, seconds)
            VALUES
              (%s, 'inst-a', %s, 'app.superannotate.com', 3600),
              (%s, 'inst-a', %s, 'youtube.com', 600),
              (%s, 'inst-b', %s, 'secret-bob.com', 1800)
            """,
            (emp_a, today, emp_a, today, emp_b, today),
        )
    db_conn.commit()

    rep_a = _seed_report(db_conn, emp_a, today.isoformat())
    rep_b = _seed_report(db_conn, emp_b, today.isoformat())

    login_resp = client.post("/login", data={"code": "111222"}, follow_redirects=False)
    assert login_resp.status_code == 303

    today_resp = client.get("/today")
    assert today_resp.status_code == 200
    assert "app.superannotate.com" in today_resp.text
    assert "youtube.com" in today_resp.text
    assert "secret-bob.com" not in today_resp.text
    assert "1h 10m" in today_resp.text

    reports_resp = client.get("/reports")
    assert reports_resp.status_code == 200
    assert f"/reports/{rep_a}" in reports_resp.text
    assert f"/reports/{rep_b}" not in reports_resp.text

    own_detail = client.get(f"/reports/{rep_a}")
    assert own_detail.status_code == 200
    assert "app.superannotate.com" in own_detail.text

    other_detail = client.get(f"/reports/{rep_b}")
    assert other_detail.status_code == 404


def test_revoked_and_left_employee_signed_out_on_next_request(client, db_conn):
    clear_limiter()
    emp_a, _ = _seed_employee(db_conn, "Alice", "Annotator", "111222")
    emp_b, _ = _seed_employee(db_conn, "Bob", "Annotator", "333444")

    # Revoke Alice
    client.post("/login", data={"code": "111222"}, follow_redirects=False)
    with db_conn.cursor() as cur:
        cur.execute("UPDATE employees SET revoked_at = NOW() WHERE id = %s", (emp_a,))
    db_conn.commit()

    resp = client.get("/today", follow_redirects=False)
    assert resp.status_code == 303
    assert resp.headers["location"] == "/login"

    # Mark Bob as left
    client.post("/login", data={"code": "333444"}, follow_redirects=False)
    with db_conn.cursor() as cur:
        cur.execute("UPDATE employees SET left_at = NOW() WHERE id = %s", (emp_b,))
    db_conn.commit()

    resp_b = client.get("/reports", follow_redirects=False)
    assert resp_b.status_code == 303
    assert resp_b.headers["location"] == "/login"
