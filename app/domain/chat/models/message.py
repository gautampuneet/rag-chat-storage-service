from datetime import datetime
from uuid import UUID

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Index, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

import app.domain.chat.models.session  # noqa: F401
from app.core.constants import SenderType
from app.db.base import DBBaseModel


class ChatMessageModel(DBBaseModel):
    """Message row under a session; partial unique index enforces idempotency keys."""

    __tablename__ = "chat_messages"

    __table_args__ = (
        Index("ix_chat_messages_session_id", "session_id"),
        Index(
            "ix_chat_messages_session_active_cursor",
            "session_id",
            "is_deleted",
            "created_at",
            "id",
        ),
        Index("ix_chat_messages_created_at", "created_at"),
        Index(
            "uq_chat_messages_session_idem_partial",
            "session_id",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL AND is_deleted IS NOT TRUE"),
        ),
    )

    session_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("chat_sessions.id", ondelete="CASCADE"),
        nullable=False,
    )
    sender_type: Mapped[SenderType] = mapped_column(
        Enum(
            SenderType,
            name="sender_type_enum",
            values_callable=lambda cls: [e.value for e in cls],
        ),
        nullable=False,
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    retrieval_context: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
