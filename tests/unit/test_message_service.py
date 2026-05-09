from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from app.core.constants import SenderType
from app.domain.chat.schemas.message import MessageCreateSchema
from app.domain.chat.services.message import MessageService


@pytest.mark.asyncio
async def test_add_message_integrity_error_calls_rollback_before_fetching_winner():
    session_id = uuid4()
    owner_id = "test-owner"
    sess = AsyncMock()
    sess.commit = AsyncMock()
    sess.rollback = AsyncMock()

    svc = MessageService(sess)
    svc._ensure_active_owned = AsyncMock()

    existing = SimpleNamespace(
        id=uuid4(),
        session_id=session_id,
        sender_type=SenderType.USER,
        content="hi",
        retrieval_context=None,
        created_at=datetime.now(timezone.utc),
    )

    svc._repo.get_by_idempotency_key = AsyncMock(side_effect=[None, existing])
    svc._repo.create = AsyncMock(side_effect=IntegrityError("stmt", {}, Exception()))

    payload = MessageCreateSchema(sender_type=SenderType.USER, content="hi")
    out = await svc.add_message(session_id, owner_id, payload, idempotency_key="k1")

    sess.rollback.assert_awaited_once()
    sess.commit.assert_not_awaited()
    assert out.id == existing.id
