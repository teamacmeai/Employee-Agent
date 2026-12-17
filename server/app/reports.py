import calendar
from datetime import date, datetime, time, timedelta
import json
from typing import Any

import psycopg

from app.clients.ollama import OllamaClient
from app.config import settings
from app.facts import daily_facts, monthly_facts, range_facts
from app.narrative import LLMClient, generate_narrative


def upsert_report(
    conn: psycopg.Connection,
    *,
    employee_id: int,
    kind: str,
    period_start: date,
    period_end: date,
    facts: dict[str, Any],
    narrative: str | None,
    narrative_status: str,
    model: str,
) -> int:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO reports (
                employee_id, kind, period_start, period_end,
                facts, narrative, narrative_status, model, generated_at
            )
            VALUES (%s, %s, %s, %s, %s::jsonb, %s, %s, %s, now())
            ON CONFLICT (employee_id, kind, period_start, period_end)
            DO UPDATE SET
                facts = EXCLUDED.facts,
                narrative = EXCLUDED.narrative,
                narrative_status = EXCLUDED.narrative_status,
                model = EXCLUDED.model,
                generated_at = now()
            RETURNING id
            """,
            (
                employee_id,
                kind,
                period_start,
                period_end,
                json.dumps(facts),
                narrative,
                narrative_status,
                model,
            ),
        )
        row = cur.fetchone()
    conn.commit()
    return int(row[0])


def generate_daily_report(
    conn: psycopg.Connection,
    employee_id: int,
    day: date,
    *,
    llm_client: LLMClient | None = None,
    narrative_enabled: bool | None = None,
    model: str | None = None,
) -> int:
    facts = daily_facts(conn, employee_id, day)
    enabled = settings.NARRATIVE_ENABLED if narrative_enabled is None else narrative_enabled
    model_name = model or settings.OLLAMA_MODEL
    client = llm_client if llm_client is not None else OllamaClient(model=model_name)

    narrative, status = generate_narrative(facts, client, enabled=enabled)
    return upsert_report(
        conn,
        employee_id=employee_id,
        kind="daily",
        period_start=day,
        period_end=day,
        facts=facts,
        narrative=narrative,
        narrative_status=status,
        model=model_name,
    )


def generate_daily_reports_for_day(
    conn: psycopg.Connection,
    day: date,
    *,
    llm_client: LLMClient | None = None,
    narrative_enabled: bool | None = None,
    model: str | None = None,
) -> list[int]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT DISTINCT employee_id
            FROM site_usage
            WHERE day = %s
            ORDER BY employee_id
            """,
            (day,),
        )
        emp_ids = [int(r[0]) for r in cur.fetchall()]

    report_ids: list[int] = []
    for emp_id in emp_ids:
        report_ids.append(
            generate_daily_report(
                conn,
                emp_id,
                day,
                llm_client=llm_client,
                narrative_enabled=narrative_enabled,
                model=model,
            )
        )
    return report_ids


def generate_monthly_report(
    conn: psycopg.Connection,
    employee_id: int,
    year: int,
    month: int,
    *,
    llm_client: LLMClient | None = None,
    narrative_enabled: bool | None = None,
    model: str | None = None,
) -> int:
    facts = monthly_facts(conn, employee_id, year, month)
    enabled = settings.NARRATIVE_ENABLED if narrative_enabled is None else narrative_enabled
    model_name = model or settings.OLLAMA_MODEL
    client = llm_client if llm_client is not None else OllamaClient(model=model_name)

    narrative, status = generate_narrative(facts, client, enabled=enabled)
    last_day = calendar.monthrange(year, month)[1]
    return upsert_report(
        conn,
        employee_id=employee_id,
        kind="monthly",
        period_start=date(year, month, 1),
        period_end=date(year, month, last_day),
        facts=facts,
        narrative=narrative,
        narrative_status=status,
        model=model_name,
    )


