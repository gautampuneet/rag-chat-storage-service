import pytest
from httpx import AsyncClient

from tests.utils import user_q


async def create_session(client: AsyncClient, test_user: str) -> dict:
    r = await client.post(
        "/api/v1/sessions",
        json={"title": "Msg Test", "user_id": test_user},
    )
    assert r.status_code == 201
    return r.json()


async def add_message(client: AsyncClient, test_user: str, session_id: str, **overrides) -> dict:
    payload = {"sender_type": "user", "content": "Hello", **overrides}
    r = await client.post(
        f"/api/v1/sessions/{session_id}/messages",
        json=payload,
        params=user_q(test_user),
    )
    assert r.status_code == 201
    return r.json()


@pytest.mark.asyncio
async def test_add_message(client: AsyncClient, test_user: str):
    session = await create_session(client, test_user)
    message = await add_message(client, test_user, session["id"], content="What is RAG?")

    assert message["content"] == "What is RAG?"
    assert message["sender_type"] == "user"


@pytest.mark.asyncio
async def test_add_message_with_retrieval_context(client: AsyncClient, test_user: str):
    session = await create_session(client, test_user)
    ctx = {"chunks": [{"text": "doc excerpt", "score": 0.9}]}
    msg = await add_message(
        client,
        test_user,
        session["id"],
        sender_type="assistant",
        content="Based on docs",
        retrieval_context=ctx,
    )
    assert msg["retrieval_context"] == ctx


@pytest.mark.asyncio
async def test_list_messages_cursor_pagination(client: AsyncClient, test_user: str):
    session = await create_session(client, test_user)
    sid = session["id"]
    for i in range(4):
        await add_message(client, test_user, sid, content=f"Message {i}")

    r = await client.get(
        f"/api/v1/sessions/{sid}/messages",
        params={**user_q(test_user), "limit": 2},
    )
    body = r.json()
    assert len(body["items"]) == 2
    assert body["has_more"] is True
    cursor = body["next_cursor"]

    r2 = await client.get(
        f"/api/v1/sessions/{sid}/messages",
        params={**user_q(test_user), "limit": 2, "cursor": cursor},
    )
    body2 = r2.json()
    assert len(body2["items"]) == 2
    assert body2["has_more"] is False


@pytest.mark.asyncio
async def test_messages_ordered_asc(client: AsyncClient, test_user: str):
    session = await create_session(client, test_user)
    for i in range(3):
        await add_message(client, test_user, session["id"], content=f"msg-{i}")
    items = (
        await client.get(
            f"/api/v1/sessions/{session['id']}/messages",
            params=user_q(test_user),
        )
    ).json()["items"]
    ordered = sorted(items, key=lambda m: (m["created_at"], m["id"]))
    assert items == ordered


@pytest.mark.asyncio
async def test_add_message_to_deleted_session(client: AsyncClient, test_user: str):
    session = await create_session(client, test_user)
    await client.delete(f"/api/v1/sessions/{session['id']}", params=user_q(test_user))
    r = await client.post(
        f"/api/v1/sessions/{session['id']}/messages",
        json={"sender_type": "user", "content": "x"},
        params=user_q(test_user),
    )
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_list_messages_of_deleted_session(client: AsyncClient, test_user: str):
    session = await create_session(client, test_user)
    await add_message(client, test_user, session["id"])
    await client.delete(f"/api/v1/sessions/{session['id']}", params=user_q(test_user))

    r = await client.get(
        f"/api/v1/sessions/{session['id']}/messages",
        params=user_q(test_user),
    )
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_add_message_nonexistent_session(client: AsyncClient, test_user: str):
    r = await client.post(
        "/api/v1/sessions/00000000-0000-0000-0000-000000000000/messages",
        json={"sender_type": "user", "content": "ghost"},
        params=user_q(test_user),
    )
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_invalid_message_cursor(client: AsyncClient, test_user: str):
    session = await create_session(client, test_user)
    r = await client.get(
        f"/api/v1/sessions/{session['id']}/messages",
        params={**user_q(test_user), "cursor": "garbage"},
    )
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "BAD_CURSOR"


