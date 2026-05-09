import hashlib

from slowapi import Limiter
from slowapi.util import get_remote_address
from starlette.requests import Request

from app.core.config import get_settings


def configured_rate_limit() -> str:
    return get_settings().RATE_LIMIT


def get_rate_limit_key(request: Request) -> str:
    api_key = request.headers.get("X-API-Key")
    if api_key:
        digest = hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:16]
        return f"api_key:{digest}"
    return get_remote_address(request)


limiter = Limiter(key_func=get_rate_limit_key)
