import csv
from datetime import date
import io
from typing import Any

import psycopg

from app.classify import is_work

MAX_USAGE_ROWS = 1000
_CSV_DANGEROUS_PREFIXES = ("=", "+", "-", "@")


def format_hm(seconds: int) -> str:
    total_mins = max(0, int(seconds)) // 60
    hours, mins = divmod(total_mins, 60)
    return f"{hours}h {mins}m"


def csv_safe_cell(value: Any) -> str:
    text = "" if value is None else str(value)
    if text.startswith(_CSV_DANGEROUS_PREFIXES):
        return "'" + text
    return text


def load_work_rules_by_role(conn: psycopg.Connection) -> tuple[list[str], dict[int, list[str]]]:
    global_rules: list[str] = []
    role_rules: dict[int, list[str]] = {}
    with conn.cursor() as cur:
        cur.execute("SELECT role_id, domain FROM work_sites")
        for role_id, domain in cur.fetchall():
            if role_id is None:
                global_rules.append(domain)
            else:
                role_rules.setdefault(role_id, []).append(domain)
    return global_rules, role_rules


def query_usage(
    conn: psycopg.Connection,
    *,
    date_from: date,
    date_to: date,
    role_id: int | None = None,
    employee_id: int | None = None,
    site_contains: str = "",
    group: str = "all",
    min_minutes: int = 0,
    sort: str = "time",
) -> dict[str, Any]:
    global_rules, role_rules = load_work_rules_by_role(conn)

    clauses = ["su.day >= %s", "su.day <= %s"]
    params: list[Any] = [date_from, date_to]

    if role_id is not None:
        clauses.append("e.role_id = %s")
        params.append(role_id)
    if employee_id is not None:
        clauses.append("e.id = %s")
        params.append(employee_id)

    site_term = site_contains.strip().lower()
    if site_term:
        clauses.append("su.host ILIKE %s")
        params.append(f"%{site_term}%")

    having_sql = ""
    if min_minutes > 0:
        having_sql = "HAVING SUM(su.seconds) >= %s"
        params.append(min_minutes * 60)

    order_sql = "su.day DESC, total_seconds DESC" if sort == "day" else "total_seconds DESC, su.day DESC"
    where_sql = " AND ".join(clauses)

    sql = f"""
        SELECT
            e.id,
            e.name,
            e.role_id,
            COALESCE(r.name, 'Unassigned') AS role_name,
            su.day,
            su.host,
            SUM(su.seconds) AS total_seconds
        FROM site_usage su
        JOIN employees e ON e.id = su.employee_id
        LEFT JOIN roles r ON r.id = e.role_id
        WHERE {where_sql}
        GROUP BY e.id, e.name, e.role_id, r.name, su.day, su.host
        {having_sql}
        ORDER BY {order_sql}, e.name ASC, su.host ASC
    """

    with conn.cursor() as cur:
        cur.execute(sql, params)
        raw_rows = cur.fetchall()

    filtered_rows: list[dict[str, Any]] = []
    total_seconds = 0
    site_totals: dict[str, dict[str, Any]] = {}
    emp_totals: dict[int, dict[str, Any]] = {}

    for emp_id, emp_name, emp_role_id, role_name, day, domain, seconds in raw_rows:
        rules = global_rules + role_rules.get(emp_role_id, []) if emp_role_id else global_rules
        work = is_work(domain, rules)
        row_group = "work" if work else "other"
        if group in ("work", "other") and row_group != group:
            continue

        row = {
            "employee_id": emp_id,
            "employee_name": emp_name,
            "role_name": role_name,
            "day": day,
            "site": domain,
            "seconds": seconds,
            "time_hm": format_hm(seconds),
            "group": "Work" if work else "Other",
        }
        filtered_rows.append(row)
        total_seconds += seconds

        site_entry = site_totals.setdefault(
            domain,
            {"site": domain, "seconds": 0, "group": "Work" if work else "Other"},
        )
        site_entry["seconds"] += seconds

        emp_entry = emp_totals.setdefault(
            emp_id,
            {
                "employee_name": emp_name,
                "role_name": role_name,
                "work_seconds": 0,
                "other_seconds": 0,
                "total_seconds": 0,
            },
        )
        if work:
            emp_entry["work_seconds"] += seconds
        else:
            emp_entry["other_seconds"] += seconds
        emp_entry["total_seconds"] += seconds

    by_site = sorted(site_totals.values(), key=lambda x: (-x["seconds"], x["site"]))[:20]
    for item in by_site:
        item["time_hm"] = format_hm(item["seconds"])

    by_employee = sorted(emp_totals.values(), key=lambda x: (-x["total_seconds"], x["employee_name"]))
    for item in by_employee:
        item["work_hm"] = format_hm(item["work_seconds"])
        item["other_hm"] = format_hm(item["other_seconds"])
        item["total_hm"] = format_hm(item["total_seconds"])

    truncated = len(filtered_rows) > MAX_USAGE_ROWS
    return {
        "rows": filtered_rows[:MAX_USAGE_ROWS],
        "truncated": truncated,
        "total_rows": len(filtered_rows),
        "total_seconds": total_seconds,
        "total_hm": format_hm(total_seconds),
        "by_site": by_site,
        "by_employee": by_employee,
    }


