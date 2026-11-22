"""Pure-ASGI middlewares: request context + access log, and streaming body-size limit."""

import logging
import time
import uuid

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import get_settings
from app.core.context import request_id_var
from app.core.exceptions import RequestTooLargeError, error_response

logger = logging.getLogger("nisf.request")

_MAX_REQUEST_ID_LEN = 64


def _clean_request_id(raw: str | None) -> str:
    if raw and len(raw) <= _MAX_REQUEST_ID_LEN and raw.replace("-", "").replace("_", "").isalnum():
        return raw
    return str(uuid.uuid4())


class RequestContextMiddleware:
    """Assigns a request id, echoes it as X-Request-ID, and writes one access-log line."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = dict(scope.get("headers") or [])
        request_id = _clean_request_id(headers.get(b"x-request-id", b"").decode("latin-1") or None)
        token = request_id_var.set(request_id)
        scope.setdefault("state", {})["request_id"] = request_id
        started = time.perf_counter()
        status_holder = {"code": 500}

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                status_holder["code"] = message["status"]
                response_headers = list(message.get("headers") or [])
                response_headers.append((b"x-request-id", request_id.encode()))
                message["headers"] = response_headers
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            logger.info(
                "request_completed",
                extra={
                    "stage": "http",
                    "method": scope.get("method"),
                    "path": scope.get("path"),
                    "status_code": status_holder["code"],
                    "elapsed_ms": round((time.perf_counter() - started) * 1000, 2),
                },
            )
            request_id_var.reset(token)


class BodySizeLimitMiddleware:
    """Rejects oversized bodies by counting the real stream, not trusting Content-Length."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        limit = get_settings().max_request_bytes
        error = RequestTooLargeError(f"Request body exceeds the {limit} byte limit.")
        headers = dict(scope.get("headers") or [])
        declared = headers.get(b"content-length")
        if declared and declared.isdigit() and int(declared) > limit:
            response = error_response(error.status_code, error.code, error.message)
            await response(scope, receive, send)
            return

        received = 0
        exceeded = False
        replaced = False

        async def counting_receive() -> Message:
            nonlocal received, exceeded
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    exceeded = True
                    raise error
            return message

        async def send_wrapper(message: Message) -> None:
            # FastAPI turns body-read errors into a generic 400; once the limit was breached we
            # replace whatever the app produced with the proper 413 envelope.
            nonlocal replaced
            if exceeded:
                if message["type"] == "http.response.start" and not replaced:
                    replaced = True
                    response = error_response(error.status_code, error.code, error.message)
                    await response(scope, receive, send)
                return
            await send(message)

        await self.app(scope, counting_receive, send_wrapper)
