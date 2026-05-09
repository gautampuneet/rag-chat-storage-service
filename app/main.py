from contextlib import asynccontextmanager

import app.domain.chat.models  # noqa: F401

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIASGIMiddleware
from starlette.responses import Response
from starlette.status import HTTP_422_UNPROCESSABLE_ENTITY, HTTP_500_INTERNAL_SERVER_ERROR

from app.router import api_router
from app.core.config import settings
from app.core.logging import configure_logging, logger
from app.core.rate_limiter import limiter
from app.db.session import check_database_connection
from app.health import health_router
from app.core.security import require_api_key
from app.middleware.exception_handler import AppException
from app.middleware.request_logging import RequestContextLoggingASGIMiddleware


def _error_payload(request: Request, code: str, message: str, **extra: object) -> dict:
    err: dict[str, object] = {"code": code, "message": message, **extra}
    rid = getattr(request.state, "request_id", None)
    if rid:
        err["request_id"] = rid
    return {"error": err}


def _rate_limit_exceeded_handler(request: Request, exc: RateLimitExceeded) -> Response:
    logger.warning(
        "rate_limit_exceeded",
        path=request.url.path,
        method=request.method,
        limit=str(exc.detail),
    )
    response = JSONResponse(
        status_code=exc.status_code,
        content=_error_payload(
            request,
            "RATE_LIMIT_EXCEEDED",
            "Too many requests for this client.",
        ),
    )
    return request.app.state.limiter._inject_headers(
        response, request.state.view_rate_limit
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    logger.info(
        "app_started",
        service=settings.APP_NAME,
        environment=settings.ENVIRONMENT,
    )
    await check_database_connection()
    yield
    logger.info("app_shutdown", service=settings.APP_NAME)


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    lifespan=lifespan,
    summary=(
        "Chat session and message storage. "
        "Swagger **Authorize** applies `X-API-Key` to `/` and `/api/v1/*`; `/health/*` and docs stay public."
    ),
    openapi_tags=[
        {"name": "Sessions", "description": "Chat sessions."},
        {"name": "Messages", "description": "Messages."},
    ],
)

app.state.limiter = limiter
limiter.rate_limit_exceeded_handler = _rate_limit_exceeded_handler

app.add_middleware(SlowAPIASGIMiddleware)
app.add_middleware(RequestContextLoggingASGIMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["*"],
)


@app.exception_handler(AppException)
async def app_exception_handler(request: Request, exc: AppException) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content=_error_payload(request, exc.code, exc.message),
    )


@app.exception_handler(RateLimitExceeded)
async def rate_limit_exception_handler(
    request: Request, exc: RateLimitExceeded
) -> Response:
    return _rate_limit_exceeded_handler(request, exc)


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content=_error_payload(
            request,
            f"HTTP_{exc.status_code}",
            str(exc.detail),
        ),
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    return JSONResponse(
        status_code=HTTP_422_UNPROCESSABLE_ENTITY,
        content=_error_payload(
            request,
            "VALIDATION_ERROR",
            "Request validation failed.",
            detail=exc.errors(),
        ),
    )


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception(
        "unhandled_exception",
        path=request.url.path,
        method=request.method,
        error=str(exc),
    )
    return JSONResponse(
        status_code=HTTP_500_INTERNAL_SERVER_ERROR,
        content=_error_payload(
            request,
            "INTERNAL_SERVER_ERROR",
            "An unexpected error occurred.",
        ),
    )


@app.get("/", tags=["Root"], dependencies=[Depends(require_api_key)])
async def root():
    return {
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
        "status": "running",
    }


app.include_router(
    health_router,
    prefix="/health",
    tags=["Health"],
)

app.include_router(
    api_router,
    prefix=settings.API_V1_PREFIX,
)
