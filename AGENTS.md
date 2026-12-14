# Agent Rules (Employee Agent)

Keep answers short and work in small steps.

1. At the start of every session, read `PROGRESS.md`, then `graphify-out/GRAPH_REPORT.md` if it exists, then only the plan entry the prompt names.
2. Never scan, read or index `.venv/`, `node_modules/`, `__pycache__/`, `.pytest_cache/`, `.git/`, `dist/`, `*.log`, `*.local.json` or `graphify-out/` (except the report).
3. One task per prompt. At every manual check, print the exact steps and the expected result, then stop and wait for me.
4. Keep it super basic: do the simplest thing the plan entry asks for. No extra features, no abstractions for later, no new pages or settings that are not listed.
5. Minimal diffs. Do not reformat, rename or refactor code that the task does not need.
6. Never edit an applied Alembic migration. Add a new revision from the head in `PROGRESS.md`.
7. Do not add dependencies. The approved lists are in the plan's Shared Conventions.
8. Privacy: hostnames only. Never store or send URLs, paths, queries, page titles or content. Never log codes, passwords, cookies or request bodies.
9. LLM boundary: Python computes every number and writes every factual line. The model only writes 2 to 4 neutral sentences, and every narrative passes the validator. Never judge a person (no "productive", "focused", "good", "poor"). If the model fails, the report is still complete without a narrative.
10. Extension: static Manifest V3. No remote code, no `eval`, no external scripts or fonts, no `innerHTML` (use `textContent`). The code is typed once in the popup and kept in `chrome.storage.local`. No other token or code types exist.
11. Web pages: Jinja autoescape stays on, SQL is parameterised only, and POST forms check the Origin or Referer host.
12. Employee codes: 6 digits from `secrets.randbelow`, never expire, and only the admin revokes them. Keep the wrong-code limiter per IP.
13. Add tests with every change. Run `pytest` from `server/` and `node --test` from `extension/` before saying a task is done. Tests never call a real Ollama or a browser.
14. If something is unclear or conflicts with existing code, ask one concise question instead of guessing.
15. At the end of each task, update `PROGRESS.md` (under 50 lines for the phase summary). Never tick checkboxes in `IMPLEMENTATION_PLAN.md`.
