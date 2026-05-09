import re

import pytest

from app.core.constants import SenderType
from app.domain.chat.models.message import ChatMessageModel
from app.domain.chat.models.session import ChatSessionModel
from app.domain.chat.repositories.session import SessionRepository


@pytest.mark.asyncio
async def test_soft_delete_cascade_rolls_back_on_session_update_failure(
    db_session, test_user, monkeypatch
):
    session = ChatSessionModel(user_id=test_user, title="s")
    db_session.add(session)
    await db_session.flush()

    msg = ChatMessageModel(
        session_id=session.id,
        sender_type=SenderType.USER,
        content="hello",
        idempotency_key=None,
    )
    db_session.add(msg)
    await db_session.flush()

    repo = SessionRepository(db_session)

    original = db_session.execute

    async def wrapped(statement, *args, **kwargs):
        text = str(statement).lower()
        if re.search(r"\bupdate\s+chat_sessions\b", text):
            raise RuntimeError("simulated_failure")
        return await original(statement, *args, **kwargs)

    monkeypatch.setattr(db_session, "execute", wrapped)

    with pytest.raises(RuntimeError, match="simulated_failure"):
        async with db_session.begin_nested():
            await repo.soft_delete_cascade(session.id, test_user)

    await db_session.refresh(session)
    await db_session.refresh(msg)
    assert session.is_deleted is False
    assert msg.is_deleted is False