def generate_monthly_reports_for_month(
    conn: psycopg.Connection,
    year: int,
    month: int,
    *,
    llm_client: LLMClient | None = None,
    narrative_enabled: bool | None = None,
    model: str | None = None,
) -> list[int]:
    last_day = calendar.monthrange(year, month)[1]
    start = date(year, month, 1)
    end = date(year, month, last_day)
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT DISTINCT employee_id
            FROM site_usage
            WHERE day >= %s AND day <= %s
            ORDER BY employee_id
            """,
            (start, end),
        )
        emp_ids = [int(r[0]) for r in cur.fetchall()]

    return [
        generate_monthly_report(
            conn,
            emp_id,
            year,
            month,
            llm_client=llm_client,
            narrative_enabled=narrative_enabled,
            model=model,
        )
        for emp_id in emp_ids
    ]


def generate_range_report(
    conn: psycopg.Connection,
    employee_id: int,
    start: date,
    end: date,
    *,
    llm_client: LLMClient | None = None,
    narrative_enabled: bool | None = None,
    model: str | None = None,
) -> int:
    facts = range_facts(conn, employee_id, start, end)
    enabled = settings.NARRATIVE_ENABLED if narrative_enabled is None else narrative_enabled
    model_name = model or settings.OLLAMA_MODEL
    client = llm_client if llm_client is not None else OllamaClient(model=model_name)

    narrative, status = generate_narrative(facts, client, enabled=enabled)
    return upsert_report(
        conn,
        employee_id=employee_id,
        kind="range",
        period_start=start,
        period_end=end,
        facts=facts,
        narrative=narrative,
        narrative_status=status,
        model=model_name,
    )


def generate_range_reports_for_range(
    conn: psycopg.Connection,
    start: date,
    end: date,
    *,
    llm_client: LLMClient | None = None,
    narrative_enabled: bool | None = None,
    model: str | None = None,
) -> list[int]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT DISTINCT employee_id
            FROM site_usage
            WHERE day >= %s AND day <= %s
            ORDER BY employee_id
            """,
            (start, end),
        )
        emp_ids = [int(r[0]) for r in cur.fetchall()]

    return [
        generate_range_report(
            conn,
            emp_id,
            start,
            end,
            llm_client=llm_client,
            narrative_enabled=narrative_enabled,
            model=model,
        )
        for emp_id in emp_ids
    ]


def try_claim_job_run(conn: psycopg.Connection, name: str, run_date: date) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO job_runs (name, run_date)
            VALUES (%s, %s)
            ON CONFLICT (name, run_date) DO NOTHING
            RETURNING name
            """,
            (name, run_date),
        )
        claimed = cur.fetchone() is not None
    conn.commit()
    return claimed


def _parse_hhmm(value: str) -> time:
    parts = value.strip().split(":")
    return time(int(parts[0]), int(parts[1]))


def run_scheduled_jobs_once(
    conn: psycopg.Connection,
    now_local: datetime,
    *,
    llm_client: LLMClient | None = None,
) -> list[str]:
    ran: list[str] = []
    today = now_local.date()
    current_t = now_local.time()

    if current_t >= _parse_hhmm(settings.REPORT_TIME):
        if try_claim_job_run(conn, "daily_report", today):
            generate_daily_reports_for_day(conn, today, llm_client=llm_client)
            ran.append("daily_report")

    if current_t >= _parse_hhmm(settings.REFRESH_TIME):
        if try_claim_job_run(conn, "daily_refresh", today):
            generate_daily_reports_for_day(
                conn, today - timedelta(days=1), llm_client=llm_client
            )
            ran.append("daily_refresh")

        if today.day == 1 and try_claim_job_run(conn, "monthly_report", today):
            prev_year, prev_month = (
                (today.year - 1, 12) if today.month == 1 else (today.year, today.month - 1)
            )
            generate_monthly_reports_for_month(
                conn, prev_year, prev_month, llm_client=llm_client
            )
            ran.append("monthly_report")

    return ran


def query_reports(
    conn: psycopg.Connection,
    *,
    employee_id: int | None = None,
    kind: str = "",
    date_from: date | None = None,
    date_to: date | None = None,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []

    if employee_id is not None:
        clauses.append("r.employee_id = %s")
        params.append(employee_id)
    if kind in ("daily", "monthly", "range"):
        clauses.append("r.kind = %s")
        params.append(kind)
    if date_from is not None:
        clauses.append("r.period_start >= %s")
        params.append(date_from)
    if date_to is not None:
        clauses.append("r.period_end <= %s")
        params.append(date_to)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"""
        SELECT r.id, r.employee_id, e.name, r.kind, r.period_start, r.period_end,
               r.facts, r.narrative_status, r.model, r.generated_at
        FROM reports r
        JOIN employees e ON e.id = r.employee_id
        {where_sql}
        ORDER BY r.period_start DESC, r.generated_at DESC, r.id DESC
        LIMIT 500
    """
    with conn.cursor() as cur:
        cur.execute(sql, params)
        rows = cur.fetchall()

    return [
        {
            "id": int(r[0]),
            "employee_id": int(r[1]),
            "employee_name": r[2],
            "kind": r[3],
            "period_start": r[4],
            "period_end": r[5],
            "facts": r[6],
            "narrative_status": r[7],
            "model": r[8],
            "generated_at": r[9],
        }
        for r in rows
    ]


def get_report(conn: psycopg.Connection, report_id: int) -> dict[str, Any] | None:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT r.id, r.employee_id, e.name, r.kind, r.period_start, r.period_end,
                   r.facts, r.narrative, r.narrative_status, r.model, r.generated_at
            FROM reports r
            JOIN employees e ON e.id = r.employee_id
            WHERE r.id = %s
            """,
            (report_id,),
        )
        r = cur.fetchone()
    if r is None:
        return None
    return {
        "id": int(r[0]),
        "employee_id": int(r[1]),
        "employee_name": r[2],
        "kind": r[3],
        "period_start": r[4],
        "period_end": r[5],
        "facts": r[6],
        "narrative": r[7],
        "narrative_status": r[8],
        "model": r[9],
        "generated_at": r[10],
    }