@pytest.mark.asyncio
async def test_many_messages_keyset_pagination_no_gaps(client: AsyncClient, test_user: str):
    session = await create_session(client, test_user)
    sid = session["id"]
    for i in range(20):
        await add_message(client, test_user, sid, content=f"c{i:03d}")

    seen: set[str] = set()
    cursor = None
    while True:
        params: dict = {**user_q(test_user), "limit": 7}
        if cursor:
            params["cursor"] = cursor
        body = (await client.get(f"/api/v1/sessions/{sid}/messages", params=params)).json()
        for m in body["items"]:
            seen.add(m["content"])
        if not body["has_more"]:
            break
        cursor = body["next_cursor"]

    assert len(seen) == 20


@pytest.mark.asyncio
async def test_cross_user_message_endpoints_forbidden(client: AsyncClient, db_session, test_user, other_user):
    from app.domain.chat.models.session import ChatSessionModel

    foreign = ChatSessionModel(user_id=other_user, title="s")
    db_session.add(foreign)
    await db_session.flush()
    sid = str(foreign.id)
    r = await client.get(f"/api/v1/sessions/{sid}/messages", params=user_q(test_user))
    assert r.status_code == 403

    r2 = await client.post(
        f"/api/v1/sessions/{sid}/messages",
        json={"sender_type": "user", "content": "x"},
        params=user_q(test_user),
    )
    assert r2.status_code == 403


@pytest.mark.asyncio
async def test_idempotent_message_create(client: AsyncClient, test_user: str):
    session = await create_session(client, test_user)
    payload = {"sender_type": "user", "content": "idempotent message"}
    key = "idem-001"
    r1 = await client.post(
        f"/api/v1/sessions/{session['id']}/messages",
        json=payload,
        params=user_q(test_user),
        headers={"Idempotency-Key": key},
    )
    r2 = await client.post(
        f"/api/v1/sessions/{session['id']}/messages",
        json=payload,
        params=user_q(test_user),
        headers={"Idempotency-Key": key},
    )
    assert r1.status_code == 201 and r2.status_code == 201
    assert r1.json()["id"] == r2.json()["id"]


@pytest.mark.asyncio
async def test_idempotent_retry_keeps_original_content(client: AsyncClient, test_user: str):
    session = await create_session(client, test_user)
    key = "idem-002"
    await client.post(
        f"/api/v1/sessions/{session['id']}/messages",
        json={"sender_type": "user", "content": "original"},
        params=user_q(test_user),
        headers={"Idempotency-Key": key},
    )
    r2 = await client.post(
        f"/api/v1/sessions/{session['id']}/messages",
        json={"sender_type": "user", "content": "changed"},
        params=user_q(test_user),
        headers={"Idempotency-Key": key},
    )
    assert r2.json()["content"] == "original"


@pytest.mark.asyncio
async def test_same_idem_key_different_sessions(client: AsyncClient, test_user: str):
    s1 = await create_session(client, test_user)
    s2 = await create_session(client, test_user)
    key = "shared"
    payload = {"sender_type": "user", "content": "hello"}
    r1 = await client.post(
        f"/api/v1/sessions/{s1['id']}/messages",
        json=payload,
        params=user_q(test_user),
        headers={"Idempotency-Key": key},
    )
    r2 = await client.post(
        f"/api/v1/sessions/{s2['id']}/messages",
        json=payload,
        params=user_q(test_user),
        headers={"Idempotency-Key": key},
    )
    assert r1.json()["id"] != r2.json()["id"]


@pytest.mark.asyncio
async def test_no_idempotency_key_always_new_row(client: AsyncClient, test_user: str):
    session = await create_session(client, test_user)
    payload = {"sender_type": "user", "content": "dup"}
    r1 = await client.post(
        f"/api/v1/sessions/{session['id']}/messages",
        json=payload,
        params=user_q(test_user),
    )
    r2 = await client.post(
        f"/api/v1/sessions/{session['id']}/messages",
        json=payload,
        params=user_q(test_user),
    )
    assert r1.json()["id"] != r2.json()["id"]
