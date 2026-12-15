from datetime import date
from pathlib import Path

import psycopg
from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.auth import (
    create_session,
    delete_session,
    require_admin,
    verify_origin,
    verify_password,
)
from app.db import get_conn
from app.usage_queries import query_today_dashboard

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))
templates.env.autoescape = True

_LOGIN_ERROR = "Invalid username or password"


@router.get("/admin/login", response_class=HTMLResponse)
def admin_login_page(request: Request):
    return templates.TemplateResponse(request, "login.html", {"error": None})


@router.post("/admin/login")
def admin_login(
    request: Request,
    username: str = Form(""),
    password: str = Form(""),
    conn: psycopg.Connection = Depends(get_conn),
):
    verify_origin(request)
    uname = username.strip().lower()
    with conn.cursor() as cur:
        cur.execute(
            "SELECT id, password_hash FROM admins WHERE username = %s",
            (uname,),
        )
        row = cur.fetchone()

    if row is None or not verify_password(password, row[1]):
        return templates.TemplateResponse(
            request,
            "login.html",
            {"error": _LOGIN_ERROR},
            status_code=401,
        )

    session_id = create_session(conn, "admin", row[0])
    response = RedirectResponse(url="/admin", status_code=303)
    response.set_cookie(
        key="session_id",
        value=session_id,
        httponly=True,
        samesite="strict",
        path="/",
    )
    return response


@router.post("/admin/logout")
def admin_logout(
    request: Request,
    conn: psycopg.Connection = Depends(get_conn),
):
    verify_origin(request)
    session_id = request.cookies.get("session_id")
    if session_id:
        delete_session(conn, session_id)
    response = RedirectResponse(url="/admin/login", status_code=303)
    response.delete_cookie(key="session_id", path="/")
    return response


@router.get("/admin", response_class=HTMLResponse)
def admin_home(
    request: Request,
    _admin: dict = Depends(require_admin),
    conn: psycopg.Connection = Depends(get_conn),
):
    today = date.today()
    dashboard_rows = query_today_dashboard(conn, today)
    return templates.TemplateResponse(
        request,
        "admin_home.html",
        {"today": today.isoformat(), "dashboard_rows": dashboard_rows},
    )
