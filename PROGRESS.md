# Progress

Alembic Head: 0004_reports

## Current phase
PH-09 implemented (verified user `pytest` run, pilot pc test remains). Next: PH-10.

## Decisions
- New repo "Employee Agent". PostgreSQL, FastAPI server on the GPU PC, plain HTTP on the office network, model qwen2.5:7b.
- Extension measures seconds per hostname only. Employees use a 6-digit never-expiring code from the admin panel, typed once in the popup.
- Admins use username and bcrypt password. Work sites: one list for all roles plus a list per role. No targets or verdicts.
- Reports: daily 18:00 (refresh 09:00), monthly on the 1st, any date range on demand.
- Not in scope: incognito, other browsers, desktop software, private-site marking, SuperAnnotate project/job/task tracking.


## PH-01 Summary
- **Status:** Implemented; verified user test run and manual check.
- **Built:** Project layout, `pydantic-settings` config, `psycopg_pool` wrapper, `/health` & `/health/db`, Alembic `0001_admins_sessions` (`admins`, `sessions`), bcrypt + cookie-session admin auth (`/admin/login`, `/admin/logout`, `/admin`), Origin/Referer check, request logging, CLI (`create-admin`, `change-password`), and `pytest` suite.
- **Key files:** `.env.example`, `server/requirements.txt`, `server/pyproject.toml`, `server/alembic.ini`, `server/alembic/env.py`, `server/alembic/versions/0001_admins_sessions.py`, `server/app/config.py`, `server/app/db.py`, `server/app/auth.py`, `server/app/cli.py`, `server/app/main.py`, `server/app/routes/health.py`, `server/app/routes/admin_auth.py`, `server/app/templates/{base,login,admin_home}.html`, `server/app/static/style.css`, `server/tests/{conftest,test_auth}.py`.
- **Routes/Tables:** `GET /health`, `GET /health/db`, `GET/POST /admin/login`, `POST /admin/logout`, `GET /admin`; tables `admins`, `sessions`.
- **Verification:** `pip install -r server/requirements.txt`, `alembic upgrade head`, `pytest` from `server/`, plus manual login check.
- **Assumptions/Notes:** PostgreSQL databases `employee_agent` and `employee_agent_test` exist and `.env` is configured from `.env.example`.

## PH-02 Summary
- **Status:** Implemented; verified manual check `alembic upgrade head`, `pytest`.
- **Built:** Migration `0002_roles_employees` (`roles`, `work_sites`, `employees`), `normalize_domain` (`app/domains.py`), `is_work` (`app/classify.py`), admin pages for Roles, Work sites, and Employees with 6-digit `secrets.randbelow` codes, and unit/integration tests.
- **Key files:** `server/alembic/versions/0002_roles_employees.py`, `server/app/domains.py`, `server/app/classify.py`, `server/app/routes/admin_manage.py`, `server/app/main.py`, `server/app/templates/{admin_home,roles,work_sites,employees}.html`, `server/tests/{test_domains_classify,test_admin_manage}.py`.
- **Routes/Tables:** `GET/POST /admin/roles`, `POST /admin/roles/{id}/delete`, `GET/POST /admin/work-sites`, `POST /admin/work-sites/{id}/delete`, `GET/POST /admin/employees`, `POST /admin/employees/{id}/{regenerate,revoke,reenable,left,role}`; tables `roles`, `work_sites`, `employees`.
- **Verification:** `cd server; alembic upgrade head`, `cd server; pytest`, plus manual check on `/admin/roles`, `/admin/work-sites`, `/admin/employees`.

## PH-03 Summary
- **Status:** Implemented; verified user test run and manual check.
- **Built:** Migration `0003_site_usage` (`site_usage` table + `(day)` index), `GET /api/me`, `POST /api/usage` with payload validation, `GREATEST` upsert, `employees.last_upload_at` update, in-memory per-IP wrong-code limiter (30/10min -> 429), `scripts/simulate_upload.ps1`, and `pytest` suite.
- **Key files:** `server/alembic/versions/0003_site_usage.py`, `server/app/rate_limit.py`, `server/app/usage.py`, `server/app/routes/api.py`, `server/app/main.py`, `scripts/simulate_upload.ps1`, `server/tests/test_api_usage.py`.
- **Routes/Tables:** `GET /api/me`, `POST /api/usage`; table `site_usage`.
- **Verification:** `cd server; alembic upgrade head`, `cd server; pytest`, plus manual check with `scripts/simulate_upload.ps1`.
- **Assumptions/Notes:** No CORS headers added (per plan, only add if `OPTIONS` requests arrive from the extension).

