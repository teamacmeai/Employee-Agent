from datetime import date, datetime, timedelta, timezone
import os
from pathlib import Path
import random
import secrets
import sys

import psycopg

SERVER_DIR = Path(__file__).resolve().parent.parent / "server"
sys.path.insert(0, str(SERVER_DIR))

from app.config import Settings  # noqa: E402

WORK_SITES = [
    "superannotate.com",
    "sheets.google.com",
    "mail.google.com",
]

DEMO_SITES = [
    ("superannotate.com", 3600, 10800),
    ("sheets.google.com", 900, 3600),
    ("mail.google.com", 600, 1800),
    ("chatgpt.com", 300, 1800),
    ("claude.ai", 300, 1800),
    ("youtube.com", 180, 1500),
]

DEMO_EMPLOYEES = [
    "Demo Alice",
    "Demo Bob",
    "Demo Carol",
    "Demo Dave",
]


def _generate_unique_code(cur: psycopg.Cursor) -> str:
    while True:
        code = f"{secrets.randbelow(1_000_000):06d}"
        cur.execute("SELECT 1 FROM employees WHERE code = %s", (code,))
        if cur.fetchone() is None:
            return code


def main() -> int:
    if os.environ.get("ALLOW_SEED") != "1":
        print("Refusing to run: set ALLOW_SEED=1 to seed demo data.", file=sys.stderr)
        return 1

    settings = Settings(_env_file=Path(__file__).resolve().parent.parent / ".env")
    rng = random.Random(42)
    today = date.today()
    now_utc = datetime.now(timezone.utc)

    with psycopg.connect(settings.DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM roles WHERE name = %s", ("Annotator",))
            row = cur.fetchone()
            if row is None:
                cur.execute("INSERT INTO roles (name) VALUES (%s) RETURNING id", ("Annotator",))
                role_id = cur.fetchone()[0]
            else:
                role_id = row[0]

            for domain in WORK_SITES:
                cur.execute(
                    "SELECT 1 FROM work_sites WHERE role_id = %s AND domain = %s",
                    (role_id, domain),
                )
                if cur.fetchone() is None:
                    cur.execute(
                        "INSERT INTO work_sites (role_id, domain) VALUES (%s, %s)",
                        (role_id, domain),
                    )

            emp_ids: list[int] = []
            for idx, name in enumerate(DEMO_EMPLOYEES):
                cur.execute("SELECT id FROM employees WHERE name = %s", (name,))
                erow = cur.fetchone()
                if erow is None:
                    code = _generate_unique_code(cur)
                    last_upload = now_utc if idx < 3 else now_utc - timedelta(days=2)
                    cur.execute(
                        """
                        INSERT INTO employees (name, role_id, code, last_upload_at)
                        VALUES (%s, %s, %s, %s)
                        RETURNING id
                        """,
                        (name, role_id, code, last_upload),
                    )
                    emp_ids.append(cur.fetchone()[0])
                else:
                    emp_ids.append(erow[0])

            for emp_id in emp_ids:
                for offset in range(30):
                    day = today - timedelta(days=offset)
                    if day.weekday() >= 5:
                        continue
                    for domain, min_s, max_s in DEMO_SITES:
                        seconds = rng.randint(min_s, max_s)
                        cur.execute(
                            """
                            INSERT INTO site_usage (employee_id, install_id, day, host, seconds)
                            VALUES (%s, %s, %s, %s, %s)
                            ON CONFLICT (employee_id, install_id, day, host)
                            DO UPDATE SET seconds = GREATEST(site_usage.seconds, EXCLUDED.seconds)
                            """,
                            (emp_id, "demo-install", day, domain, seconds),
                        )
        conn.commit()

    print(f"Seeded demo role, {len(WORK_SITES)} work sites, and {len(DEMO_EMPLOYEES)} employees with 30 days of usage.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
