from fastapi import HTTPException
from starlette.status import (
    HTTP_400_BAD_REQUEST,
    HTTP_401_UNAUTHORIZED,
    HTTP_403_FORBIDDEN,
    HTTP_404_NOT_FOUND,
)


class AppException(HTTPException):
    """HTTP error carrying a stable `code` for JSON clients (separate from status)."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(status_code=status_code, detail=message)
        self.code = code
        self.message = message


class UnauthorizedError(AppException):
    def __init__(self, message: str = "Authentication required.") -> None:
        super().__init__(HTTP_401_UNAUTHORIZED, code="UNAUTHORIZED", message=message)


class ForbiddenError(AppException):
    def __init__(self, message: str = "You do not have access to this resource.") -> None:
        super().__init__(HTTP_403_FORBIDDEN, code="FORBIDDEN", message=message)


class SessionNotFoundError(AppException):
    def __init__(self) -> None:
        super().__init__(
            HTTP_404_NOT_FOUND,
            code="SESSION_NOT_FOUND",
            message="Session does not exist.",
        )


class BadCursorError(AppException):
    def __init__(self) -> None:
        super().__init__(
            HTTP_400_BAD_REQUEST,
            code="BAD_CURSOR",
            message="Invalid pagination cursor.",
        )
