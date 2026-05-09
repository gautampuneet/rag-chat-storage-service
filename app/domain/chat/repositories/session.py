from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import func, select, tuple_, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import SessionCursor
from app.domain.chat.models.message import ChatMessageModel
from app.domain.chat.models.session import ChatSessionModel
from app.domain.chat.repositories.filters import skip_soft_deleted
from app.domain.chat.schemas.session import SessionCreateSchema


class SessionRepository:
    """Persistence for sessions; respects soft-delete flags on reads and writes."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_active_for_other_user(
        self, record_id: UUID, owner_id: str
    ) -> bool:
        row = (
            await self._session.execute(
                select(ChatSessionModel.id).where(
                    ChatSessionModel.id == record_id,
                    ChatSessionModel.user_id != owner_id,
                    *skip_soft_deleted(ChatSessionModel),
                )
            )
        ).scalar_one_or_none()
        return row is not None

    async def get_owned(
        self,
        record_id: UUID,
        owner_id: str,
        *,
        include_deleted: bool = False,
    ) -> ChatSessionModel | None:
        result = await self._session.execute(
            select(ChatSessionModel).where(
                ChatSessionModel.id == record_id,
                ChatSessionModel.user_id == owner_id,
                *skip_soft_deleted(ChatSessionModel, include_deleted=include_deleted),
            )
        )
        return result.scalar_one_or_none()

    async def list_by_user(
        self,
        user_id: str,
        limit: int,
        cursor: SessionCursor | None,
    ) -> list[ChatSessionModel]:
        base_where = (
            ChatSessionModel.user_id == user_id,
            *skip_soft_deleted(ChatSessionModel),
        )
        q = (
            select(ChatSessionModel)
            .where(*base_where)
            .order_by(ChatSessionModel.updated_at.desc(), ChatSessionModel.id.desc())
        )
        if cursor is not None:
            q = q.where(
                tuple_(ChatSessionModel.updated_at, ChatSessionModel.id)
                < tuple_(cursor.updated_at, cursor.id)
            )
        q = q.limit(limit + 1)
        rows = (await self._session.execute(q)).scalars().all()
        return list(rows)

    async def create(self, user_id: str, payload: SessionCreateSchema) -> ChatSessionModel:
        record = ChatSessionModel(user_id=user_id, title=payload.title)
        self._session.add(record)
        await self._session.flush()
        await self._session.refresh(record)
        return record

    async def rename(
        self, session_id: UUID, owner_id: str, title: str
    ) -> ChatSessionModel | None:
        await self._session.execute(
            update(ChatSessionModel)
            .where(
                ChatSessionModel.id == session_id,
                ChatSessionModel.user_id == owner_id,
                *skip_soft_deleted(ChatSessionModel),
            )
            .values(title=title, updated_at=func.now())
        )
        return await self.get_owned(session_id, owner_id, include_deleted=False)

    async def set_favorite(
        self, session_id: UUID, owner_id: str, is_favorite: bool
    ) -> ChatSessionModel | None:
        await self._session.execute(
            update(ChatSessionModel)
            .where(
                ChatSessionModel.id == session_id,
                ChatSessionModel.user_id == owner_id,
                *skip_soft_deleted(ChatSessionModel),
            )
            .values(is_favorite=is_favorite, updated_at=func.now())
        )
        return await self.get_owned(session_id, owner_id, include_deleted=False)

    async def soft_delete_cascade(self, session_id: UUID, owner_id: str) -> bool:
        """
        Soft-delete session and all non-deleted messages under it.

        Args:
            session_id: Session primary key.
            owner_id: Must match ``chat_sessions.user_id``.

        Returns:
            ``True`` if this call transitioned the session to deleted;
            ``False`` if the row is missing or was already deleted.
        """
        owned_any = (
            (
                await self._session.execute(
                    select(ChatSessionModel).where(
                        ChatSessionModel.id == session_id,
                        ChatSessionModel.user_id == owner_id,
                    )
                )
            )
            .scalars()
            .first()
        )
        if owned_any is None:
            return False
        if owned_any.is_deleted:
            return False

        now = datetime.now(tz=timezone.utc)
        await self._session.execute(
            update(ChatMessageModel)
            .where(
                ChatMessageModel.session_id == session_id,
                *skip_soft_deleted(ChatMessageModel),
            )
            .values(is_deleted=True, deleted_at=now)
        )
        await self._session.execute(
            update(ChatSessionModel)
            .where(
                ChatSessionModel.id == session_id,
                ChatSessionModel.user_id == owner_id,
                *skip_soft_deleted(ChatSessionModel),
            )
            .values(is_deleted=True, deleted_at=now)
        )
        return True
