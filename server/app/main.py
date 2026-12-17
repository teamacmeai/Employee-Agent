import asyncio
from contextlib import asynccontextmanager, suppress
from datetime import datetime
import logging
from pathlib import Path
import time
from zoneinfo import ZoneInfo

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.db import close_pool, init_pool
from app.reports import run_scheduled_jobs_once
from app.routes import admin_auth, admin_manage, admin_reports, admin_usage, api, employee_portal, health

logger = logging.getLogger("employee_agent")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


def _run_scheduler_tick() -> None:
    tz = ZoneInfo(settings.TIMEZONE)
    now_local = datetime.now(tz)
    with init_pool().connection() as conn:
        run_scheduled_jobs_once(conn, now_local)


async def _scheduler_loop() -> None:
    while True:
        try:
            await asyncio.to_thread(_run_scheduler_tick)
        except Exception:
            logger.exception("Scheduler tick failed")
        await asyncio.sleep(60)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_pool()
    task = asyncio.create_task(_scheduler_loop())
    yield
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task
    close_pool()


app = FastAPI(title="Employee Agent", lifespan=lifespan)

static_dir = Path(__file__).resolve().parent / "static"
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")


@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = time.monotonic()
    response = await call_next(request)
    elapsed_ms = int((time.monotonic() - start) * 1000)
    logger.info("%s %s %s %dms", request.method, request.url.path, response.status_code, elapsed_ms)
    return response


app.include_router(health.router)
app.include_router(admin_auth.router)
app.include_router(admin_manage.router)
app.include_router(admin_usage.router)
app.include_router(admin_reports.router)
app.include_router(api.router)
app.include_router(employee_portal.router)
