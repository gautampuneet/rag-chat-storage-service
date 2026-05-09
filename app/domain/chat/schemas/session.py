from datetime import datetime
from uuid import UUID

from pydantic import Field

from app.domain.chat.schemas.base import BaseSchema


class SessionCreateSchema(BaseSchema):
    user_id: str = Field(..., min_length=1, max_length=255)
    title: str = Field(..., min_length=1, max_length=500)


class SessionRenameSchema(BaseSchema):
    title: str = Field(..., min_length=1, max_length=500)


class SessionResponseSchema(BaseSchema):
    id: UUID
    user_id: str
    title: str
    is_favorite: bool
    is_deleted: bool
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None
