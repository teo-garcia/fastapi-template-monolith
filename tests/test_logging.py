import asyncio
import json
import logging
from collections.abc import AsyncIterator, Iterator

import pytest
import structlog
from httpx import ASGITransport, AsyncClient
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.config.settings import get_settings
from app.shared.logging.config import configure_logging


@pytest.fixture
def production_logging(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    # Exercise the real renderer while preserving pytest's logging handlers.
    monkeypatch.setattr(get_settings(), "otel_enabled", False)
    config = structlog.get_config()
    for name in ("", "uvicorn", "uvicorn.error", "uvicorn.access"):
        logger = logging.getLogger(name)
        for attr in ("handlers", "level", "propagate", "disabled"):
            monkeypatch.setattr(logger, attr, getattr(logger, attr))
        logger.handlers = []
    try:
        yield
    finally:
        structlog.configure(**config)


@pytest.mark.e2e
@pytest.mark.usefixtures("production_logging")
async def test_correlated_request_logs(capsys: pytest.CaptureFixture[str]) -> None:
    from app.main import create_app

    configure_logging()

    app = create_app()

    @app.get("/probe/{item}")
    async def probe(item: str) -> str:
        if item == "private-error":
            raise RuntimeError(item)
        if item == "private-db":
            raise SQLAlchemyError(item)
        if item == "private-duplicate":
            raise IntegrityError(item, {}, ValueError(item))
        return item

    tracer = TracerProvider().get_tracer(__name__)
    with tracer.start_as_current_span("probe"):
        context = trace.get_current_span().get_span_context()
        async with AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test"
        ) as c:
            responses = await asyncio.gather(
                c.get("/probe/private-ok?private-query", headers={"x-request-id": "req1", "authorization": "private"}),
                c.get("/probe/private-error", headers={"x-request-id": "req2"}),
                c.get("/probe/private-db"),
                c.get("/probe/private-duplicate"),
                c.post("/api/v1/tasks", json={"private": True}, headers={"x-request-id": "invalid private"}),
                c.get("/private-unmatched"),
            )
    logging.getLogger("uvicorn.access").info("private")
    logging.getLogger("uvicorn.error").error("private", exc_info=RuntimeError("private"))
    captured = capsys.readouterr()
    assert "private" not in captured.out + captured.err
    events = [json.loads(line) for line in captured.out.splitlines()]
    requests = [event for event in events if event["event"] == "request"]
    assert len(requests) == len(responses)
    assert [response.status_code for response in responses] == [200, 500, 500, 409, 422, 404]
    assert responses[0].headers["x-request-id"] == "req1"
    assert responses[1].headers["x-request-id"] == "req2"
    assert len({response.headers["x-request-id"] for response in responses}) == len(responses)
    for index, response in enumerate(responses):
        request_id = response.headers["x-request-id"]
        assert request_id == response.json()["meta"]["requestId"]
        (event,) = [event for event in requests if event["request_id"] == request_id]
        assert event["trace_id"] == f"{context.trace_id:032x}"
        assert event["span_id"] == f"{context.span_id:016x}"
        assert event["method"] == response.request.method
        assert event["status"] == response.status_code
        assert event["duration_ms"] >= 0
        assert event["timestamp"]
        assert event["route"] == (["/probe/{item}"] * 4 + ["/api/v1/tasks", "unmatched"])[index]
        assert event["level"] == ["info", "error", "error", "warning", "warning", "warning"][index]
        if index in (1, 2):
            assert event["error_kind"] == ("database" if index == 2 else "application")


@pytest.mark.usefixtures("production_logging")
async def test_seed_failure_is_safe(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    from app import seed

    async def fail() -> None:
        raise RuntimeError("private")

    monkeypatch.setattr(get_settings(), "log_json", True)
    monkeypatch.setattr(seed, "seed", fail)
    with pytest.raises(SystemExit) as exc:
        await seed.main()
    assert exc.value.code == 1
    captured = capsys.readouterr()
    assert "private" not in captured.out + captured.err
    assert json.loads(captured.out)["event"] == "seed_failed"


@pytest.mark.usefixtures("production_logging")
async def test_client_disconnect(capsys: pytest.CaptureFixture[str]) -> None:
    from starlette.types import Message

    from app.main import create_app

    configure_logging()

    async def disconnect() -> Message:
        return {"type": "http.disconnect"}

    async def send(message: Message) -> None:
        pass

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/v1/tasks",
        "query_string": b"",
        "headers": [(b"x-request-id", b"req3"), (b"content-type", b"application/json")],
        "client": ("127.0.0.1", 1234),
    }
    await create_app()(scope, disconnect, send)
    events = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    (event,) = [event for event in events if event["event"] == "request"]
    assert event["status"] == 499
    assert event["request_id"] == "req3"
    assert event["error_kind"] == "client_disconnect"


