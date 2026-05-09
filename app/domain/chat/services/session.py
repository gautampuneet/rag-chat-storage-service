from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import SessionCursor, encode_session_cursor
from app.domain.chat.repositories.session import SessionRepository
from app.domain.chat.schemas.base import CursorPageSchema
from app.domain.chat.schemas.session import (
    SessionCreateSchema,
    SessionRenameSchema,
    SessionResponseSchema,
)
from app.middleware.exception_handler import ForbiddenError, SessionNotFoundError


class SessionService:
    """Session CRUD, listing, and soft delete; enforces per-user access."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._repo = SessionRepository(session)

    async def _ensure_active_owned(self, session_id: UUID, owner_id: str):
        owned = await self._repo.get_owned(session_id, owner_id, include_deleted=False)
        if owned is not None:
            return owned
        if await self._repo.get_active_for_other_user(session_id, owner_id):
            raise ForbiddenError()
        raise SessionNotFoundError()

    async def create(self, owner_id: str, payload: SessionCreateSchema) -> SessionResponseSchema:
        """
        Persist a new session for ``owner_id``.

        Args:
            owner_id: Session owner (must match ``payload.user_id`` at the route).
            payload: Title and declared owner.

        Returns:
            Serialized session row.
        """
        record = await self._repo.create(owner_id, payload)
        return SessionResponseSchema.model_validate(record)

    async def list_sessions(
        self,
        owner_id: str,
        limit: int,
        cursor: SessionCursor | None,
    ) -> CursorPageSchema[SessionResponseSchema]:
        """
        List non-deleted sessions for a user, newest first (keyset pagination).

        Args:
            owner_id: User whose sessions to list.
            limit: Page size (repository fetches one extra to set ``has_more``).
            cursor: Opaque cursor from a previous page, if any.

        Returns:
            Page of sessions plus next cursor when more rows exist.
        """
        rows = await self._repo.list_by_user(owner_id, limit, cursor)
        has_more = len(rows) > limit
        page = rows[:limit]
        next_c: str | None = None
        if has_more and page:
            tail = page[-1]
            next_c = encode_session_cursor(SessionCursor(updated_at=tail.updated_at, id=tail.id))
        return CursorPageSchema(
            items=[SessionResponseSchema.model_validate(r) for r in page],
            next_cursor=next_c,
            has_more=has_more,
            limit=limit,
        )

    async def rename(
        self, session_id: UUID, owner_id: str, payload: SessionRenameSchema
    ) -> SessionResponseSchema:
        """
        Rename an active session owned by ``owner_id``.

        Args:
            session_id: Target session id.
            owner_id: Declared owner (403 if session belongs to another user).
            payload: New title.

        Returns:
            Updated session.
        """
        await self._ensure_active_owned(session_id, owner_id)
        record = await self._repo.rename(session_id, owner_id, payload.title)
        if record is None:
            raise SessionNotFoundError()
        return SessionResponseSchema.model_validate(record)

    async def set_favorite(
        self, session_id: UUID, owner_id: str, is_favorite: bool
    ) -> SessionResponseSchema:
        """
        Toggle favorite on an active session.

        Args:
            session_id: Target session id.
            owner_id: Declared owner.
            is_favorite: New flag value.

        Returns:
            Updated session.
        """
        await self._ensure_active_owned(session_id, owner_id)
        record = await self._repo.set_favorite(session_id, owner_id, is_favorite)
        if record is None:
            raise SessionNotFoundError()
        return SessionResponseSchema.model_validate(record)

    async def soft_delete(self, session_id: UUID, owner_id: str) -> None:
        """
        Idempotently soft-delete a session and cascade to its messages.

        Args:
            session_id: Session to delete.
            owner_id: Declared owner.
        """
        owned = await self._repo.get_owned(session_id, owner_id, include_deleted=True)
        if owned is not None:
            if not owned.is_deleted:
                await self._repo.soft_delete_cascade(session_id, owner_id)
            return
        if await self._repo.get_active_for_other_user(session_id, owner_id):
            raise ForbiddenError()
        raise SessionNotFoundError()
