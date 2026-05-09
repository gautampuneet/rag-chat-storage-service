from fastapi import APIRouter
from starlette.responses import JSONResponse
from starlette.status import HTTP_200_OK, HTTP_503_SERVICE_UNAVAILABLE

from app.core.logging import logger
from app.db.session import check_database_connection

health_router = APIRouter()


@health_router.get("", status_code=HTTP_200_OK)
async def liveness():
    return {"status": "ok"}


@health_router.get("/ready", status_code=HTTP_200_OK)
async def readiness():
    try:
        await check_database_connection()
        return {"status": "ready"}
    except Exception:
        logger.warning("readiness_check_failed")
        return JSONResponse(
            status_code=HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "unavailable", "detail": "Database unreachable."},
        )
