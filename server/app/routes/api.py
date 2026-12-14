from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import JSONResponse
from psycopg import Connection

from app.db import get_conn
from app.rate_limit import is_limited, record_failure
from app.usage import (
    UsageValidationError,
    get_active_employee_by_code,
    upsert_site_usage,
    validate_usage_payload,
)

router = APIRouter(prefix="/api", tags=["api"])


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _authenticate_code(
    request: Request,
    conn: Connection,
    code: str | None,
) -> tuple[int, str, str] | JSONResponse:
    ip = _client_ip(request)
    retry_after = is_limited(ip)
    if retry_after is not None:
        return JSONResponse(
            {"error": "too_many_requests"},
            status_code=429,
            headers={"Retry-After": str(retry_after)},
        )

    if not code:
        record_failure(ip)
        return JSONResponse({"error": "invalid_code"}, status_code=401)

    emp = get_active_employee_by_code(conn, code)
    if emp is None:
        record_failure(ip)
        return JSONResponse({"error": "invalid_code"}, status_code=401)

    return emp


@router.get("/me")
def api_me(
    request: Request,
    x_employee_code: str | None = Header(default=None, alias="X-Employee-Code"),
    conn: Connection = Depends(get_conn),
):
    auth = _authenticate_code(request, conn, x_employee_code)
    if isinstance(auth, JSONResponse):
        return auth
    _, name, role = auth
    return {"name": name, "role": role}


@router.post("/usage")
async def api_usage(
    request: Request,
    x_employee_code: str | None = Header(default=None, alias="X-Employee-Code"),
    conn: Connection = Depends(get_conn),
):
    auth = _authenticate_code(request, conn, x_employee_code)
    if isinstance(auth, JSONResponse):
        return auth
    employee_id, _, _ = auth

    try:
        payload = await request.json()
    except Exception:
        return JSONResponse({"error": "invalid_json"}, status_code=400)

    try:
        install_id, rows = validate_usage_payload(payload)
    except UsageValidationError as exc:
        return JSONResponse({"error": str(exc)}, status_code=422)

    count = upsert_site_usage(conn, employee_id, install_id, rows)
    return {"ok": True, "rows": count}