## PH-04 Summary
- **Status:** Implemented (M1–M3); verified user `node --test` and browser manual check.
- **Built:** Static Manifest V3 extension (`tabs`, `idle`, `alarms`, `storage`), `lib/host.js` (`http`/`https` hostname extraction, incognito skipped), `lib/timer.js` (focused/active/3-min idle or audible, 120s tick cap, 14-day retention), `background.js` (1-min tick, 5-min `POST /api/usage` upload, `401` badge `!`), `popup.html`/`popup.js` (`textContent` only, 6-digit code setup, top-10 today totals, last upload time, Clear code), `scripts/package_extension.ps1`, `docs/EXTENSION_INSTALL.md`, and `node --test` suite.
- **Key files:** `extension/manifest.json`, `extension/config.js`, `extension/background.js`, `extension/popup.html`, `extension/popup.js`, `extension/lib/host.js`, `extension/lib/timer.js`, `extension/tests/extension.test.js`, `scripts/package_extension.ps1`, `docs/EXTENSION_INSTALL.md`.
- **Routes/Tables:** None added (uses `GET /api/me` and `POST /api/usage`).
- **Verification:** `cd extension; node --test`, `.\scripts\package_extension.ps1 -ServerUrl http://localhost:8000`, and manual check in Chrome + one more Chromium browser (Brave or Edge).

## PH-05 Summary
- **Status:** Implemented; verified user `pytest` run and manual check.
- **Built:** `/admin/usage` GET filter page (date range, role, employee, site contains, group, min minutes, sort, 1000-row cap with notice, totals, top-20 by site, by employee), `?format=csv` download with formula-injection quoting, `/admin` today dashboard (Work/Other time, last upload, no-upload-today marker), `scripts/seed_demo.py` (`ALLOW_SEED=1` guard), and `pytest` suite.
- **Key files:** `server/app/usage_queries.py`, `server/app/routes/admin_usage.py`, `server/app/routes/admin_auth.py`, `server/app/main.py`, `server/app/templates/usage.html`, `server/app/templates/admin_home.html`, `scripts/seed_demo.py`, `server/tests/test_admin_usage.py`.
- **Routes/Tables:** `GET /admin/usage` (and `?format=csv`), updated `GET /admin`; no new tables.
- **Verification:** `cd server; pytest`, `ALLOW_SEED=1 python scripts/seed_demo.py`, and manual check on `/admin` and `/admin/usage`.

## PH-06 Summary
- **Status:** Implemented; verified user `alembic upgrade head`, `pytest`, and manual check.
- **Built:** Migration `0004_reports` (`reports`, `job_runs`), `daily_facts` (`app/facts.py`), deterministic `render_report_text` (`app/render.py`), `OllamaClient` + `FakeLLM` (`app/clients/ollama.py`), narrative prompt/validator/fallbacks (`app/narrative.py`), report upsert/job runner (`app/reports.py`), 1-minute asyncio lifespan scheduler (`app/main.py`), `/admin/reports` + `/admin/reports/{id}` (`app/routes/admin_reports.py`, `templates/{reports,report_detail}.html`), and `pytest` suite (`tests/test_reports.py`).
- **Key files:** `server/alembic/versions/0004_reports.py`, `server/app/{facts,render,narrative,reports,main}.py`, `server/app/clients/ollama.py`, `server/app/routes/admin_reports.py`, `server/app/templates/{reports,report_detail,admin_home}.html`, `server/tests/{conftest,test_reports}.py`.
- **Routes/Tables:** `GET /admin/reports`, `POST /admin/reports/generate`, `GET /admin/reports/{report_id}`; tables `reports`, `job_runs`.
- **Verification:** `cd server; alembic upgrade head`, `cd server; pytest`, plus manual check on `/admin/reports`.
- **Assumptions/Notes:** Scheduler runs `daily_report` after `REPORT_TIME` (18:00) and `daily_refresh` after `REFRESH_TIME` (09:00) in `TIMEZONE`, once per day per `job_runs`.

