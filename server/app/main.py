from contextlib import asynccontextmanager
import logging
from pathlib import Path
import time

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles

from app.db import close_pool, init_pool
from app.routes import admin_auth, admin_manage, admin_usage, api, health

logger = logging.getLogger("employee_agent")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_pool()
    yield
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
app.include_router(api.router)
