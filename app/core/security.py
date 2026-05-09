import hmac
from typing import Annotated

from fastapi import Security
from fastapi.security import APIKeyHeader

from app.core.config import settings
from app.core.logging import logger
from app.middleware.exception_handler import UnauthorizedError

api_key_header = APIKeyHeader(
    name="X-API-Key",
    auto_error=False,
    description="Shared secret from server environment `API_KEY`.",
)


async def require_api_key(
    api_key: Annotated[str | None, Security(api_key_header)],
) -> str:
    """
    Enforce shared-secret API key from ``X-API-Key``.

    Args:
        api_key: Raw header value.

    Returns:
        The verified key (echo of the header).

    Raises:
        UnauthorizedError: Missing or mismatching key.
    """
    if api_key is None or not hmac.compare_digest(
        api_key.encode("utf-8"),
        settings.API_KEY.encode("utf-8"),
    ):
        logger.warning("api_key_rejected", has_key=api_key is not None)
        raise UnauthorizedError(message="Missing or invalid X-API-Key header.")
    return api_key
