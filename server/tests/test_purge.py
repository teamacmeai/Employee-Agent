from datetime import date, timedelta

import psycopg

from app.cli import purge_old_usage
from app.config import settings


def test_purge_old_usage_deletes_only_expired_rows():
    old_day = date.today() - timedelta(days=401)
    recent_day = date.today() - timedelta(days=10)

    with psycopg.connect(settings.TEST_DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO roles (name) VALUES (%s) RETURNING id", ("Annotator",))
            role_id = cur.fetchone()[0]
            cur.execute(
                "INSERT INTO employees (name, role_id, code) VALUES (%s, %s, %s) RETURNING id",
                ("Alice", role_id, "123456"),
            )
            emp_id = cur.fetchone()[0]
            cur.execute(
                """
                INSERT INTO site_usage (employee_id, install_id, day, host, seconds)
                VALUES (%s, %s, %s, %s, %s), (%s, %s, %s, %s, %s)
                """,
                (emp_id, "inst-1", old_day, "old.example.com", 120, emp_id, "inst-1", recent_day, "new.example.com", 60),
            )
        conn.commit()

    deleted = purge_old_usage(database_url=settings.TEST_DATABASE_URL)
    assert deleted == 1

    with psycopg.connect(settings.TEST_DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT host FROM site_usage")
            hosts = [row[0] for row in cur.fetchall()]

    assert hosts == ["new.example.com"]
