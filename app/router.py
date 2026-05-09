from fastapi import APIRouter, Depends

from app.core.security import require_api_key
from app.domain.chat.http import chat_router

api_router = APIRouter(dependencies=[Depends(require_api_key)])
api_router.include_router(chat_router)
