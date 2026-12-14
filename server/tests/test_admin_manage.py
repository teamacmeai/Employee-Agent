import re

from app.auth import hash_password
from app.db import init_pool


def _login(client):
    with init_pool().connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO admins (username, password_hash) VALUES (%s, %s)",
                ("admin", hash_password("secret-pass")),
            )
        conn.commit()
    resp = client.post(
        "/admin/login",
        data={"username": "admin", "password": "secret-pass"},
        follow_redirects=False,
    )
    assert resp.status_code == 303


def test_manage_pages_require_login(client):
    for path in ("/admin/roles", "/admin/work-sites", "/admin/employees"):
        resp = client.get(path, follow_redirects=False)
        assert resp.status_code == 303
        assert resp.headers["location"] == "/admin/login"


def test_roles_work_sites_and_employees_flow(client):
    _login(client)

    # Create roles
    assert client.post("/admin/roles", data={"name": "Annotator"}, follow_redirects=False).status_code == 303
    assert client.post("/admin/roles", data={"name": "Reviewer"}, follow_redirects=False).status_code == 303

    with init_pool().connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, name FROM roles ORDER BY name")
            roles = {name: rid for rid, name in cur.fetchall()}

    # Add work sites (All roles + Annotator)
    assert (
        client.post(
            "/admin/work-sites",
            data={"role_id": "", "domain": "https://www.mail.google.com/"},
            follow_redirects=False,
        ).status_code
        == 303
    )
    assert (
        client.post(
            "/admin/work-sites",
            data={"role_id": str(roles["Annotator"]), "domain": "superannotate.com"},
            follow_redirects=False,
        ).status_code
        == 303
    )
    ws_page = client.get("/admin/work-sites")
    assert ws_page.status_code == 200
    assert "mail.google.com" in ws_page.text
    assert "superannotate.com" in ws_page.text

    # Create employee and check 6-digit code
    assert (
        client.post(
            "/admin/employees",
            data={"name": "Alice", "role_id": str(roles["Annotator"])},
            follow_redirects=False,
        ).status_code
        == 303
    )

    with init_pool().connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, code, revoked_at, left_at FROM employees WHERE name = 'Alice'")
            emp_id, code1, revoked_at, left_at = cur.fetchone()
    assert re.fullmatch(r"\d{6}", code1)
    assert revoked_at is None
    assert left_at is None

    # Role deletion guard: Annotator has Alice, Reviewer does not
    del_in_use = client.post(f"/admin/roles/{roles['Annotator']}/delete", follow_redirects=False)
    assert del_in_use.status_code == 200
    assert "Cannot delete a role that has employees." in del_in_use.text

    del_empty = client.post(f"/admin/roles/{roles['Reviewer']}/delete", follow_redirects=False)
    assert del_empty.status_code == 303

    # Regenerate code
    assert client.post(f"/admin/employees/{emp_id}/regenerate", follow_redirects=False).status_code == 303
    with init_pool().connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT code FROM employees WHERE id = %s", (emp_id,))
            code2 = cur.fetchone()[0]
    assert re.fullmatch(r"\d{6}", code2)

    # Revoke and re-enable (issues new code)
    assert client.post(f"/admin/employees/{emp_id}/revoke", follow_redirects=False).status_code == 303
    with init_pool().connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT revoked_at FROM employees WHERE id = %s", (emp_id,))
            assert cur.fetchone()[0] is not None

    assert client.post(f"/admin/employees/{emp_id}/reenable", follow_redirects=False).status_code == 303
    with init_pool().connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT revoked_at, left_at, code FROM employees WHERE id = %s", (emp_id,))
            rev, left, code3 = cur.fetchone()
            assert rev is None
            assert left is None
            assert re.fullmatch(r"\d{6}", code3)

    # Mark left
    assert client.post(f"/admin/employees/{emp_id}/left", follow_redirects=False).status_code == 303
    with init_pool().connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT left_at FROM employees WHERE id = %s", (emp_id,))
            assert cur.fetchone()[0] is not None
