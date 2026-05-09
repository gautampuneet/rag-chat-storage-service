import pytest
from httpx import AsyncClient

from app.core.config import settings
from tests.utils import user_q


@pytest.mark.asyncio
async def test_rate_limit_returns_envelope(client: AsyncClient, test_user: str, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT", "3/minute")
    for _ in range(3):
        assert (await client.get("/api/v1/sessions", params=user_q(test_user))).status_code == 200

    r = await client.get("/api/v1/sessions", params=user_q(test_user))
    assert r.status_code == 429
    data = r.json()
    assert data["error"]["code"] == "RATE_LIMIT_EXCEEDED"
    assert "request_id" in data["error"]
    assert r.headers.get("X-Request-ID") == data["error"]["request_id"]