## PH-07 Summary
- **Status:** Implemented; verified user `pytest` and manual check.
- **Built:** `require_employee` dependency (`app/auth.py`, signs out revoked/left employees on next request), `query_employee_today` (`app/usage_queries.py`), employee portal routes (`app/routes/employee_portal.py`), Jinja templates (`employee_{login,today,reports,report_detail}.html`), and `pytest` suite (`tests/test_employee_portal.py`).
- **Key files:** `server/app/auth.py`, `server/app/usage_queries.py`, `server/app/routes/employee_portal.py`, `server/app/main.py`, `server/app/templates/employee_{login,today,reports,report_detail}.html`, `server/tests/test_employee_portal.py`.
- **Routes/Tables:** `GET/POST /login`, `POST /logout`, `GET /`, `GET /today`, `GET /reports`, `GET /reports/{report_id}`; no new tables.
- **Verification:** `cd server; pytest`, plus manual check on `/login`, `/today`, `/reports`, and revoking code in `/admin/employees`.
- **Assumptions/Notes:** Tests not run by agent per user instruction.

## PH-09 Summary
- **Status:** Implemented (pending user `pytest` run and manual check).
- **Built:** PowerShell run, startup-task, backup, and restore scripts; plain-language pilot runbook (with acceptance checklist), consent notice draft, admin guide, employee guide, and known-limits doc; `RETENTION_DAYS` setting (default 400) + `python -m app.cli purge`; and `pytest` test (`tests/test_purge.py`).
- **Key files:** `scripts/{run_server,install_startup_task,backup,restore}.ps1`, `docs/{PILOT_RUNBOOK,CONSENT_NOTICE,ADMIN_GUIDE,EMPLOYEE_GUIDE,KNOWN_LIMITS}.md`, `server/app/{config,cli}.py`, `server/tests/test_purge.py`.
- **Routes/Tables/Settings:** Setting `RETENTION_DAYS=400`, CLI `python -m app.cli purge`; no new routes or tables.
- **Verification:** `cd server; pytest`, plus manual check of `run_server.ps1`, `backup.ps1`/`restore.ps1`, and `python -m app.cli purge`.
- **Assumptions/Notes:** Tests not run by agent per user instruction.

## PH-08 Summary
- **Status:** Implemented (verified user `pytest` and manual check).
- **Built:** `range_facts` and `monthly_facts` (`app/facts.py`) with active days, avg/active day, top 15 sites, day-by-day table, and plain-number previous-month diff; `render_summary_text` + monthly/range `render_report_text` (`app/render.py`); summary-only narrative prompt (`app/narrative.py`); `generate_monthly_report`, `generate_range_report`, and 1st-of-month `monthly_report` scheduler job (`app/reports.py`); `/admin/reports/generate-monthly` and `/admin/reports/generate-range` routes/forms (`app/routes/admin_reports.py`, `templates/{reports,report_detail}.html`); and `pytest` tests (`tests/test_reports.py`).
- **Key files:** `server/app/facts.py`, `server/app/render.py`, `server/app/narrative.py`, `server/app/reports.py`, `server/app/routes/admin_reports.py`, `server/app/templates/{reports,report_detail}.html`, `server/tests/test_reports.py`.
- **Routes/Tables:** `POST /admin/reports/generate-monthly`, `POST /admin/reports/generate-range`; no new tables.
- **Verification:** `cd server; pytest`, plus manual check on `/admin/reports` vs `/admin/usage`.
- **Assumptions/Notes:** Tests not run by agent per user instruction.

## PH-09 Summary
- **Status:** Implemented (verified user `pytest` run, pilot pc test remains).
- **Built:** PowerShell run, startup-task, backup, and restore scripts; plain-language pilot runbook (with acceptance checklist), consent notice draft, admin guide, employee guide, and known-limits doc; `RETENTION_DAYS` setting (default 400) + `python -m app.cli purge`; and `pytest` test (`tests/test_purge.py`).
- **Key files:** `scripts/{run_server,install_startup_task,backup,restore}.ps1`, `docs/{PILOT_RUNBOOK,CONSENT_NOTICE,ADMIN_GUIDE,EMPLOYEE_GUIDE,KNOWN_LIMITS}.md`, `server/app/{config,cli}.py`, `server/tests/test_purge.py`.
- **Routes/Tables/Settings:** Setting `RETENTION_DAYS=400`, CLI `python -m app.cli purge`; no new routes or tables.
- **Verification:** `cd server; pytest`, plus manual check of `run_server.ps1`, `backup.ps1`/`restore.ps1`, and `python -m app.cli purge`.
- **Assumptions/Notes:** Tests not run by agent per user instruction.
