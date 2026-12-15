from datetime import date, datetime, timedelta, timezone

from app.auth import hash_password
from app.db import get_conn
from app.usage_queries import csv_safe_cell, format_hm


def _login_admin(client) -> None:
    for conn in get_conn():
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO admins (username, password_hash) VALUES (%s, %s)",
                ("admin", hash_password("secret123")),
            )
        conn.commit()
    res = client.post(
        "/admin/login",
        data={"username": "admin", "password": "secret123"},
        follow_redirects=False,
    )
    assert res.status_code == 303


def _seed_usage_fixture() -> dict:
    today = date.today()
    yesterday = today - timedelta(days=1)
    old_day = today - timedelta(days=10)
    now_utc = datetime.now(timezone.utc)

    for conn in get_conn():
        with conn.cursor() as cur:
            cur.execute("INSERT INTO roles (name) VALUES (%s) RETURNING id", ("Annotator",))
            r1 = cur.fetchone()[0]
            cur.execute("INSERT INTO roles (name) VALUES (%s) RETURNING id", ("Reviewer",))
            r2 = cur.fetchone()[0]

            cur.execute("INSERT INTO work_sites (role_id, domain) VALUES (%s, %s)", (r1, "superannotate.com"))
            cur.execute("INSERT INTO work_sites (role_id, domain) VALUES (NULL, %s)", ("sheets.google.com",))

            cur.execute(
                "INSERT INTO employees (name, role_id, code, last_upload_at) VALUES (%s, %s, %s, %s) RETURNING id",
                ("Alice", r1, "111111", now_utc),
            )
            e1 = cur.fetchone()[0]
            cur.execute(
                "INSERT INTO employees (name, role_id, code, last_upload_at) VALUES (%s, %s, %s, %s) RETURNING id",
                ("Bob", r2, "222222", now_utc - timedelta(days=2)),
            )
            e2 = cur.fetchone()[0]

            rows = [
                (e1, today, "superannotate.com", 3600),
                (e1, today, "youtube.com", 600),
                (e1, yesterday, "sheets.google.com", 1800),
                (e2, today, "superannotate.com", 1200),
                (e2, old_day, "claude.ai", 2400),
            ]
            for emp_id, day, domain, seconds in rows:
                cur.execute(
                    "INSERT INTO site_usage (employee_id, install_id, day, host, seconds) VALUES (%s, %s, %s, %s, %s)",
                    (emp_id, "test-install", day, domain, seconds),
                )
        conn.commit()
    return {"r1": r1, "r2": r2, "e1": e1, "e2": e2, "today": today, "yesterday": yesterday, "old_day": old_day}


def test_csv_safe_cell_and_format_hm():
    assert format_hm(3660) == "1h 1m"
    assert csv_safe_cell("=SUM(A1:A2)") == "'=SUM(A1:A2)"
    assert csv_safe_cell("+123") == "'+123"
    assert csv_safe_cell("-123") == "'-123"
    assert csv_safe_cell("@cmd") == "'@cmd"
    assert csv_safe_cell("superannotate.com") == "superannotate.com"


def test_usage_filters_and_group_classification(client):
    _login_admin(client)
    ids = _seed_usage_fixture()

    # Default last 7 days excludes old_day
    res = client.get("/admin/usage")
    assert res.status_code == 200
    assert "superannotate.com" in res.text
    assert "claude.ai" not in res.text

    # Date range includes old_day
    res = client.get(
        f"/admin/usage?date_from={ids['old_day'].isoformat()}&date_to={ids['today'].isoformat()}"
    )
    assert res.status_code == 200
    assert "claude.ai" in res.text

    # Role filter
    res = client.get(f"/admin/usage?role_id={ids['r2']}")
    assert res.status_code == 200
    assert "<td>Bob</td>" in res.text
    assert "<td>Alice</td>" not in res.text

    # Employee filter
    res = client.get(f"/admin/usage?employee_id={ids['e1']}")
    assert res.status_code == 200
    assert "<td>Alice</td>" in res.text
    assert "<td>Bob</td>" not in res.text

    # Site contains filter
    res = client.get("/admin/usage?site=youtube")
    assert res.status_code == 200
    assert "youtube.com" in res.text
    assert "superannotate.com" not in res.text

    # Group filter: work vs other (Bob has superannotate.com as Other because r1 owns it, not r2)
    res = client.get(f"/admin/usage?employee_id={ids['e1']}&group=work")
    assert res.status_code == 200
    assert "superannotate.com" in res.text
    assert "youtube.com" not in res.text

    res = client.get(f"/admin/usage?employee_id={ids['e2']}&group=work")
    assert res.status_code == 200
    assert "superannotate.com" not in res.text

    # Min minutes filter
    res = client.get("/admin/usage?min_minutes=40")
    assert res.status_code == 200
    assert "1h 0m" in res.text
    assert "youtube.com" not in res.text


def test_usage_csv_download_and_sql_injection_safety(client):
    _login_admin(client)
    _seed_usage_fixture()

    res = client.get("/admin/usage?format=csv")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/csv")
    assert "Employee,Role,Day,Site,Time,Group" in res.text
    assert "superannotate.com" in res.text

    # SQL injection string in site filter returns no error and no extra rows
    inj = client.get("/admin/usage?site=' OR '1'='1")
    assert inj.status_code == 200
    assert "No usage rows match the filters." in inj.text


def test_admin_dashboard_today(client):
    _login_admin(client)
    _seed_usage_fixture()

    res = client.get("/admin")
    assert res.status_code == 200
    assert "Alice" in res.text
    assert "Bob" in res.text
    assert "(No upload today)" in res.text
