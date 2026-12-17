# Employee Agent

A lightweight browser time-tracking and reporting system for small teams. A Chromium extension measures active seconds per website hostname, a FastAPI backend stores totals in PostgreSQL and classifies sites into **Work sites** and **Other sites**, and a local Ollama model (`qwen2.5:7b`) adds a short neutral narrative to daily and monthly reports.

## Tech Stack

- **Backend:** Python 3.12, FastAPI, Uvicorn, `psycopg` 3 (`psycopg_pool`), Alembic, Pydantic Settings, Jinja2 (plain CSS, no JS framework)
- **Database:** PostgreSQL
- **Local LLM:** Ollama (`qwen2.5:7b`)
- **Extension:** Static Manifest V3 (plain JavaScript, tested with `node --test`)
- **Testing:** `pytest` (server) and `node --test` (extension)

## Project Structure

```text
Employee-Agent/
├── server/                 # FastAPI app, Alembic migrations, Jinja2 templates, pytest suite
│   ├── app/
│   │   ├── main.py         # App entrypoint & 1-minute report scheduler
│   │   ├── config.py       # Settings (DB, timezone, Ollama, RETENTION_DAYS)
│   │   ├── auth.py         # Admin bcrypt/session auth & employee code auth
│   │   ├── cli.py          # CLI: create-admin, change-password, purge
│   │   ├── facts.py        # Daily, range, and monthly deterministic facts
│   │   ├── render.py       # Deterministic report text rendering
│   │   ├── narrative.py    # Ollama prompt, validator, and fallbacks
│   │   ├── reports.py      # Report generation & scheduled jobs
│   │   ├── routes/         # Admin, employee portal, upload API, health routes
│   │   ├── templates/      # Jinja2 HTML templates
│   │   └── static/         # style.css
│   ├── alembic/            # Forward-only database migrations
│   └── tests/              # pytest test suite
├── extension/              # Static Manifest V3 Chromium extension
│   ├── manifest.json
│   ├── background.js       # 1-min tick, 5-min upload to POST /api/usage
│   ├── popup.html / .js    # 6-digit code setup & today's top 10 sites
│   ├── lib/                # Hostname extraction & active-time tracker
│   └── tests/              # node --test suite
├── scripts/                # PowerShell & helper scripts
│   ├── run_server.ps1
│   ├── install_startup_task.ps1
│   ├── package_extension.ps1
│   ├── backup.ps1 / restore.ps1
│   ├── seed_demo.py / reset_data.py
│   └── simulate_upload.ps1
└── docs/                   # Guides & pilot documentation
```

## Quick Start

1. **Start the server:**
   ```powershell
   .\scripts\run_server.ps1
   ```
2. **Create an admin:**
   ```powershell
   cd server
   python -m app.cli create-admin --username admin
   ```
3. **Package the extension** with your server's IP:
   ```powershell
   .\scripts\package_extension.ps1 -ServerUrl http://<server-ip>:8000
   ```
4. **Run tests:**
   ```powershell
   cd server; pytest
   cd ..\extension; node --test
   ```

## Guides & Documentation

- [Pilot Runbook](docs/PILOT_RUNBOOK.md) — Server PC setup, firewall, Ollama, first-time setup, daily checks, backups, and acceptance checklist.
- [Admin Guide](docs/ADMIN_GUIDE.md) — Using `/admin`, roles, work sites, employees, usage filters, CSV export, and reports.
- [Employee Guide](docs/EMPLOYEE_GUIDE.md) — Installing the extension, entering your 6-digit code, and viewing `/today` and `/reports`.
- [Extension Install Guide](docs/EXTENSION_INSTALL.md) — Loading the packaged extension in Chrome, Edge, or Brave.
- [Consent Notice (Draft)](docs/CONSENT_NOTICE.md) — Plain-language draft for HR and legal review.
- [Known Limits](docs/KNOWN_LIMITS.md) — Scope and limitations of browser time tracking.
