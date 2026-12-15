from datetime import date, timedelta
from pathlib import Path

import psycopg
from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, Response
from fastapi.templating import Jinja2Templates

from app.auth import require_admin
from app.db import get_conn
from app.usage_queries import query_usage, render_usage_csv

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))
templates.env.autoescape = True


def _parse_date(value: str | None, default: date) -> date:
    if not value:
        return default
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        return default


def _parse_int(value: str | None) -> int | None:
    if not value or not value.strip():
        return None
    try:
        return int(value.strip())
    except ValueError:
        return None


@router.get("/admin/usage", response_class=HTMLResponse)
def admin_usage_page(
    request: Request,
    date_from: str | None = None,
    date_to: str | None = None,
    role_id: str | None = None,
    employee_id: str | None = None,
    site: str = "",
    group: str = "all",
    min_minutes: str | None = None,
    sort: str = "time",
    format: str | None = None,
    _admin: dict = Depends(require_admin),
    conn: psycopg.Connection = Depends(get_conn),
):
    today = date.today()
    d_from = _parse_date(date_from, today - timedelta(days=6))
    d_to = _parse_date(date_to, today)
    r_id = _parse_int(role_id)
    e_id = _parse_int(employee_id)
    min_mins = max(0, _parse_int(min_minutes) or 0)
    grp = group if group in ("all", "work", "other") else "all"
    srt = sort if sort in ("time", "day") else "time"

    result = query_usage(
        conn,
        date_from=d_from,
        date_to=d_to,
        role_id=r_id,
        employee_id=e_id,
        site_contains=site,
        group=grp,
        min_minutes=min_mins,
        sort=srt,
    )

    if format == "csv":
        csv_text = render_usage_csv(result["rows"])
        return Response(
            content=csv_text,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="usage.csv"'},
        )

    with conn.cursor() as cur:
        cur.execute("SELECT id, name FROM roles ORDER BY name ASC")
        roles = [{"id": row[0], "name": row[1]} for row in cur.fetchall()]
        cur.execute("SELECT id, name FROM employees ORDER BY name ASC")
        employees = [{"id": row[0], "name": row[1]} for row in cur.fetchall()]

    return templates.TemplateResponse(
        request,
        "usage.html",
        {
            "roles": roles,
            "employees": employees,
            "filters": {
                "date_from": d_from.isoformat(),
                "date_to": d_to.isoformat(),
                "role_id": r_id,
                "employee_id": e_id,
                "site": site,
                "group": grp,
                "min_minutes": min_mins,
                "sort": srt,
            },
            "result": result,
        },
    )
