from datetime import date
from typing import Any

import psycopg

from app.classify import is_work
from app.usage_queries import load_work_rules_by_role


def format_duration(seconds: int) -> str:
    """Format seconds as 'H h M m'."""
    total_mins = max(0, int(seconds)) // 60
    hours, mins = divmod(total_mins, 60)
    return f"{hours} h {mins} m"


def daily_facts(conn: psycopg.Connection, employee_id: int, day: date) -> dict[str, Any]:
    """Compute daily usage facts for an employee on a given day."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT e.name, e.role_id, COALESCE(r.name, '')
            FROM employees e
            LEFT JOIN roles r ON r.id = e.role_id
            WHERE e.id = %s
            """,
            (employee_id,),
        )
        emp_row = cur.fetchone()
        if emp_row is None:
            raise ValueError(f"Employee {employee_id} not found")
        employee_name, role_id, role_name = emp_row

        cur.execute(
            """
            SELECT host, SUM(seconds)::bigint AS total_seconds
            FROM site_usage
            WHERE employee_id = %s AND day = %s
            GROUP BY host
            ORDER BY total_seconds DESC, host ASC
            """,
            (employee_id, day),
        )
        host_rows = cur.fetchall()

    global_rules, role_rules = load_work_rules_by_role(conn)
    rules = list(global_rules)
    if role_id is not None:
        rules.extend(role_rules.get(role_id, []))

    work_seconds = 0
    other_seconds = 0
    sites: list[dict[str, Any]] = []

    for host, sec in host_rows:
        sec_int = int(sec)
        group = "Work" if is_work(host, rules) else "Other"
        if group == "Work":
            work_seconds += sec_int
        else:
            other_seconds += sec_int
        sites.append(
            {
                "host": host,
                "seconds": sec_int,
                "formatted": format_duration(sec_int),
                "group": group,
            }
        )

    total_seconds = work_seconds + other_seconds
    work_share_pct = round((work_seconds * 100) / total_seconds) if total_seconds > 0 else 0

    return {
        "employee_id": employee_id,
        "employee_name": employee_name,
        "role_name": role_name,
        "day": day.isoformat(),
        "total_seconds": total_seconds,
        "work_seconds": work_seconds,
        "other_seconds": other_seconds,
        "work_share_pct": work_share_pct,
        "total_formatted": format_duration(total_seconds),
        "work_formatted": format_duration(work_seconds),
        "other_formatted": format_duration(other_seconds),
        "work_share_formatted": f"{work_share_pct}%",
        "sites": sites,
    }
