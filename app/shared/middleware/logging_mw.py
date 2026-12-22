import asyncio
import time

import structlog
from sqlalchemy.exc import SQLAlchemyError
from starlette.requests import ClientDisconnect, Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.shared.metrics.middleware import route_label

logger = structlog.get_logger("http")
HTTP_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD", "TRACE", "CONNECT"}


class LoggingMiddleware:
    """Observe the entire response, including failures before headers are sent."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        start = time.perf_counter()
        request = Request(scope)
        status = 500
        disconnected = False
        error_kind = "application"

        async def observe_receive() -> Message:
            nonlocal disconnected
            message = await receive()
            if message["type"] == "http.disconnect":
                disconnected = True
            return message

        async def observe_send(message: Message) -> None:
            nonlocal status, disconnected
            try:
                await send(message)
            except OSError:
                disconnected = True
                raise
            if message["type"] == "http.response.start":
                status = message["status"]

        try:
            await self.app(scope, observe_receive, observe_send)
        except (ClientDisconnect, asyncio.CancelledError):
            disconnected = True
            raise
        except SQLAlchemyError:
            error_kind = "database"
            raise
        finally:
            if disconnected:
                status = 499
                error_kind = "client_disconnect"
            log = logger.error if status >= 500 else logger.warning if status >= 400 else logger.info
            log(
                "request",
                method=request.method if request.method in HTTP_METHODS else "OTHER",
                route=route_label(request),
                status=status,
                duration_ms=round((time.perf_counter() - start) * 1000, 2),
                **({"error_kind": error_kind} if status >= 499 else {}),
            )
