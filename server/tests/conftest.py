from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import psycopg
import pytest

from app.config import settings
from app.db import close_pool, init_pool
from app.main import app


@pytest.fixture(scope="session", autouse=True)
def migrate_test_db():
    settings.DATABASE_URL = settings.TEST_DATABASE_URL
    alembic_cfg = Config(str(Path(__file__).resolve().parent.parent / "alembic.ini"))
    alembic_cfg.set_main_option("sqlalchemy.url", settings.TEST_DATABASE_URL)
    command.upgrade(alembic_cfg, "head")
    yield


@pytest.fixture(autouse=True)
def clean_db():
    with psycopg.connect(settings.TEST_DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "TRUNCATE TABLE job_runs, reports, site_usage, employees, work_sites, roles, sessions, admins RESTART IDENTITY"
            )
        conn.commit()


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c
