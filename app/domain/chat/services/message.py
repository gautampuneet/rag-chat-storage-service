from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import MessageCursor, encode_message_cursor
from app.domain.chat.repositories.message import MessageRepository
from app.domain.chat.repositories.session import SessionRepository
from app.domain.chat.schemas.base import CursorPageSchema
from app.domain.chat.schemas.message import MessageCreateSchema, MessageResponseSchema
from app.middleware.exception_handler import ForbiddenError, SessionNotFoundError


class MessageService:
    """Create and list messages under a session; handles idempotency races."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._repo = MessageRepository(session)
        self._session_repo = SessionRepository(session)

    async def _ensure_active_owned(self, session_id: UUID, owner_id: str) -> None:
        owned = await self._session_repo.get_owned(session_id, owner_id, include_deleted=False)
        if owned is not None:
            return
        if await self._session_repo.get_active_for_other_user(session_id, owner_id):
            raise ForbiddenError()
        raise SessionNotFoundError()

    async def add_message(
        self,
        session_id: UUID,
        owner_id: str,
        payload: MessageCreateSchema,
        idempotency_key: str | None = None,
    ) -> MessageResponseSchema:
        """
        Insert a message or return the existing row for the same idempotency key.

        Args:
            session_id: Parent session.
            owner_id: Declared owner (must match session).
            payload: Sender, content, optional retrieval context.
            idempotency_key: When set, deduplicates concurrent creates for this session.

        Returns:
            New or existing message as API schema.
        """
        await self._ensure_active_owned(session_id, owner_id)

        if idempotency_key:
            existing = await self._repo.get_by_idempotency_key(session_id, idempotency_key)
            if existing:
                return MessageResponseSchema.model_validate(existing)

        try:
            record = await self._repo.create(session_id, payload, idempotency_key)
        except IntegrityError:
            await self._session.rollback()
            if idempotency_key:
                existing = await self._repo.get_by_idempotency_key(session_id, idempotency_key)
                if existing:
                    return MessageResponseSchema.model_validate(existing)
            raise

        return MessageResponseSchema.model_validate(record)

    async def list_messages(
        self,
        session_id: UUID,
        owner_id: str,
        limit: int,
        cursor: MessageCursor | None,
    ) -> CursorPageSchema[MessageResponseSchema]:
        """
        List messages in session order (oldest first) with keyset pagination.

        Args:
            session_id: Session to read from.
            owner_id: Declared owner (must match session).
            limit: Page size.
            cursor: Opaque cursor from a prior page, if any.

        Returns:
            Message page with optional ``next_cursor``.
        """
        await self._ensure_active_owned(session_id, owner_id)
        rows = await self._repo.list_by_session(session_id, limit, cursor)
        has_more = len(rows) > limit
        page = rows[:limit]
        next_c: str | None = None
        if has_more and page:
            tail = page[-1]
            next_c = encode_message_cursor(
                MessageCursor(created_at=tail.created_at, id=tail.id)
            )
        return CursorPageSchema(
            items=[MessageResponseSchema.model_validate(r) for r in page],
            next_cursor=next_c,
            has_more=has_more,
            limit=limit,
        )
