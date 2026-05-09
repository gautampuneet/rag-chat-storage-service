from datetime import datetime

from sqlalchemy import Boolean, DateTime, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import DBBaseModel


class ChatSessionModel(DBBaseModel):
    """User-scoped chat session; indexes support list + keyset pagination."""

    __tablename__ = "chat_sessions"

    __table_args__ = (
        Index("ix_chat_sessions_user_id_is_deleted", "user_id", "is_deleted"),
        Index("ix_chat_sessions_user_active_cursor", "user_id", "is_deleted", "updated_at", "id"),
        Index("ix_chat_sessions_created_at", "created_at"),
    )

    user_id: Mapped[str] = mapped_column(String(255), nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    is_favorite: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
    is_deleted: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
