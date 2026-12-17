import calendar
from datetime import date, timedelta
from typing import Any

import psycopg

from app.classify import is_work
from app.usage_queries import load_work_rules_by_role


def format_duration(seconds: int) -> str:
    """Format seconds as 'H h M m'."""
    total_mins = max(0, int(seconds)) // 60
    hours, mins = divmod(total_mins, 60)
    return f"{hours} h {mins} m"


def format_signed_duration(seconds: int) -> str:
    """Format signed seconds as '+H h M m' or '-H h M m'."""
    sign = "+" if seconds >= 0 else "-"
    return f"{sign}{format_duration(abs(int(seconds)))}"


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


def _load_employee_and_rules(
    conn: psycopg.Connection, employee_id: int
) -> tuple[str, str, list[str]]:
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

    global_rules, role_rules = load_work_rules_by_role(conn)
    rules = list(global_rules)
    if role_id is not None:
        rules.extend(role_rules.get(role_id, []))
    return employee_name, role_name, rules


def range_facts(
    conn: psycopg.Connection, employee_id: int, start: date, end: date
) -> dict[str, Any]:
    """Compute usage facts for an employee across an inclusive date range."""
    if start > end:
        raise ValueError("start must be <= end")

    employee_name, role_name, rules = _load_employee_and_rules(conn, employee_id)

    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT day, host, SUM(seconds)::bigint AS total_seconds
            FROM site_usage
            WHERE employee_id = %s AND day >= %s AND day <= %s
            GROUP BY day, host
            ORDER BY day ASC, total_seconds DESC, host ASC
            """,
            (employee_id, start, end),
        )
        rows = cur.fetchall()

    site_totals: dict[str, int] = {}
    day_buckets: dict[date, dict[str, int]] = {}
    work_seconds = 0
    other_seconds = 0

    for row_day, host, sec in rows:
        sec_int = int(sec)
        site_totals[host] = site_totals.get(host, 0) + sec_int
        day_buckets.setdefault(row_day, {})[host] = sec_int
        if is_work(host, rules):
            work_seconds += sec_int
        else:
            other_seconds += sec_int

    total_seconds = work_seconds + other_seconds
    work_share_pct = round((work_seconds * 100) / total_seconds) if total_seconds > 0 else 0

    active_days = sum(1 for hosts in day_buckets.values() if sum(hosts.values()) > 0)
    avg_active_day_seconds = round(total_seconds / active_days) if active_days > 0 else 0

    sorted_sites = sorted(site_totals.items(), key=lambda item: (-item[1], item[0]))[:15]
    top_sites = [
        {
            "host": host,
            "seconds": sec_int,
            "formatted": format_duration(sec_int),
            "group": "Work" if is_work(host, rules) else "Other",
        }
        for host, sec_int in sorted_sites
    ]

    days: list[dict[str, Any]] = []
    cur_day = start
    while cur_day <= end:
        hosts = day_buckets.get(cur_day, {})
        d_work = sum(s for h, s in hosts.items() if is_work(h, rules))
        d_other = sum(s for h, s in hosts.items() if not is_work(h, rules))
        d_total = d_work + d_other
        top_site = ""
        if hosts:
            top_site = min(hosts.items(), key=lambda item: (-item[1], item[0]))[0]
        days.append(
            {
                "day": cur_day.isoformat(),
                "total_seconds": d_total,
                "work_seconds": d_work,
                "other_seconds": d_other,
                "total_formatted": format_duration(d_total),
                "work_formatted": format_duration(d_work),
                "other_formatted": format_duration(d_other),
                "top_site": top_site,
            }
        )
        cur_day += timedelta(days=1)

    return {
        "kind": "range",
        "employee_id": employee_id,
        "employee_name": employee_name,
        "role_name": role_name,
        "period_start": start.isoformat(),
        "period_end": end.isoformat(),
        "total_seconds": total_seconds,
        "work_seconds": work_seconds,
        "other_seconds": other_seconds,
        "work_share_pct": work_share_pct,
        "total_formatted": format_duration(total_seconds),
        "work_formatted": format_duration(work_seconds),
        "other_formatted": format_duration(other_seconds),
        "work_share_formatted": f"{work_share_pct}%",
        "active_days": active_days,
        "avg_active_day_seconds": avg_active_day_seconds,
        "avg_active_day_formatted": format_duration(avg_active_day_seconds),
        "top_sites": top_sites,
        "days": days,
    }


def monthly_facts(conn: psycopg.Connection, employee_id: int, year: int, month: int) -> dict[str, Any]:
    """Compute monthly usage facts for an employee, including previous-month comparison."""
    last_day = calendar.monthrange(year, month)[1]
    start = date(year, month, 1)
    end = date(year, month, last_day)

    facts = range_facts(conn, employee_id, start, end)
    facts["kind"] = "monthly"
    facts["year"] = year
    facts["month"] = month
    facts["month_label"] = f"{year:04d}-{month:02d}"

    prev_year, prev_month = (year - 1, 12) if month == 1 else (year, month - 1)
    prev_last_day = calendar.monthrange(prev_year, prev_month)[1]
    prev_start = date(prev_year, prev_month, 1)
    prev_end = date(prev_year, prev_month, prev_last_day)

    _, _, rules = _load_employee_and_rules(conn, employee_id)
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT host, SUM(seconds)::bigint AS total_seconds
            FROM site_usage
            WHERE employee_id = %s AND day >= %s AND day <= %s
            GROUP BY host
            """,
            (employee_id, prev_start, prev_end),
        )
        prev_rows = cur.fetchall()

    prev_work = 0
    prev_other = 0
    for host, sec in prev_rows:
        sec_int = int(sec)
        if is_work(host, rules):
            prev_work += sec_int
        else:
            prev_other += sec_int
    prev_total = prev_work + prev_other

    if prev_total > 0:
        total_diff = facts["total_seconds"] - prev_total
        work_diff = facts["work_seconds"] - prev_work
        other_diff = facts["other_seconds"] - prev_other
        facts["prev_month"] = {
            "has_prev_data": True,
            "total_diff_seconds": total_diff,
            "work_diff_seconds": work_diff,
            "other_diff_seconds": other_diff,
            "total_diff_formatted": format_signed_duration(total_diff),
            "work_diff_formatted": format_signed_duration(work_diff),
            "other_diff_formatted": format_signed_duration(other_diff),
        }
    else:
        facts["prev_month"] = {"has_prev_data": False}

    return facts
