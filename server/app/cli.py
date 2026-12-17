import argparse
from datetime import date, timedelta
import getpass
import sys

import psycopg

from app.auth import hash_password
from app.config import settings
    

def _prompt_password() -> str:
    p1 = getpass.getpass("Password: ")
    p2 = getpass.getpass("Confirm password: ")
    if p1 != p2:
        print("Passwords do not match.", file=sys.stderr)
        sys.exit(1)
    if not p1:
        print("Password cannot be empty.", file=sys.stderr)
        sys.exit(1)
    return p1


def create_admin(username: str) -> None:
    uname = username.strip().lower()
    if not uname:
        print("Username cannot be empty.", file=sys.stderr)
        sys.exit(1)
    pw_hash = hash_password(_prompt_password())
    with psycopg.connect(settings.DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO admins (username, password_hash) VALUES (%s, %s)",
                (uname, pw_hash),
            )
        conn.commit()
    print(f"Created admin '{uname}'.")


def change_password(username: str) -> None:
    uname = username.strip().lower()
    pw_hash = hash_password(_prompt_password())
    with psycopg.connect(settings.DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE admins SET password_hash = %s WHERE username = %s",
                (pw_hash, uname),
            )
            if cur.rowcount == 0:
                print(f"Admin '{uname}' not found.", file=sys.stderr)
                sys.exit(1)
        conn.commit()
    print(f"Updated password for '{uname}'.")


def purge_old_usage(days: int | None = None, database_url: str | None = None) -> int:
    retention_days = settings.RETENTION_DAYS if days is None else days
    cutoff = date.today() - timedelta(days=retention_days)
    db_url = database_url or settings.DATABASE_URL
    with psycopg.connect(db_url) as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM site_usage WHERE day < %s", (cutoff,))
            deleted = cur.rowcount or 0
        conn.commit()
    print(f"Purged {deleted} site_usage rows older than {cutoff.isoformat()}.")
    return deleted


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)

    p_create = sub.add_parser("create-admin")
    p_create.add_argument("--username", required=True)

    p_change = sub.add_parser("change-password")
    p_change.add_argument("--username", required=True)

    sub.add_parser("purge")

    args = parser.parse_args()
    if args.command == "create-admin":
        create_admin(args.username)
    elif args.command == "change-password":
        change_password(args.username)
    elif args.command == "purge":
        purge_old_usage()


if __name__ == "__main__":
    main()
