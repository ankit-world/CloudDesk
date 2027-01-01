"""Give every request an id that appears in its response and its log lines (N3)."""

import logging
import re
from uuid import uuid4

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.logging import log_context

REQUEST_ID_HEADER = "X-Request-ID"
# Client ids are echoed and logged, so accept only short, plain values.
_SAFE_ID = re.compile(r"[A-Za-z0-9._-]{1,128}")

logger = logging.getLogger(__name__)


class RequestIdMiddleware:
    """Echo a safe `X-Request-ID` or create one, and bind it to the log context.

    Unhandled errors become a 500 here. Starlette's own handler sits outside all middleware, so
    its response would have neither the request id nor CORS headers.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        supplied = Headers(scope=scope).get(REQUEST_ID_HEADER, "")
        request_id = supplied if _SAFE_ID.fullmatch(supplied) else str(uuid4())
        response_started = False

        async def send_with_id(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        with log_context(request_id=request_id):
            try:
                await self.app(scope, receive, send_with_id)
            except Exception:
                if response_started:
                    raise  # Too late to change the response; let the server close the connection.
                logger.exception("Unhandled error")
                response = JSONResponse({"detail": "Internal server error"}, status_code=500)
                await response(scope, receive, send_with_id)
