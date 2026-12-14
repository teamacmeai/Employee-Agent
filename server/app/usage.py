from datetime import date, timedelta
import re
from typing import Any

from psycopg import Connection

_INSTALL_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
_HOST_RE = re.compile(
    r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*$"
)

MAX_DAYS = 7
MAX_HOSTS_PER_DAY = 500
MAX_SECONDS_PER_DAY = 86400


class UsageValidationError(ValueError):
    """Raised when an upload payload fails validation."""


def validate_usage_payload(payload: Any) -> tuple[str, list[tuple[date, str, int]]]:
    """Validate POST /api/usage payload and return (install_id, [(day, host, seconds)])."""
    if not isinstance(payload, dict):
        raise UsageValidationError("invalid_payload")

    install_id = payload.get("install_id")
    if not isinstance(install_id, str) or not _INSTALL_ID_RE.match(install_id):
        raise UsageValidationError("invalid_install_id")

    days = payload.get("days")
    if not isinstance(days, list) or len(days) > MAX_DAYS:
        raise UsageValidationError("invalid_days")

    max_day = date.today() + timedelta(days=1)
    rows: list[tuple[date, str, int]] = []

    for entry in days:
        if not isinstance(entry, dict):
            raise UsageValidationError("invalid_day_entry")

        raw_day = entry.get("day")
        if not isinstance(raw_day, str):
            raise UsageValidationError("invalid_day")
        try:
            parsed_day = date.fromisoformat(raw_day)
        except ValueError as exc:
            raise UsageValidationError("invalid_day") from exc
        if parsed_day > max_day:
            raise UsageValidationError("future_day")

        sites = entry.get("sites")
        if not isinstance(sites, dict) or len(sites) > MAX_HOSTS_PER_DAY:
            raise UsageValidationError("invalid_sites")

        for host, seconds in sites.items():
            if (
                not isinstance(host, str)
                or len(host) > 253
                or host != host.lower()
                or not _HOST_RE.match(host)
            ):
                raise UsageValidationError("invalid_host")
            if isinstance(seconds, bool) or not isinstance(seconds, int) or not (0 <= seconds <= MAX_SECONDS_PER_DAY):
                raise UsageValidationError("invalid_seconds")
            rows.append((parsed_day, host, seconds))

    return install_id, rows


def get_active_employee_by_code(conn: Connection, code: str) -> tuple[int, str, str] | None:
    """Return (id, name, role_name) for an active employee code, or None."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT e.id, e.name, r.name
            FROM employees e
            JOIN roles r ON r.id = e.role_id
            WHERE e.code = %s
              AND e.revoked_at IS NULL
              AND e.left_at IS NULL
            """,
            (code,),
        )
        row = cur.fetchone()
    if row is None:
        return None
    return int(row[0]), str(row[1]), str(row[2])


def upsert_site_usage(
    conn: Connection,
    employee_id: int,
    install_id: str,
    rows: list[tuple[date, str, int]],
) -> int:
    """Upsert site_usage rows with GREATEST(old, new) and update employees.last_upload_at."""
    with conn.cursor() as cur:
        for day, host, seconds in rows:
            cur.execute(
                """
                INSERT INTO site_usage (employee_id, install_id, day, host, seconds, updated_at)
                VALUES (%s, %s, %s, %s, %s, now())
                ON CONFLICT (employee_id, install_id, day, host)
                DO UPDATE SET
                    seconds = GREATEST(site_usage.seconds, EXCLUDED.seconds),
                    updated_at = now()
                """,
                (employee_id, install_id, day, host, seconds),
            )
        cur.execute(
            "UPDATE employees SET last_upload_at = now() WHERE id = %s",
            (employee_id,),
        )
    conn.commit()
    return len(rows)
