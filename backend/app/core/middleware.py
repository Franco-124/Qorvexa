"""ASGI middleware that assigns request IDs, logs requests and catches unhandled errors."""

import logging
import re
import time

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.context import REQUEST_ID_HEADER, current_request_id, new_request_id
from app.core.errors import ErrorCode, error_response

logger = logging.getLogger("qorvexa.request")

_VALID_INCOMING = re.compile(r"[A-Za-z0-9._:-]{1,128}")


def _incoming_request_id(scope: Scope) -> str | None:
    value = Headers(scope=scope).get(REQUEST_ID_HEADER)
    return value if value is not None and _VALID_INCOMING.fullmatch(value) else None


class RequestContextMiddleware:
    """Assign a request ID, echo it on every response, log the request, catch unhandled errors.

    Responses have private data, and once a new API key, so nothing may store them.

    Unhandled exceptions are turned into ``500 internal_error`` here rather than in a FastAPI
    exception handler, because those run outside the middleware stack, after the request ID
    is gone.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = _incoming_request_id(scope) or new_request_id()
        token = current_request_id.set(request_id)
        started = time.perf_counter()
        status = 500
        response_started = False

        async def send_with_id(message: Message) -> None:
            nonlocal status, response_started
            if message["type"] == "http.response.start":
                response_started = True
                status = message["status"]
                headers = MutableHeaders(scope=message)
                headers[REQUEST_ID_HEADER] = request_id
                headers["Cache-Control"] = "no-store"
                headers["X-Content-Type-Options"] = "nosniff"
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        except Exception:
            logger.exception("unhandled_error")
            if response_started:
                raise
            response = error_response(ErrorCode.INTERNAL_ERROR, "Internal server error.")
            await response(scope, receive, send_with_id)
        finally:
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            logger.info(
                "request",
                extra={
                    "method": scope["method"],
                    "path": scope["path"],
                    "status": status,
                    "duration_ms": duration_ms,
                },
            )
            current_request_id.reset(token)
