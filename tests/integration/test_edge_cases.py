import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.utils import user_q


@pytest.mark.asyncio
async def test_create_session_missing_title(client: AsyncClient, test_user: str):
    r = await client.post("/api/v1/sessions", json={"user_id": test_user})
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_create_session_title_too_long(client: AsyncClient, test_user: str):
    r = await client.post(
        "/api/v1/sessions",
        json={"title": "x" * 501, "user_id": test_user},
    )
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_add_message_invalid_sender_type(client: AsyncClient, test_user: str):
    sr = await client.post(
        "/api/v1/sessions",
        json={"title": "t", "user_id": test_user},
    )
    sid = sr.json()["id"]
    r = await client.post(
        f"/api/v1/sessions/{sid}/messages",
        json={"sender_type": "robot", "content": "hi"},
        params=user_q(test_user),
    )
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_add_message_empty_content(client: AsyncClient, test_user: str):
    sr = await client.post(
        "/api/v1/sessions",
        json={"title": "t", "user_id": test_user},
    )
    sid = sr.json()["id"]
    r = await client.post(
        f"/api/v1/sessions/{sid}/messages",
        json={"sender_type": "user", "content": ""},
        params=user_q(test_user),
    )
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_rename_session_empty_title(client: AsyncClient, test_user: str):
    sr = await client.post(
        "/api/v1/sessions",
        json={"title": "original", "user_id": test_user},
    )
    sid = sr.json()["id"]
    r = await client.patch(
        f"/api/v1/sessions/{sid}/rename",
        json={"title": ""},
        params=user_q(test_user),
    )
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_root_requires_api_key():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        r = await ac.get("/")
        assert r.status_code == 401


@pytest.mark.asyncio
async def test_openapi_json_exempt_without_api_key():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        assert (await ac.get("/openapi.json")).status_code == 200


@pytest.mark.asyncio
async def test_create_session_malformed_json(client: AsyncClient):
    r = await client.post(
        "/api/v1/sessions",
        content=b"{bad",
        headers={"Content-Type": "application/json"},
    )
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_validation_error_includes_request_id(client: AsyncClient, test_user: str):
    r = await client.post("/api/v1/sessions", json={"user_id": test_user})
    assert r.status_code == 422
    rid = r.headers.get("X-Request-ID")
    assert rid
    assert r.json()["error"]["request_id"] == rid


@pytest.mark.asyncio
async def test_unauthorized_includes_request_id():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        r = await ac.get("/api/v1/sessions")
        assert r.status_code == 401
        rid = r.headers.get("X-Request-ID")
        assert rid and r.json()["error"]["request_id"] == rid


@pytest.mark.asyncio
async def test_list_sessions_invalid_limit(client: AsyncClient, test_user: str):
    r = await client.get("/api/v1/sessions", params={**user_q(test_user), "limit": 0})
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_renamed_deleted_hidden_from_list(client: AsyncClient, test_user: str):
    sr = await client.post(
        "/api/v1/sessions",
        json={"title": "original", "user_id": test_user},
    )
    sid = sr.json()["id"]
    await client.patch(
        f"/api/v1/sessions/{sid}/rename",
        json={"title": "renamed"},
        params=user_q(test_user),
    )
    await client.delete(f"/api/v1/sessions/{sid}", params=user_q(test_user))
    body = (await client.get("/api/v1/sessions", params=user_q(test_user))).json()
    assert body["items"] == []
