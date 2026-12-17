from datetime import date, datetime
from zoneinfo import ZoneInfo

import psycopg
import pytest

from app.auth import hash_password
from app.clients.ollama import FakeLLM, OllamaUnavailableError
from app.config import settings
from app.facts import daily_facts
from app.narrative import generate_narrative, validate_narrative
from app.render import render_report_text
from app.reports import generate_daily_report, get_report, run_scheduled_jobs_once


@pytest.fixture()
def db_conn():
    with psycopg.connect(settings.TEST_DATABASE_URL) as conn:
        yield conn


def _seed_employee_with_usage(conn: psycopg.Connection, day: date) -> tuple[int, int]:
    with conn.cursor() as cur:
        cur.execute("INSERT INTO roles (name) VALUES ('Annotator') RETURNING id")
        role_id = cur.fetchone()[0]
        cur.execute(
            "INSERT INTO work_sites (role_id, domain) VALUES (%s, 'superannotate.com')",
            (role_id,),
        )
        cur.execute(
            "INSERT INTO employees (name, role_id, code) VALUES ('Alice', %s, '123456') RETURNING id",
            (role_id,),
        )
        emp_id = cur.fetchone()[0]
        cur.execute(
            """
            INSERT INTO site_usage (employee_id, install_id, day, host, seconds)
            VALUES
                (%s, 'inst-1', %s, 'superannotate.com', 3600),
                (%s, 'inst-2', %s, 'superannotate.com', 1800),
                (%s, 'inst-1', %s, 'youtube.com', 1800)
            """,
            (emp_id, day, emp_id, day, emp_id, day),
        )
    conn.commit()
    return emp_id, role_id


def test_daily_facts_and_rendering(db_conn):
    day = date(2026, 12, 16)
    emp_id, _ = _seed_employee_with_usage(db_conn, day)

    facts = daily_facts(db_conn, emp_id, day)
    assert facts["total_seconds"] == 7200
    assert facts["work_seconds"] == 5400
    assert facts["other_seconds"] == 1800
    assert facts["work_share_pct"] == 75
    assert facts["total_formatted"] == "2 h 0 m"
    assert facts["work_formatted"] == "1 h 30 m"
    assert facts["other_formatted"] == "0 h 30 m"
    assert facts["work_share_formatted"] == "75%"

    text = render_report_text(facts, "Alice spent 1 h 30 m on work sites. Total time was 2 h 0 m.")
    assert "Daily Report: Alice (2026-12-16)" in text
    assert "superannotate.com: 1 h 30 m" in text
    assert "youtube.com: 0 h 30 m" in text
    assert "Summary:" in text


def test_classification_at_generation_time(db_conn):
    day = date(2026, 12, 16)
    emp_id, role_id = _seed_employee_with_usage(db_conn, day)

    llm = FakeLLM(["Alice spent 1 h 30 m on work sites. Total time was 2 h 0 m."])
    r1 = generate_daily_report(db_conn, emp_id, day, llm_client=llm, narrative_enabled=True)
    rep1 = get_report(db_conn, r1)
    assert rep1["facts"]["work_share_pct"] == 75

    # Add youtube.com as a work site for the role and regenerate
    with db_conn.cursor() as cur:
        cur.execute(
            "INSERT INTO work_sites (role_id, domain) VALUES (%s, 'youtube.com')",
            (role_id,),
        )
    db_conn.commit()

    llm2 = FakeLLM(["Alice spent 2 h 0 m on work sites. Total time was 2 h 0 m."])
    r2 = generate_daily_report(db_conn, emp_id, day, llm_client=llm2, narrative_enabled=True)
    assert r2 == r1
    rep2 = get_report(db_conn, r2)
    assert rep2["facts"]["work_share_pct"] == 100


