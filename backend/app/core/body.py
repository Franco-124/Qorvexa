"""Reading request bodies that must be limited in size before they are parsed."""

from fastapi import Request

from app.core.errors import ApiError, ErrorCode


async def read_json_body(request: Request, max_bytes: int) -> bytes:
    """The raw JSON body. Reading stops as soon as it is over the limit."""
    media_type = request.headers.get("content-type", "").partition(";")[0].strip().lower()
    if media_type != "application/json":
        raise ApiError(ErrorCode.UNSUPPORTED_MEDIA_TYPE, "Content-Type must be application/json.")
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > max_bytes:
            raise ApiError(
                ErrorCode.PAYLOAD_TOO_LARGE, f"Request body is larger than {max_bytes} bytes."
            )
    return bytes(body)
