import argparse
import sys
from pathlib import Path

import psycopg

SERVER_DIR = Path(__file__).resolve().parent.parent / "server"
sys.path.insert(0, str(SERVER_DIR))

from app.config import settings  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Delete all data (including admins) from the database.")
    parser.add_argument("--yes", action="store_true", help="Confirm deleting all rows from all tables.")
    args = parser.parse_args()

    if not args.yes:
        print("Pass --yes to confirm deleting all data from the database.", file=sys.stderr)
        sys.exit(1)

    with psycopg.connect(settings.DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "TRUNCATE TABLE job_runs, reports, site_usage, employees, work_sites, roles, sessions, admins RESTART IDENTITY"
            )
        conn.commit()

    print("All data deleted (including admin accounts).")


if __name__ == "__main__":
    main()
