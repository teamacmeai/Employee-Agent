# Progress

Alembic Head: 0001_admins_sessions

## Current phase
PH-01 implemented; awaiting user verification (`pytest` + manual check). Next: PH-02.

## Decisions
- New repo "Employee Agent". PostgreSQL, FastAPI server on the GPU PC, plain HTTP on the office network, model qwen2.5:7b.
- Extension measures seconds per hostname only. Employees use a 6-digit never-expiring code from the admin panel, typed once in the popup.
- Admins use username and bcrypt password. Work sites: one list for all roles plus a list per role. No targets or verdicts.
- Reports: daily 18:00 (refresh 09:00), monthly on the 1st, any date range on demand.
- Not in scope: incognito, other browsers, desktop software, private-site marking, SuperAnnotate project/job/task tracking.


## PH-01 Summary
- **Status:** Implemented; awaiting user test run and manual check.
- **Built:** Project layout, `pydantic-settings` config, `psycopg_pool` wrapper, `/health` & `/health/db`, Alembic `0001_admins_sessions` (`admins`, `sessions`), bcrypt + cookie-session admin auth (`/admin/login`, `/admin/logout`, `/admin`), Origin/Referer check, request logging, CLI (`create-admin`, `change-password`), and `pytest` suite.
- **Key files:** `.env.example`, `server/requirements.txt`, `server/pyproject.toml`, `server/alembic.ini`, `server/alembic/env.py`, `server/alembic/versions/0001_admins_sessions.py`, `server/app/config.py`, `server/app/db.py`, `server/app/auth.py`, `server/app/cli.py`, `server/app/main.py`, `server/app/routes/health.py`, `server/app/routes/admin_auth.py`, `server/app/templates/{base,login,admin_home}.html`, `server/app/static/style.css`, `server/tests/{conftest,test_auth}.py`.
- **Routes/Tables:** `GET /health`, `GET /health/db`, `GET/POST /admin/login`, `POST /admin/logout`, `GET /admin`; tables `admins`, `sessions`.
- **Verification:** `pip install -r server/requirements.txt`, `alembic upgrade head`, `pytest` from `server/`, plus manual login check.
- **Assumptions/Notes:** PostgreSQL databases `employee_agent` and `employee_agent_test` exist and `.env` is configured from `.env.example`.
