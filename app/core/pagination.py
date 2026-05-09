import base64
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID


@dataclass(frozen=True)
class SessionCursor:
    updated_at: datetime
    id: UUID


@dataclass(frozen=True)
class MessageCursor:
    created_at: datetime
    id: UUID


def _dt_to_json(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def _dt_from_json(s: str) -> datetime:
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def encode_session_cursor(c: SessionCursor) -> str:
    raw = json.dumps(
        {"u": _dt_to_json(c.updated_at), "i": str(c.id)},
        separators=(",", ":"),
    ).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_session_cursor(token: str) -> SessionCursor:
    pad = "=" * (-len(token) % 4)
    raw = base64.urlsafe_b64decode(token + pad)
    data = json.loads(raw.decode())
    return SessionCursor(updated_at=_dt_from_json(data["u"]), id=UUID(data["i"]))


def encode_message_cursor(c: MessageCursor) -> str:
    raw = json.dumps(
        {"c": _dt_to_json(c.created_at), "i": str(c.id)},
        separators=(",", ":"),
    ).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_message_cursor(token: str) -> MessageCursor:
    pad = "=" * (-len(token) % 4)
    raw = base64.urlsafe_b64decode(token + pad)
    data = json.loads(raw.decode())
    return MessageCursor(created_at=_dt_from_json(data["c"]), id=UUID(data["i"]))
