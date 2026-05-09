from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict

T = TypeVar("T")


class BaseSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class CursorPageSchema(BaseSchema, Generic[T]):
    items: list[T]
    next_cursor: str | None = None
    has_more: bool
    limit: int
