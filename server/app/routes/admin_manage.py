from pathlib import Path
import secrets

import psycopg
from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.auth import require_admin, verify_origin
from app.db import get_conn
from app.domains import normalize_domain

router = APIRouter(prefix="/admin", dependencies=[Depends(require_admin)])
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))
templates.env.autoescape = True


def _new_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def _employee_status(revoked_at, left_at) -> str:
    if left_at is not None:
        return "Left"
    if revoked_at is not None:
        return "Revoked"
    return "Active"


# --- Roles ---

def _load_roles(conn):
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT r.id, r.name, COUNT(e.id) AS emp_count
            FROM roles r
            LEFT JOIN employees e ON e.role_id = r.id
            GROUP BY r.id, r.name
            ORDER BY r.name
            """
        )
        return [{"id": row[0], "name": row[1], "emp_count": row[2]} for row in cur.fetchall()]


@router.get("/roles", response_class=HTMLResponse)
def roles_page(request: Request, conn: psycopg.Connection = Depends(get_conn)):
    roles = _load_roles(conn)
    return templates.TemplateResponse(request, "roles.html", {"roles": roles, "error": None})


@router.post("/roles", dependencies=[Depends(verify_origin)])
def create_role(
    request: Request,
    name: str = Form(...),
    conn: psycopg.Connection = Depends(get_conn),
):
    clean = name.strip()
    if not clean:
        roles = _load_roles(conn)
        return templates.TemplateResponse(
            request, "roles.html", {"roles": roles, "error": "Role name is required."}
        )
    try:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO roles (name) VALUES (%s)", (clean,))
        conn.commit()
    except psycopg.errors.UniqueViolation:
        conn.rollback()
        roles = _load_roles(conn)
        return templates.TemplateResponse(
            request, "roles.html", {"roles": roles, "error": "Role already exists."}
        )
    return RedirectResponse("/admin/roles", status_code=303)


@router.post("/roles/{role_id}/delete", dependencies=[Depends(verify_origin)])
def delete_role(
    request: Request,
    role_id: int,
    conn: psycopg.Connection = Depends(get_conn),
):
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM employees WHERE role_id = %s", (role_id,))
        count = cur.fetchone()[0]
        if count > 0:
            roles = _load_roles(conn)
            return templates.TemplateResponse(
                request,
                "roles.html",
                {"roles": roles, "error": "Cannot delete a role that has employees."},
            )
        cur.execute("DELETE FROM roles WHERE id = %s", (role_id,))
    conn.commit()
    return RedirectResponse("/admin/roles", status_code=303)


# --- Work sites ---

def _load_work_sites(conn):
    with conn.cursor() as cur:
        cur.execute("SELECT id, name FROM roles ORDER BY name")
        roles = [{"id": r[0], "name": r[1], "sites": []} for r in cur.fetchall()]
        by_id = {r["id"]: r for r in roles}
        all_roles_sites = []

        cur.execute("SELECT id, role_id, domain FROM work_sites ORDER BY domain")
        for site_id, role_id, domain in cur.fetchall():
            item = {"id": site_id, "domain": domain}
            if role_id is None:
                all_roles_sites.append(item)
            elif role_id in by_id:
                by_id[role_id]["sites"].append(item)
    return all_roles_sites, roles


@router.get("/work-sites", response_class=HTMLResponse)
def work_sites_page(request: Request, conn: psycopg.Connection = Depends(get_conn)):
    all_roles_sites, roles = _load_work_sites(conn)
    return templates.TemplateResponse(
        request,
        "work_sites.html",
        {"all_roles_sites": all_roles_sites, "roles": roles, "error": None},
    )


@router.post("/work-sites", dependencies=[Depends(verify_origin)])
def add_work_site(
    request: Request,
    domain: str = Form(...),
    role_id: str = Form(""),
    conn: psycopg.Connection = Depends(get_conn),
):
    try:
        clean_domain = normalize_domain(domain)
    except ValueError:
        all_roles_sites, roles = _load_work_sites(conn)
        return templates.TemplateResponse(
            request,
            "work_sites.html",
            {"all_roles_sites": all_roles_sites, "roles": roles, "error": "Invalid domain."},
        )

    target_role_id = int(role_id) if role_id.strip() else None
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO work_sites (role_id, domain) VALUES (%s, %s)",
                (target_role_id, clean_domain),
            )
        conn.commit()
    except psycopg.errors.UniqueViolation:
        conn.rollback()
        all_roles_sites, roles = _load_work_sites(conn)
        return templates.TemplateResponse(
            request,
            "work_sites.html",
            {
                "all_roles_sites": all_roles_sites,
                "roles": roles,
                "error": "Domain already listed in this section.",
            },
        )
    return RedirectResponse("/admin/work-sites", status_code=303)


@router.post("/work-sites/{site_id}/delete", dependencies=[Depends(verify_origin)])
def delete_work_site(site_id: int, conn: psycopg.Connection = Depends(get_conn)):
    with conn.cursor() as cur:
        cur.execute("DELETE FROM work_sites WHERE id = %s", (site_id,))
    conn.commit()
    return RedirectResponse("/admin/work-sites", status_code=303)


# --- Employees ---

def _load_employees_and_roles(conn):
    with conn.cursor() as cur:
        cur.execute("SELECT id, name FROM roles ORDER BY name")
        roles = [{"id": r[0], "name": r[1]} for r in cur.fetchall()]
        cur.execute(
            """
            SELECT e.id, e.name, e.role_id, r.name, e.code, e.revoked_at, e.left_at, e.last_upload_at
            FROM employees e
            JOIN roles r ON r.id = e.role_id
            ORDER BY e.name
            """
        )
        employees = [
            {
                "id": row[0],
                "name": row[1],
                "role_id": row[2],
                "role_name": row[3],
                "code": row[4],
                "revoked_at": row[5],
                "left_at": row[6],
                "last_upload_at": row[7],
                "status": _employee_status(row[5], row[6]),
            }
            for row in cur.fetchall()
        ]
    return employees, roles


@router.get("/employees", response_class=HTMLResponse)
def employees_page(request: Request, conn: psycopg.Connection = Depends(get_conn)):
    employees, roles = _load_employees_and_roles(conn)
    return templates.TemplateResponse(
        request, "employees.html", {"employees": employees, "roles": roles, "error": None}
    )


@router.post("/employees", dependencies=[Depends(verify_origin)])
def create_employee(
    request: Request,
    name: str = Form(...),
    role_id: int = Form(...),
    conn: psycopg.Connection = Depends(get_conn),
):
    clean_name = name.strip()
    if not clean_name:
        employees, roles = _load_employees_and_roles(conn)
        return templates.TemplateResponse(
            request,
            "employees.html",
            {"employees": employees, "roles": roles, "error": "Employee name is required."},
        )

    for _ in range(10):
        code = _new_code()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO employees (name, role_id, code) VALUES (%s, %s, %s)",
                    (clean_name, role_id, code),
                )
            conn.commit()
            return RedirectResponse("/admin/employees", status_code=303)
        except psycopg.errors.UniqueViolation:
            conn.rollback()
    raise RuntimeError("Could not generate a unique employee code")


@router.post("/employees/{emp_id}/regenerate", dependencies=[Depends(verify_origin)])
def regenerate_code(emp_id: int, conn: psycopg.Connection = Depends(get_conn)):
    for _ in range(10):
        code = _new_code()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE employees
                    SET code = %s
                    WHERE id = %s AND revoked_at IS NULL AND left_at IS NULL
                    """,
                    (code, emp_id),
                )
            conn.commit()
            return RedirectResponse("/admin/employees", status_code=303)
        except psycopg.errors.UniqueViolation:
            conn.rollback()
    raise RuntimeError("Could not generate a unique employee code")