@pytest.mark.e2e
@pytest.mark.usefixtures("production_logging")
@pytest.mark.parametrize(
    ("method", "path", "route", "operation"),
    [
        ("GET", "/api/v1/tasks", "/api/v1/tasks", "find_all"),
        ("DELETE", "/api/v1/tasks/123", "/api/v1/tasks/{id}", "delete"),
    ],
)
async def test_disconnect_during_handler(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    method: str,
    path: str,
    route: str,
    operation: str,
) -> None:
    import socket

    import uvicorn

    from app.main import create_app
    from app.modules.tasks.service import TasksService

    configure_logging()
    entered = asyncio.Event()
    release = asyncio.Event()

    async def delayed_service(*args: object, **kwargs: object) -> tuple[list[object], int] | None:
        entered.set()
        await release.wait()
        return ([], 0) if operation == "find_all" else None

    monkeypatch.setattr(TasksService, operation, delayed_service)
    config = uvicorn.Config(create_app(), log_config=None, lifespan="off", access_log=False)
    server = uvicorn.Server(config)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        host, port = sock.getsockname()
        task = asyncio.create_task(server.serve(sockets=[sock]))
        try:
            async with asyncio.timeout(5):
                _, writer = await asyncio.open_connection(host, port)
                writer.write(f"{method} {path} HTTP/1.1\r\nHost: localhost\r\nX-Request-ID: delayed\r\n\r\n".encode())
                await writer.drain()
                await entered.wait()
                writer.close()
                await writer.wait_closed()
                await asyncio.sleep(0.05)
        finally:
            release.set()
            server.should_exit = True
            await task

    events = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    (event,) = [event for event in events if event["event"] == "request"]
    assert event["status"] == 499
    assert event["method"] == method
    assert event["route"] == route
    assert event["request_id"] == "delayed"
    assert event["error_kind"] == "client_disconnect"


@pytest.mark.usefixtures("production_logging")
async def test_chunked_request_body_arrives_intact(capsys: pytest.CaptureFixture[str]) -> None:
    from fastapi import Request

    from app.main import create_app

    configure_logging()
    app = create_app()

    @app.post("/upload")
    async def upload(request: Request) -> str:
        return (await request.body()).decode()

    async def chunks() -> AsyncIterator[bytes]:
        yield b"private-"
        yield b"payload"

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/upload", content=chunks())
    assert response.json()["data"] == "private-payload"
    captured = capsys.readouterr()
    assert "private" not in captured.out + captured.err
    events = [json.loads(line) for line in captured.out.splitlines()]
    (event,) = [event for event in events if event["event"] == "request"]
    assert event["status"] == 200


@pytest.mark.parametrize(
    "header",
    [(b"expect", b"100-continue"), (b"content-length", b"7"), (b"transfer-encoding", b"chunked")],
)
async def test_get_does_not_start_an_upload_before_the_handler_requests_it(header: tuple[bytes, bytes]) -> None:
    from unittest.mock import AsyncMock

    from starlette.types import Receive, Scope, Send

    from app.shared.middleware.logging_mw import LoggingMiddleware

    async def reject(scope: Scope, receive: Receive, send: Send) -> None:
        await asyncio.sleep(0)
        await send({"type": "http.response.start", "status": 403})
        await send({"type": "http.response.body", "body": b""})

    receive = AsyncMock(return_value={"type": "http.request", "body": b"private"})
    await LoggingMiddleware(reject)({"type": "http", "method": "GET", "headers": [header]}, receive, AsyncMock())
    receive.assert_not_awaited()
