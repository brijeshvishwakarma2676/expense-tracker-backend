from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.deps import DatabaseDep
from app.core.time import utc_now_iso

router = APIRouter()


@router.get("/health", tags=["Health"])
async def health_check(db: DatabaseDep):
    try:
        await db.execute(text("SELECT 1"))
        return {"status": "ok", "database": "ok", "version": "1.0.0", "time": utc_now_iso()}
    except Exception:
        return JSONResponse(
            status_code=503,
            content={"status": "degraded", "database": "error", "version": "1.0.0", "time": utc_now_iso()},
        )
