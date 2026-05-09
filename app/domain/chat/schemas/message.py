from datetime import datetime
from uuid import UUID

from pydantic import Field

from app.core.constants import SenderType
from app.domain.chat.schemas.base import BaseSchema


class MessageCreateSchema(BaseSchema):
    sender_type: SenderType
    content: str = Field(..., min_length=1)
    retrieval_context: dict | None = None


class MessageResponseSchema(BaseSchema):
    id: UUID
    session_id: UUID
    sender_type: SenderType
    content: str
    retrieval_context: dict | None
    created_at: datetime
