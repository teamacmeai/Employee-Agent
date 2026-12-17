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


def test_monthly_facts_partial_empty_and_leap_year(db_conn):
    from app.facts import monthly_facts

    emp_id, _ = _seed_employee_with_usage(db_conn, date(2024, 2, 29))
    # Empty month
    empty = monthly_facts(db_conn, emp_id, 2024, 1)
    assert empty["total_seconds"] == 0
    assert empty["active_days"] == 0
    assert empty["avg_active_day_seconds"] == 0
    assert len(empty["days"]) == 31
    assert empty["prev_month"]["has_prev_data"] is False

    # Leap year Feb 2024 (29 days) with partial usage on Feb 29 (7200s from seed)
    feb = monthly_facts(db_conn, emp_id, 2024, 2)
    assert len(feb["days"]) == 29
    assert feb["active_days"] == 1
    assert feb["total_seconds"] == 7200
    assert feb["avg_active_day_seconds"] == 7200
    assert feb["prev_month"]["has_prev_data"] is False


def test_monthly_facts_prev_month_comparison(db_conn):
    from app.facts import monthly_facts

    emp_id, _ = _seed_employee_with_usage(db_conn, date(2025, 2, 10))
    with db_conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO site_usage (employee_id, install_id, day, host, seconds)
            VALUES
              (%s, 'inst-1', '2025-03-05', 'superannotate.com', 7200),
              (%s, 'inst-1', '2025-03-06', 'youtube.com', 3600)
            """,
            (emp_id, emp_id),
        )
    db_conn.commit()

    mar = monthly_facts(db_conn, emp_id, 2025, 3)
    assert mar["total_seconds"] == 10800
    assert mar["active_days"] == 2
    assert mar["prev_month"]["has_prev_data"] is True
    assert mar["prev_month"]["total_diff_seconds"] == 3600
    assert mar["prev_month"]["work_diff_seconds"] == 1800
    assert mar["prev_month"]["other_diff_seconds"] == 1800


def test_range_facts_boundaries_and_top15(db_conn):
    from app.facts import range_facts

    emp_id, _ = _seed_employee_with_usage(db_conn, date(2025, 4, 1))
    with db_conn.cursor() as cur:
        # 16 sites inside range [2025-04-02, 2025-04-04]
        for i in range(16):
            cur.execute(
                "INSERT INTO site_usage (employee_id, install_id, day, host, seconds) VALUES (%s, 'inst-1', '2025-04-02', %s, %s)",
                (emp_id, f"site{i:02d}.com", (20 - i) * 60),
            )
    db_conn.commit()

    facts = range_facts(db_conn, emp_id, date(2025, 4, 2), date(2025, 4, 4))
    assert len(facts["days"]) == 3
    assert facts["active_days"] == 1
    assert len(facts["top_sites"]) == 15
    assert all(s["host"] != "superannotate.com" for s in facts["top_sites"])
    assert facts["days"][0]["top_site"] == "site00.com"


def test_monthly_and_range_regeneration_idempotent(db_conn):
    from app.reports import generate_monthly_report, generate_range_report

    emp_id, _ = _seed_employee_with_usage(db_conn, date(2025, 5, 1))
    fake = FakeLLM(["Total time was 2 h 0 m. Active days: 1."])

    m1 = generate_monthly_report(db_conn, emp_id, 2025, 5, llm_client=fake, narrative_enabled=True)
    m2 = generate_monthly_report(db_conn, emp_id, 2025, 5, llm_client=fake, narrative_enabled=True)
    assert m1 == m2

    r1 = generate_range_report(db_conn, emp_id, date(2025, 5, 1), date(2025, 5, 7), llm_client=fake, narrative_enabled=True)
    r2 = generate_range_report(db_conn, emp_id, date(2025, 5, 1), date(2025, 5, 7), llm_client=fake, narrative_enabled=True)
    assert r1 == r2


def test_scheduler_runs_monthly_report_on_first(db_conn):
    from app.reports import query_reports

    emp_id, _ = _seed_employee_with_usage(db_conn, date(2025, 5, 15))

    old_enabled = settings.NARRATIVE_ENABLED
    settings.NARRATIVE_ENABLED = False
    try:
        now_first = datetime(2025, 6, 1, 9, 5, tzinfo=ZoneInfo(settings.TIMEZONE))
        ran1 = run_scheduled_jobs_once(db_conn, now_first)
        assert "monthly_report" in ran1
        ran2 = run_scheduled_jobs_once(db_conn, now_first)
        assert "monthly_report" not in ran2

        monthly_reports = query_reports(db_conn, employee_id=emp_id, kind="monthly")
        assert len(monthly_reports) == 1
        assert monthly_reports[0]["period_start"] == date(2025, 5, 1)
    finally:
        settings.NARRATIVE_ENABLED = old_enabled


def test_admin_generate_monthly_and_range_routes(client, db_conn):
    emp_id, _ = _seed_employee_with_usage(db_conn, date(2025, 6, 10))
    with db_conn.cursor() as cur:
        cur.execute(
            "INSERT INTO admins (username, password_hash) VALUES ('admin', %s)",
            (hash_password("secret123"),),
        )
    db_conn.commit()

    client.post(
        "/admin/login",
        data={"username": "admin", "password": "secret123"},
        follow_redirects=False,
    )

    old_enabled = settings.NARRATIVE_ENABLED
    settings.NARRATIVE_ENABLED = False
    try:
        res_m = client.post(
            "/admin/reports/generate-monthly",
            data={"month": "2025-06", "employee_id": str(emp_id)},
            follow_redirects=False,
        )
        assert res_m.status_code == 303
        assert res_m.headers["location"].startswith("/admin/reports/")

        res_r = client.post(
            "/admin/reports/generate-range",
            data={"start": "2025-06-01", "end": "2025-06-15", "employee_id": str(emp_id)},
            follow_redirects=False,
        )
        assert res_r.status_code == 303
        assert res_r.headers["location"].startswith("/admin/reports/")
    finally:
        settings.NARRATIVE_ENABLED = old_enabled
