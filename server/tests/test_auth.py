import psycopg

from app.auth import hash_password, verify_password
from app.config import settings


def _insert_admin(username: str, password: str) -> None:
    with psycopg.connect(settings.TEST_DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO admins (username, password_hash) VALUES (%s, %s)",
                (username.lower(), hash_password(password)),
            )
        conn.commit()


def test_hash_and_verify():
    pw_hash = hash_password("secret123")
    assert pw_hash != "secret123"
    assert verify_password("secret123", pw_hash) is True
    assert verify_password("wrong", pw_hash) is False


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}

    r_db = client.get("/health/db")
    assert r_db.status_code == 200
    assert r_db.json() == {"status": "ok"}


def test_protected_page_redirects(client):
    r = client.get("/admin", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/admin/login"


def test_login_failure_same_message(client):
    _insert_admin("alice", "correct-pw")

    r_unknown = client.post(
        "/admin/login",
        data={"username": "nobody", "password": "correct-pw"},
        follow_redirects=False,
    )
    r_wrong_pw = client.post(
        "/admin/login",
        data={"username": "alice", "password": "wrong-pw"},
        follow_redirects=False,
    )

    assert r_unknown.status_code == 401
    assert r_wrong_pw.status_code == 401
    assert "Invalid username or password" in r_unknown.text
    assert "Invalid username or password" in r_wrong_pw.text


def test_login_success_cookie_flags_and_logout(client):
    _insert_admin("alice", "correct-pw")

    r = client.post(
        "/admin/login",
        data={"username": "ALICE", "password": "correct-pw"},
        follow_redirects=False,
    )
    assert r.status_code == 303
    assert r.headers["location"] == "/admin"

    set_cookie = r.headers.get("set-cookie", "")
    assert "session_id=" in set_cookie
    assert "HttpOnly" in set_cookie
    assert "SameSite=strict" in set_cookie

    r_home = client.get("/admin")
    assert r_home.status_code == 200
    assert "Admin Home" in r_home.text

    r_out = client.post("/admin/logout", follow_redirects=False)
    assert r_out.status_code == 303
    assert r_out.headers["location"] == "/admin/login"

    with psycopg.connect(settings.TEST_DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM sessions")
            assert cur.fetchone()[0] == 0

    r_after = client.get("/admin", follow_redirects=False)
    assert r_after.status_code == 303
    assert r_after.headers["location"] == "/admin/login"
