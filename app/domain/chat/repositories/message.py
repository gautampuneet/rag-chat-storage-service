from uuid import UUID

from sqlalchemy import select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import MessageCursor
from app.domain.chat.models.message import ChatMessageModel
from app.domain.chat.models.session import ChatSessionModel
from app.domain.chat.repositories.filters import skip_soft_deleted
from app.domain.chat.schemas.message import MessageCreateSchema


class MessageRepository:
    """Persistence for chat messages (session-scoped, soft-delete aware)."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_idempotency_key(
        self, session_id: UUID, key: str
    ) -> ChatMessageModel | None:
        result = await self._session.execute(
            select(ChatMessageModel).where(
                ChatMessageModel.session_id == session_id,
                ChatMessageModel.idempotency_key == key,
                *skip_soft_deleted(ChatMessageModel),
            )
        )
        return result.scalar_one_or_none()

    async def create(
        self,
        session_id: UUID,
        payload: MessageCreateSchema,
        idempotency_key: str | None = None,
    ) -> ChatMessageModel:
        message = ChatMessageModel(
            session_id=session_id,
            sender_type=payload.sender_type,
            content=payload.content,
            retrieval_context=payload.retrieval_context,
            idempotency_key=idempotency_key,
        )
        self._session.add(message)
        await self._session.flush()
        await self._session.refresh(message)
        return message

    async def list_by_session(
        self,
        session_id: UUID,
        limit: int,
        cursor: MessageCursor | None,
    ) -> list[ChatMessageModel]:
        base_where = (
            ChatMessageModel.session_id == session_id,
            *skip_soft_deleted(ChatMessageModel),
            *skip_soft_deleted(ChatSessionModel),
        )

        q = (
            select(ChatMessageModel)
            .join(ChatSessionModel, ChatSessionModel.id == ChatMessageModel.session_id)
            .where(*base_where)
            .order_by(ChatMessageModel.created_at.asc(), ChatMessageModel.id.asc())
        )
        if cursor is not None:
            q = q.where(
                tuple_(ChatMessageModel.created_at, ChatMessageModel.id)
                > tuple_(cursor.created_at, cursor.id)
            )
        q = q.limit(limit + 1)
        return list((await self._session.execute(q)).scalars().all())
