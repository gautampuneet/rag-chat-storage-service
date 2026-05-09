"""Chat HTTP API (sessions + messages)."""

from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.status import HTTP_200_OK, HTTP_201_CREATED, HTTP_204_NO_CONTENT

from app.core.pagination import decode_message_cursor, decode_session_cursor
from app.core.rate_limiter import configured_rate_limit, limiter
from app.db.session import get_db
from app.domain.chat.schemas import (
    CursorPageSchema,
    MessageCreateSchema,
    MessageResponseSchema,
    SessionCreateSchema,
    SessionRenameSchema,
    SessionResponseSchema,
)
from app.domain.chat.services.message import MessageService
from app.domain.chat.services.session import SessionService
from app.middleware.exception_handler import BadCursorError

sessions = APIRouter()


def get_session_service(db: AsyncSession = Depends(get_db)) -> SessionService:
    return SessionService(db)


def _decode_session_cursor_optional(raw: str | None):
    if not raw:
        return None
    try:
        return decode_session_cursor(raw)
    except Exception:
        raise BadCursorError() from None


@sessions.post(
    "",
    response_model=SessionResponseSchema,
    status_code=HTTP_201_CREATED,
)
@limiter.limit(configured_rate_limit)
async def create_session(
    request: Request,
    payload: SessionCreateSchema,
    service: SessionService = Depends(get_session_service),
) -> SessionResponseSchema:
    return await service.create(payload.user_id, payload)


@sessions.get(
    "",
    response_model=CursorPageSchema[SessionResponseSchema],
    status_code=HTTP_200_OK,
)
@limiter.limit(configured_rate_limit)
async def list_sessions(
    request: Request,
    user_id: str = Query(..., min_length=1, max_length=255, description="Owner (`chat_sessions.user_id`)."),
    limit: int = Query(20, ge=1, le=100),
    cursor: str | None = Query(None),
    service: SessionService = Depends(get_session_service),
) -> CursorPageSchema[SessionResponseSchema]:
    return await service.list_sessions(user_id, limit, _decode_session_cursor_optional(cursor))


@sessions.patch(
    "/{session_id}/rename",
    response_model=SessionResponseSchema,
    status_code=HTTP_200_OK,
)
@limiter.limit(configured_rate_limit)
async def rename_session(
    request: Request,
    session_id: UUID,
    payload: SessionRenameSchema,
    user_id: str = Query(..., min_length=1, max_length=255, description="Owner (`chat_sessions.user_id`)."),
    service: SessionService = Depends(get_session_service),
) -> SessionResponseSchema:
    return await service.rename(session_id, user_id, payload)


@sessions.patch(
    "/{session_id}/favorite",
    response_model=SessionResponseSchema,
    status_code=HTTP_200_OK,
)
@limiter.limit(configured_rate_limit)
async def toggle_favorite(
    request: Request,
    session_id: UUID,
    is_favorite: bool = Query(...),
    user_id: str = Query(..., min_length=1, max_length=255, description="Owner (`chat_sessions.user_id`)."),
    service: SessionService = Depends(get_session_service),
) -> SessionResponseSchema:
    return await service.set_favorite(session_id, user_id, is_favorite)


@sessions.delete(
    "/{session_id}",
    status_code=HTTP_204_NO_CONTENT,
)
@limiter.limit(configured_rate_limit)
async def delete_session(
    request: Request,
    session_id: UUID,
    user_id: str = Query(..., min_length=1, max_length=255, description="Owner (`chat_sessions.user_id`)."),
    service: SessionService = Depends(get_session_service),
) -> None:
    await service.soft_delete(session_id, user_id)


messages = APIRouter()


def get_message_service(db: AsyncSession = Depends(get_db)) -> MessageService:
    return MessageService(db)


def _decode_message_cursor_optional(raw: str | None):
    if not raw:
        return None
    try:
        return decode_message_cursor(raw)
    except Exception:
        raise BadCursorError() from None


@messages.post(
    "",
    response_model=MessageResponseSchema,
    status_code=HTTP_201_CREATED,
)
@limiter.limit(configured_rate_limit)
async def add_message(
    request: Request,
    session_id: UUID,
    payload: MessageCreateSchema,
    user_id: str = Query(..., min_length=1, max_length=255, description="Session owner for authorization."),
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    service: MessageService = Depends(get_message_service),
) -> MessageResponseSchema:
    return await service.add_message(session_id, user_id, payload, idempotency_key)


@messages.get(
    "",
    response_model=CursorPageSchema[MessageResponseSchema],
    status_code=HTTP_200_OK,
)
@limiter.limit(configured_rate_limit)
async def list_messages(
    request: Request,
    session_id: UUID,
    user_id: str = Query(..., min_length=1, max_length=255, description="Session owner for authorization."),
    limit: int = Query(50, ge=1, le=200),
    cursor: str | None = Query(None),
    service: MessageService = Depends(get_message_service),
) -> CursorPageSchema[MessageResponseSchema]:
    return await service.list_messages(
        session_id,
        user_id,
        limit,
        _decode_message_cursor_optional(cursor),
    )


chat_router = APIRouter()
chat_router.include_router(sessions, prefix="/sessions", tags=["Sessions"])
chat_router.include_router(
    messages,
    prefix="/sessions/{session_id}/messages",
    tags=["Messages"],
)
