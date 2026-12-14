# Progress

Alembic Head: none (no migrations yet)

## Current phase
Not started. Next: PH-01 (see IMPLEMENTATION_PLAN.md and prompts.md).

## Decisions
- New repo "Employee Agent". PostgreSQL, FastAPI server on the GPU PC, plain HTTP on the office network, model qwen2.5:7b.
- Extension measures seconds per hostname only. Employees use a 6-digit never-expiring code from the admin panel, typed once in the popup.
- Admins use username and bcrypt password. Work sites: one list for all roles plus a list per role. No targets or verdicts.
- Reports: daily 18:00 (refresh 09:00), monthly on the 1st, any date range on demand.
- Not in scope: incognito, other browsers, desktop software, private-site marking, SuperAnnotate project/job/task tracking.
