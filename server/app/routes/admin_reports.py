from datetime import date, datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
import psycopg

from app.auth import require_admin, verify_origin
from app.config import settings
from app.db import get_conn
from app.render import render_report_text
from app.reports import (
    generate_daily_report,
    generate_daily_reports_for_day,
    get_report,
    query_reports,
)

router = APIRouter(prefix="/admin")
templates = Jinja2Templates(directory="app/templates")


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _parse_int(value: str | None) -> int | None:
    if not value:
        return None
    try:
        return int(value)
    except ValueError:
        return None


@router.get("/reports", response_class=HTMLResponse)
def reports_list_page(
    request: Request,
    employee_id: str | None = None,
    kind: str = "",
    date_from: str | None = None,
    date_to: str | None = None,
    _admin=Depends(require_admin),
    conn: psycopg.Connection = Depends(get_conn),
):
    emp_id_val = _parse_int(employee_id)
    d_from = _parse_date(date_from)
    d_to = _parse_date(date_to)
    today = datetime.now(ZoneInfo(settings.TIMEZONE)).date()

    reports = query_reports(
        conn,
        employee_id=emp_id_val,
        kind=kind,
        date_from=d_from,
        date_to=d_to,
    )
    with conn.cursor() as cur:
        cur.execute("SELECT id, name FROM employees ORDER BY name")
        employees = [{"id": r[0], "name": r[1]} for r in cur.fetchall()]

    return templates.TemplateResponse(
        request,
        "reports.html",
        {
            "reports": reports,
            "employees": employees,
            "today": today.isoformat(),
            "filters": {
                "employee_id": emp_id_val,
                "kind": kind,
                "date_from": d_from.isoformat() if d_from else "",
                "date_to": d_to.isoformat() if d_to else "",
            },
        },
    )


@router.post("/reports/generate")
def generate_reports_action(
    request: Request,
    day: str = Form(...),
    employee_id: str = Form(""),
    _admin=Depends(require_admin),
    conn: psycopg.Connection = Depends(get_conn),
):
    verify_origin(request)
    target_day = _parse_date(day)
    if target_day is None:
        raise HTTPException(status_code=400, detail="Invalid date")

    emp_id_val = _parse_int(employee_id)
    if emp_id_val is not None:
        report_id = generate_daily_report(conn, emp_id_val, target_day)
        return RedirectResponse(url=f"/admin/reports/{report_id}", status_code=303)

    generate_daily_reports_for_day(conn, target_day)
    return RedirectResponse(url="/admin/reports", status_code=303)


@router.get("/reports/{report_id}", response_class=HTMLResponse)
def report_detail_page(
    request: Request,
    report_id: int,
    _admin=Depends(require_admin),
    conn: psycopg.Connection = Depends(get_conn),
):
    report = get_report(conn, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found")

    rendered_text = render_report_text(report["facts"], report["narrative"])
    return templates.TemplateResponse(
        request,
        "report_detail.html",
        {
            "report": report,
            "rendered_text": rendered_text,
        },
    )