def test_validator_rules():
    facts_text = "Daily Report: Alice (2026-12-16)\nTotal: 2 h 0 m\nWork sites: 1 h 30 m (75%)"

    assert validate_narrative(
        "Alice logged 2 h 0 m in total. Work sites accounted for 1 h 30 m.",
        facts_text,
    )
    # Invented number rejected
    assert not validate_narrative(
        "Alice logged 99 h 0 m in total. Work sites accounted for 1 h 30 m.",
        facts_text,
    )
    # Banned evaluative word rejected
    assert not validate_narrative(
        "Alice was very productive for 2 h 0 m. Work sites were 1 h 30 m.",
        facts_text,
    )
    # Heading or list rejected
    assert not validate_narrative(
        "# Summary\nAlice logged 2 h 0 m. Work sites were 1 h 30 m.",
        facts_text,
    )
    # Single sentence rejected
    assert not validate_narrative("Alice logged 2 h 0 m.", facts_text)


def test_narrative_fallbacks_with_fake_llm(db_conn):
    day = date(2026, 12, 16)
    emp_id, _ = _seed_employee_with_usage(db_conn, day)
    facts = daily_facts(db_conn, emp_id, day)

    # ok
    text, status = generate_narrative(
        facts,
        FakeLLM(["Alice logged 2 h 0 m total. Work sites were 1 h 30 m."]),
        enabled=True,
    )
    assert status == "ok"
    assert text is not None

    # skipped_invalid after 1 retry
    bad_llm = FakeLLM(["Alice was productive.", "Alice had 999 hours."])
    text, status = generate_narrative(facts, bad_llm, enabled=True)
    assert status == "skipped_invalid"
    assert text is None
    assert len(bad_llm.calls) == 2

    # unavailable
    text, status = generate_narrative(
        facts,
        FakeLLM([OllamaUnavailableError("down")]),
        enabled=True,
    )
    assert status == "unavailable"
    assert text is None

    # disabled
    text, status = generate_narrative(
        facts,
        FakeLLM(["Should not be called."]),
        enabled=False,
    )
    assert status == "disabled"
    assert text is None


def test_scheduler_job_idempotence(db_conn):
    today = date(2026, 12, 17)
    yesterday = date(2026, 12, 16)
    _seed_employee_with_usage(db_conn, yesterday)

    tz = ZoneInfo(settings.TIMEZONE)
    now_after_both = datetime(2026, 12, 17, 18, 5, tzinfo=tz)

    llm = FakeLLM(["Alice logged 2 h 0 m total. Work sites were 1 h 30 m."])
    ran1 = run_scheduled_jobs_once(db_conn, now_after_both, llm_client=llm)
    assert set(ran1) == {"daily_report", "daily_refresh"}

    # Second run on same day must be idempotent
    ran2 = run_scheduled_jobs_once(db_conn, now_after_both, llm_client=llm)
    assert ran2 == []


def test_admin_reports_routes(client, db_conn):
    with db_conn.cursor() as cur:
        cur.execute(
            "INSERT INTO admins (username, password_hash) VALUES ('admin', %s)",
            (hash_password("secret123"),),
        )
    db_conn.commit()

    day = date(2026, 12, 16)
    emp_id, _ = _seed_employee_with_usage(db_conn, day)

    resp = client.post("/admin/login", data={"username": "admin", "password": "secret123"}, follow_redirects=False)
    assert resp.status_code == 303

    # Generate via POST (with NARRATIVE_ENABLED=false so no real Ollama call)
    old_enabled = settings.NARRATIVE_ENABLED
    settings.NARRATIVE_ENABLED = False
    try:
        gen_resp = client.post(
            "/admin/reports/generate",
            data={"day": day.isoformat(), "employee_id": str(emp_id)},
            follow_redirects=False,
        )
        assert gen_resp.status_code == 303
        location = gen_resp.headers["location"]
        assert location.startswith("/admin/reports/")

        detail_resp = client.get(location)
        assert detail_resp.status_code == 200
        assert "Daily Report: Alice (2026-12-16)" in detail_resp.text
        assert "disabled" in detail_resp.text

        list_resp = client.get("/admin/reports")
        assert list_resp.status_code == 200
        assert "Alice" in list_resp.text
    finally:
        settings.NARRATIVE_ENABLED = old_enabled
