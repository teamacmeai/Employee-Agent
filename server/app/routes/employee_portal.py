from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import psycopg
from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.auth import (
    create_session,
    delete_session,
    require_employee,
    verify_origin,
)
from app.config import settings
from app.db import get_conn
from app.rate_limit import is_limited, record_failure
from app.render import render_report_text
from app.reports import get_report, query_reports
from app.usage import get_active_employee_by_code
from app.usage_queries import query_employee_today

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))
templates.env.autoescape = True


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.get("/login", response_class=HTMLResponse)
def employee_login_page(request: Request):
    return templates.TemplateResponse(request, "employee_login.html", {"error": None})


@router.post("/login")
def employee_login(
    request: Request,
    code: str = Form(""),
    conn: psycopg.Connection = Depends(get_conn),
):
    verify_origin(request)
    ip = _client_ip(request)
    retry_after = is_limited(ip)
    if retry_after is not None:
        return templates.TemplateResponse(
            request,
            "employee_login.html",
            {"error": "Too many attempts. Try again later."},
            status_code=429,
            headers={"Retry-After": str(retry_after)},
        )

    cleaned = code.strip()
    emp = get_active_employee_by_code(conn, cleaned) if cleaned else None
    if emp is None:
        record_failure(ip)
        return templates.TemplateResponse(
            request,
            "employee_login.html",
            {"error": "Invalid code"},
            status_code=401,
        )

    session_id = create_session(conn, "employee", emp[0])
    response = RedirectResponse(url="/today", status_code=303)
    response.set_cookie(
        key="session_id",
        value=session_id,
        httponly=True,
        samesite="strict",
    )
    return response


@router.post("/logout")
def employee_logout(
    request: Request,
    conn: psycopg.Connection = Depends(get_conn),
):
    verify_origin(request)
    session_id = request.cookies.get("session_id")
    if session_id:
        delete_session(conn, session_id)
    response = RedirectResponse(url="/login", status_code=303)
    response.delete_cookie(key="session_id")
    return response


@router.get("/")
def employee_root(_employee: dict = Depends(require_employee)):
    return RedirectResponse(url="/today", status_code=303)


@router.get("/today", response_class=HTMLResponse)
def employee_today_page(
    request: Request,
    employee: dict = Depends(require_employee),
    conn: psycopg.Connection = Depends(get_conn),
):
    today = datetime.now(ZoneInfo(settings.TIMEZONE)).date()
    data = query_employee_today(conn, employee["id"], employee["role_id"], today)
    return templates.TemplateResponse(
        request,
        "employee_today.html",
        {
            "employee": employee,
            "today": today.isoformat(),
            "data": data,
        },
    )


@router.get("/reports", response_class=HTMLResponse)
def employee_reports_page(
    request: Request,
    employee: dict = Depends(require_employee),
    conn: psycopg.Connection = Depends(get_conn),
):
    reports = query_reports(conn, employee_id=employee["id"])
    return templates.TemplateResponse(
        request,
        "employee_reports.html",
        {
            "employee": employee,
            "reports": reports,
        },
    )


@router.get("/reports/{report_id}", response_class=HTMLResponse)
def employee_report_detail_page(
    request: Request,
    report_id: int,
    employee: dict = Depends(require_employee),
    conn: psycopg.Connection = Depends(get_conn),
):
    report = get_report(conn, report_id)
    if report is None or report["employee_id"] != employee["id"]:
        raise HTTPException(status_code=404, detail="Report not found")
    rendered_text = render_report_text(report["facts"], report["narrative"])
    return templates.TemplateResponse(
        request,
        "employee_report_detail.html",
        {
            "employee": employee,
            "report": report,
            "rendered_text": rendered_text,
        },
    )
