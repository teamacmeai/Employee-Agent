from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.db import check_db

router = APIRouter()


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health/db")
def health_db():
    try:
        if check_db():
            return {"status": "ok"}
    except Exception:
        pass
    return JSONResponse(status_code=503, content={"status": "error"})
