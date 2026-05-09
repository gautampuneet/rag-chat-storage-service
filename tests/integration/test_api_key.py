import pytest
from httpx import ASGITransport, AsyncClient

from app.db.session import get_db
from app.main import app


@pytest.mark.asyncio
async def test_api_requires_x_api_key(db_session):
    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            r = await ac.get("/api/v1/sessions")
            assert r.status_code == 401
            body = r.json()["error"]
            assert body["code"] == "UNAUTHORIZED"
            assert "X-API-Key" in body["message"]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_wrong_api_key_rejected(db_session):
    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            r = await ac.get(
                "/api/v1/sessions",
                headers={"X-API-Key": "definitely-not-the-configured-key"},
            )
            assert r.status_code == 401
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_exempt_paths_exact_match_no_key():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        assert (await ac.get("/health")).status_code == 200
        assert (await ac.get("/openapi.json")).status_code == 200
        assert (await ac.get("/docs")).status_code == 200


@pytest.mark.asyncio
async def test_health_ready_not_blocked_by_missing_api_key():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        r = await ac.get("/health/ready")
        assert r.status_code != 401


@pytest.mark.asyncio
async def test_root_requires_api_key():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        assert (await ac.get("/")).status_code == 401