@router.post("/employees/{emp_id}/revoke", dependencies=[Depends(verify_origin)])
def revoke_employee(emp_id: int, conn: psycopg.Connection = Depends(get_conn)):
    with conn.cursor() as cur:
        cur.execute("UPDATE employees SET revoked_at = now() WHERE id = %s", (emp_id,))
    conn.commit()
    return RedirectResponse("/admin/employees", status_code=303)


@router.post("/employees/{emp_id}/reenable", dependencies=[Depends(verify_origin)])
def reenable_employee(emp_id: int, conn: psycopg.Connection = Depends(get_conn)):
    for _ in range(10):
        code = _new_code()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE employees
                    SET revoked_at = NULL, left_at = NULL, code = %s
                    WHERE id = %s
                    """,
                    (code, emp_id),
                )
            conn.commit()
            return RedirectResponse("/admin/employees", status_code=303)
        except psycopg.errors.UniqueViolation:
            conn.rollback()
    raise RuntimeError("Could not generate a unique employee code")


@router.post("/employees/{emp_id}/left", dependencies=[Depends(verify_origin)])
def mark_employee_left(emp_id: int, conn: psycopg.Connection = Depends(get_conn)):
    with conn.cursor() as cur:
        cur.execute("UPDATE employees SET left_at = now() WHERE id = %s", (emp_id,))
    conn.commit()
    return RedirectResponse("/admin/employees", status_code=303)


@router.post("/employees/{emp_id}/role", dependencies=[Depends(verify_origin)])
def change_employee_role(
    emp_id: int,
    role_id: int = Form(...),
    conn: psycopg.Connection = Depends(get_conn),
):
    with conn.cursor() as cur:
        cur.execute("UPDATE employees SET role_id = %s WHERE id = %s", (role_id, emp_id))
    conn.commit()
    return RedirectResponse("/admin/employees", status_code=303)
