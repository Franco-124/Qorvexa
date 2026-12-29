"""The single error shape of the API (API_CONTRACTS §1.2) and the handlers that produce it."""

from collections.abc import Mapping, Sequence
from enum import StrEnum

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.context import current_request_id


class ErrorCode(StrEnum):
    BAD_REQUEST = "bad_request"
    UNAUTHENTICATED = "unauthenticated"
    FORBIDDEN = "forbidden"
    NOT_FOUND = "not_found"
    CONFLICT = "conflict"
    PAYLOAD_TOO_LARGE = "payload_too_large"
    UNSUPPORTED_MEDIA_TYPE = "unsupported_media_type"
    VALIDATION_ERROR = "validation_error"
    RATE_LIMITED = "rate_limited"
    INTERNAL_ERROR = "internal_error"
    UNAVAILABLE = "unavailable"


STATUS_BY_CODE: Mapping[ErrorCode, int] = {
    ErrorCode.BAD_REQUEST: 400,
    ErrorCode.UNAUTHENTICATED: 401,
    ErrorCode.FORBIDDEN: 403,
    ErrorCode.NOT_FOUND: 404,
    ErrorCode.CONFLICT: 409,
    ErrorCode.PAYLOAD_TOO_LARGE: 413,
    ErrorCode.UNSUPPORTED_MEDIA_TYPE: 415,
    ErrorCode.VALIDATION_ERROR: 422,
    ErrorCode.RATE_LIMITED: 429,
    ErrorCode.INTERNAL_ERROR: 500,
    ErrorCode.UNAVAILABLE: 503,
}
_CODE_BY_STATUS = {status: code for code, status in STATUS_BY_CODE.items()}


class ErrorDetail(BaseModel):
    field: str
    issue: str


class ErrorBody(BaseModel):
    code: ErrorCode
    message: str
    details: list[ErrorDetail] = []


class ErrorResponse(BaseModel):
    error: ErrorBody
    request_id: str | None


class ApiError(Exception):
    """Raise from any layer to return a contract error. ``message`` must be safe to show."""

    def __init__(
        self,
        code: ErrorCode,
        message: str,
        details: Sequence[ErrorDetail] = (),
        headers: Mapping[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = list(details)
        self.headers = dict(headers or {})


def error_response(
    code: ErrorCode,
    message: str,
    details: Sequence[ErrorDetail] = (),
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    body = ErrorResponse(
        error=ErrorBody(code=code, message=message, details=list(details)),
        request_id=current_request_id.get(),
    )
    return JSONResponse(body.model_dump(mode="json"), STATUS_BY_CODE[code], headers=headers)


def _code_for_status(status: int) -> ErrorCode:
    fallback = ErrorCode.INTERNAL_ERROR if status >= 500 else ErrorCode.BAD_REQUEST
    return _CODE_BY_STATUS.get(status, fallback)


async def _handle_api_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ApiError)  # noqa: S101 - registered for ApiError only
    return error_response(exc.code, exc.message, exc.details, exc.headers)


async def _handle_http_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)  # noqa: S101 - registered for it only
    code = _code_for_status(exc.status_code)
    response = error_response(code, str(exc.detail), headers=exc.headers)
    response.status_code = exc.status_code
    return response


async def _handle_validation_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)  # noqa: S101 - registered for it only
    errors = exc.errors()
    if any(error.get("type") == "json_invalid" for error in errors):
        return error_response(ErrorCode.BAD_REQUEST, "Request body is not valid JSON.")
    # Input values are never echoed back: only the location and the rule that failed.
    details = [
        ErrorDetail(
            field=".".join(str(part) for part in error["loc"][1:]),
            # Pydantic adds the prefix to the message of our own validators.
            issue=error["msg"].removeprefix("Value error, "),
        )
        for error in errors
    ]
    if all(error["loc"][0] == "query" and error["type"] == "literal_error" for error in errors):
        return error_response(ErrorCode.BAD_REQUEST, "Unknown query parameter value.", details)
    return error_response(ErrorCode.VALIDATION_ERROR, "Request validation failed.", details)


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ApiError, _handle_api_error)
    app.add_exception_handler(StarletteHTTPException, _handle_http_error)
    app.add_exception_handler(RequestValidationError, _handle_validation_error)
