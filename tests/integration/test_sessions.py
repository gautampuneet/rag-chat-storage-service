import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.domain.chat.models.message import ChatMessageModel
from tests.utils import user_q


SESSION_TITLE = "Test Session"


async def create_session(client: AsyncClient, test_user: str, **overrides) -> dict:
    payload = {"title": SESSION_TITLE, "user_id": test_user, **overrides}
    if "user_id" in payload and not isinstance(payload["user_id"], str):
        payload["user_id"] = str(payload["user_id"])
    response = await client.post("/api/v1/sessions", json=payload)
    assert response.status_code == 201
    return response.json()


async def add_message(client: AsyncClient, test_user: str, session_id: str, content: str) -> None:
    r = await client.post(
        f"/api/v1/sessions/{session_id}/messages",
        json={"sender_type": "user", "content": content},
        params=user_q(test_user),
    )
    assert r.status_code == 201


@pytest.mark.asyncio
async def test_create_session(client: AsyncClient, test_user: str):
    data = await create_session(client, test_user)

    assert data["user_id"] == test_user
    assert data["title"] == SESSION_TITLE
    assert data["is_favorite"] is False
    assert data["is_deleted"] is False
    assert data["deleted_at"] is None
    assert "id" in data


@pytest.mark.asyncio
async def test_list_sessions_hides_deleted(client: AsyncClient, test_user: str):
    await create_session(client, test_user, title="Active Session")
    session = await create_session(client, test_user, title="To Be Deleted")
    await client.delete(f"/api/v1/sessions/{session['id']}", params=user_q(test_user))

    response = await client.get("/api/v1/sessions", params=user_q(test_user))
    assert response.status_code == 200
    titles = [s["title"] for s in response.json()["items"]]
    assert "Active Session" in titles
    assert "To Be Deleted" not in titles


@pytest.mark.asyncio
async def test_list_sessions_cursor_pagination(client: AsyncClient, test_user: str):
    for i in range(5):
        await create_session(client, test_user, title=f"Session {i}")

    ids: list[str] = []
    cursor = None
    while True:
        params: dict[str, str | int] = {**user_q(test_user), "limit": 2}
        if cursor:
            params["cursor"] = cursor
        r = await client.get("/api/v1/sessions", params=params)
        assert r.status_code == 200
        body = r.json()
        ids.extend(s["title"] for s in body["items"])
        if not body["has_more"]:
            break
        cursor = body["next_cursor"]
        assert cursor

    assert len(ids) == 5


@pytest.mark.asyncio
async def test_rename_session(client: AsyncClient, test_user: str):
    session = await create_session(client, test_user)
    r = await client.patch(
        f"/api/v1/sessions/{session['id']}/rename",
        json={"title": "Renamed Session"},
        params=user_q(test_user),
    )
    assert r.status_code == 200
    assert r.json()["title"] == "Renamed Session"


@pytest.mark.asyncio
async def test_rename_nonexistent_session(client: AsyncClient, test_user: str):
    response = await client.patch(
        "/api/v1/sessions/00000000-0000-0000-0000-000000000000/rename",
        json={"title": "Ghost"},
        params=user_q(test_user),
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_toggle_favorite(client: AsyncClient, test_user: str):
    session = await create_session(client, test_user)
    sid = session["id"]

    r = await client.patch(
        f"/api/v1/sessions/{sid}/favorite",
        params={**user_q(test_user), "is_favorite": True},
    )
    assert r.status_code == 200
    assert r.json()["is_favorite"] is True

    r = await client.patch(
        f"/api/v1/sessions/{sid}/favorite",
        params={**user_q(test_user), "is_favorite": False},
    )
    assert r.status_code == 200
    assert r.json()["is_favorite"] is False


@pytest.mark.asyncio
async def test_soft_delete_session(client: AsyncClient, test_user: str):
    session = await create_session(client, test_user)
    r = await client.delete(f"/api/v1/sessions/{session['id']}", params=user_q(test_user))
    assert r.status_code == 204


@pytest.mark.asyncio
async def test_delete_session_soft_deletes_messages(client: AsyncClient, test_user: str, db_session):
    session = await create_session(client, test_user)
    sid = session["id"]
    await add_message(client, test_user, sid, "m1")
    await add_message(client, test_user, sid, "m2")

    await client.delete(f"/api/v1/sessions/{sid}", params=user_q(test_user))

    rows = (
        (
            await db_session.execute(
                select(ChatMessageModel).where(ChatMessageModel.session_id == sid)
            )
        )
        .scalars()
        .all()
    )
    assert len(rows) == 2
    assert all(m.is_deleted for m in rows)


@pytest.mark.asyncio
async def test_deleted_session_not_in_list(client: AsyncClient, test_user: str):
    session = await create_session(client, test_user, title="gone")
    await client.delete(f"/api/v1/sessions/{session['id']}", params=user_q(test_user))
    r = await client.get("/api/v1/sessions", params=user_q(test_user))
    assert r.status_code == 200
    assert r.json()["items"] == []


@pytest.mark.asyncio
async def test_delete_nonexistent_session(client: AsyncClient, test_user: str):
    r = await client.delete(
        "/api/v1/sessions/00000000-0000-0000-0000-000000000000",
        params=user_q(test_user),
    )
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "SESSION_NOT_FOUND"


@pytest.mark.asyncio
async def test_double_delete_is_idempotent(client: AsyncClient, test_user: str):
    session = await create_session(client, test_user)
    sid = session["id"]
    assert (await client.delete(f"/api/v1/sessions/{sid}", params=user_q(test_user))).status_code == 204
    assert (await client.delete(f"/api/v1/sessions/{sid}", params=user_q(test_user))).status_code == 204


@pytest.mark.asyncio
async def test_rename_deleted_session_returns_404(client: AsyncClient, test_user: str):
    session = await create_session(client, test_user)
    await client.delete(f"/api/v1/sessions/{session['id']}", params=user_q(test_user))
    r = await client.patch(
        f"/api/v1/sessions/{session['id']}/rename",
        json={"title": "nope"},
        params=user_q(test_user),
    )
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_cross_user_session_access_forbidden(client: AsyncClient, db_session, test_user, other_user):
    from app.domain.chat.models.session import ChatSessionModel

    foreign = ChatSessionModel(user_id=other_user, title="private")
    db_session.add(foreign)
    await db_session.flush()
    r = await client.patch(
        f"/api/v1/sessions/{foreign.id}/rename",
        json={"title": "hijack"},
        params=user_q(test_user),
    )
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "FORBIDDEN"


@pytest.mark.asyncio
async def test_invalid_session_cursor(client: AsyncClient, test_user: str):
    r = await client.get(
        "/api/v1/sessions",
        params={**user_q(test_user), "cursor": "not-a-real-cursor"},
    )
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "BAD_CURSOR"


@pytest.mark.asyncio
async def test_session_list_empty_page(client: AsyncClient, test_user: str):
    r = await client.get("/api/v1/sessions", params={**user_q(test_user), "limit": 10})
    assert r.status_code == 200
    body = r.json()
    assert body["items"] == []
    assert body["has_more"] is False
    assert body["next_cursor"] is None
