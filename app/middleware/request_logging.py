import time
import uuid

import structlog
from starlette.datastructures import Headers, MutableHeaders, URL
from starlette.requests import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.logging import logger


class RequestContextLoggingASGIMiddleware:
    """Request logging + X-Request-ID; plain ASGI avoids BaseHTTPMiddleware/async issues."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request = Request(scope, receive)
        header_rid = Headers(raw=scope["headers"]).get("x-request-id")
        request_id = header_rid or str(uuid.uuid4())
        request.state.request_id = request_id

        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)

        start = time.perf_counter()

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                hdrs = MutableHeaders(raw=message["headers"])
                hdrs["X-Request-ID"] = request_id

                qs = URL(scope=scope).query or None
                duration_ms = round((time.perf_counter() - start) * 1000, 2)
                logger.info(
                    "http_request",
                    method=request.method,
                    path=request.url.path,
                    query=qs,
                    status_code=message["status"],
                    duration_ms=duration_ms,
                )
            await send(message)

        await self.app(scope, receive, send_wrapper)