def render_usage_csv(rows: list[dict[str, Any]]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Employee", "Role", "Day", "Site", "Time", "Group"])
    for r in rows:
        writer.writerow([
            csv_safe_cell(r["employee_name"]),
            csv_safe_cell(r["role_name"]),
            csv_safe_cell(r["day"].isoformat() if hasattr(r["day"], "isoformat") else r["day"]),
            csv_safe_cell(r["site"]),
            csv_safe_cell(r["time_hm"]),
            csv_safe_cell(r["group"]),
        ])
    return buf.getvalue()


def query_today_dashboard(conn: psycopg.Connection, today: date) -> list[dict[str, Any]]:
    global_rules, role_rules = load_work_rules_by_role(conn)

    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT e.id, e.name, e.role_id, COALESCE(r.name, 'Unassigned'), e.last_upload_at
            FROM employees e
            LEFT JOIN roles r ON r.id = e.role_id
            WHERE e.left_at IS NULL
            ORDER BY e.name ASC
            """
        )
        employees = cur.fetchall()

        cur.execute(
            """
            SELECT employee_id, host, SUM(seconds)
            FROM site_usage
            WHERE day = %s
            GROUP BY employee_id, host
            """,
            (today,),
        )
        usage_rows = cur.fetchall()

    emp_usage: dict[int, list[tuple[str, int]]] = {}
    for emp_id, domain, seconds in usage_rows:
        emp_usage.setdefault(emp_id, []).append((domain, seconds))

    dashboard: list[dict[str, Any]] = []
    for emp_id, name, role_id, role_name, last_upload_at in employees:
        rules = global_rules + role_rules.get(role_id, []) if role_id else global_rules
        work_sec = 0
        other_sec = 0
        for domain, seconds in emp_usage.get(emp_id, []):
            if is_work(domain, rules):
                work_sec += seconds
            else:
                other_sec += seconds
        uploaded_today = last_upload_at is not None and last_upload_at.date() == today
        dashboard.append({
            "employee_id": emp_id,
            "name": name,
            "role_name": role_name,
            "work_hm": format_hm(work_sec),
            "other_hm": format_hm(other_sec),
            "last_upload": last_upload_at.strftime("%Y-%m-%d %H:%M") if last_upload_at else "Never",
            "no_upload_today": not uploaded_today,
        })
    return dashboard


def query_employee_today(
    conn: psycopg.Connection,
    employee_id: int,
    role_id: int | None,
    today: date,
) -> dict[str, Any]:
    global_rules, role_rules = load_work_rules_by_role(conn)
    rules = global_rules + role_rules.get(role_id, []) if role_id else global_rules
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT host, SUM(seconds)::int AS total_seconds
            FROM site_usage
            WHERE employee_id = %s AND day = %s
            GROUP BY host
            ORDER BY total_seconds DESC, host ASC
            """,
            (employee_id, today),
        )
        rows = cur.fetchall()

    work_sites: list[dict[str, Any]] = []
    other_sites: list[dict[str, Any]] = []
    work_sec = 0
    other_sec = 0
    for host, sec in rows:
        entry = {"host": host, "seconds": sec, "hm": format_hm(sec)}
        if is_work(host, rules):
            work_sites.append(entry)
            work_sec += sec
        else:
            other_sites.append(entry)
            other_sec += sec

    total_sec = work_sec + other_sec
    return {
        "work_sites": work_sites,
        "other_sites": other_sites,
        "work_seconds": work_sec,
        "other_seconds": other_sec,
        "total_seconds": total_sec,
        "work_hm": format_hm(work_sec),
        "other_hm": format_hm(other_sec),
        "total_hm": format_hm(total_sec),
    }
