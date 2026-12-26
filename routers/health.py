from fastapi import APIRouter
from sqlalchemy import text
from database import SessionLocal
from logging_config import logger

router = APIRouter()

@router.get("/api/health", tags=["system"])
def health_check():
    db_ok = True
    try:
        db = SessionLocal()
        db.execute(text("SELECT 1"))
        db.close()
    except Exception as e:
        db_ok = False
        try:
            logger.info(f"health check db error: {e}")
        except Exception:
            pass
    return {"status": "ok", "db": db_ok, "service": "FanZone"}

@router.get("/favicon.ico", include_in_schema=False)
def favicon():
    import pathlib as _pl
    from fastapi.responses import FileResponse, Response
    for cand in ("static/icon.svg", "static/favicon.ico", "static/favicon.svg"):
        if _pl.Path(cand).exists():
            return FileResponse(cand)
    return Response(status_code=204)
