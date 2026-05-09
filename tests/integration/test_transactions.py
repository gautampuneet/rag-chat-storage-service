import pytest
from sqlalchemy import func, select

from app.core.constants import SenderType
from app.domain.chat.models.session import ChatSessionModel
from app.domain.chat.schemas.message import MessageCreateSchema
from app.domain.chat.schemas.session import SessionCreateSchema
from app.domain.chat.services.message import MessageService
from app.domain.chat.services.session import SessionService


@pytest.mark.asyncio
async def test_create_session_and_message_rolls_back_on_failure(db_session, test_user):
    ss = SessionService(db_session)
    ms = MessageService(db_session)
    with pytest.raises(RuntimeError, match="abort"):
        async with db_session.begin_nested():
            rec = await ss.create(
                test_user,
                SessionCreateSchema(user_id=test_user, title="txn-rollback"),
            )
            await ms.add_message(
                rec.id,
                test_user,
                MessageCreateSchema(sender_type=SenderType.USER, content="body"),
                idempotency_key=None,
            )
            raise RuntimeError("abort")

    n = (
        await db_session.execute(
            select(func.count()).select_from(ChatSessionModel).where(
                ChatSessionModel.user_id == test_user,
                ChatSessionModel.title == "txn-rollback",
            )
        )
    ).scalar_one()
    assert n == 0
