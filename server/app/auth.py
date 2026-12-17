import secrets
from urllib.parse import urlparse

import bcrypt
import psycopg
from fastapi import Depends, HTTPException, Request

from app.db import get_conn


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))


def create_session(conn: psycopg.Connection, kind: str, user_id: int) -> str:
    session_id = secrets.token_urlsafe(32)
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO sessions (id, kind, user_id) VALUES (%s, %s, %s)",
            (session_id, kind, user_id),
        )
    conn.commit()
    return session_id


def get_session(conn: psycopg.Connection, session_id: str) -> dict | None:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT id, kind, user_id FROM sessions WHERE id = %s",
            (session_id,),
        )
        row = cur.fetchone()
    if row is None:
        return None
    return {"id": row[0], "kind": row[1], "user_id": row[2]}


def delete_session(conn: psycopg.Connection, session_id: str) -> None:
    with conn.cursor() as cur:
        cur.execute("DELETE FROM sessions WHERE id = %s", (session_id,))
    conn.commit()


def require_admin(
    request: Request,
    conn: psycopg.Connection = Depends(get_conn),
) -> dict:
    session_id = request.cookies.get("session_id")
    if not session_id:
        raise HTTPException(status_code=303, headers={"Location": "/admin/login"})
    session = get_session(conn, session_id)
    if session is None or session["kind"] != "admin":
        raise HTTPException(status_code=303, headers={"Location": "/admin/login"})
    return session


def require_employee(
    request: Request,
    conn: psycopg.Connection = Depends(get_conn),
) -> dict:
    session_id = request.cookies.get("session_id")
    if not session_id:
        raise HTTPException(status_code=303, headers={"Location": "/login"})
    session = get_session(conn, session_id)
    if session is None or session["kind"] != "employee":
        raise HTTPException(status_code=303, headers={"Location": "/login"})
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT e.id, e.name, e.role_id, r.name, e.revoked_at, e.left_at
            FROM employees e
            JOIN roles r ON r.id = e.role_id
            WHERE e.id = %s
            """,
            (session["user_id"],),
        )
        row = cur.fetchone()
    if row is None or row[4] is not None or row[5] is not None:
        delete_session(conn, session_id)
        raise HTTPException(status_code=303, headers={"Location": "/login"})
    return {"id": row[0], "name": row[1], "role_id": row[2], "role_name": row[3]}


def verify_origin(request: Request) -> None:
    host = request.headers.get("host") or request.url.netloc
    origin = request.headers.get("origin")
    if origin:
        parsed = urlparse(origin)
        if parsed.netloc != host:
            raise HTTPException(status_code=403, detail="Invalid origin")
        return
    referer = request.headers.get("referer")
    if referer:
        parsed = urlparse(referer)
        if parsed.netloc != host:
            raise HTTPException(status_code=403, detail="Invalid referer")
