from datetime import UTC, datetime
from typing import Any

import structlog
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from slowapi.errors import RateLimitExceeded
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = structlog.get_logger("exceptions")


def _request_path(request: Request) -> str:
    query = request.url.query
    return f"{request.url.path}?{query}" if query else request.url.path


def _api_error_body(
    request: Request,
    status: int,
    message: str,
    error: str,
    errors: Any = None,
) -> dict[str, Any]:
    request_id = getattr(request.state, "request_id", None)
    body = {
        "success": False,
        "statusCode": status,
        "timestamp": datetime.now(UTC).isoformat(),
        "path": _request_path(request),
        "method": request.method,
        "message": message,
        "error": error,
    }
    if request_id:
        body["meta"] = {"requestId": request_id}
    if errors is not None:
        body["errors"] = errors
    return body


async def _http_exception_handler(request: Request, exc: HTTPException | StarletteHTTPException) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content=_api_error_body(request, exc.status_code, str(exc.detail), type(exc).__name__),
    )


def _validation_details(exc: RequestValidationError) -> list[dict[str, Any]]:
    # Only location, message and type: raw input (bytes, exceptions) is not serializable.
    return [{"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]} for e in exc.errors()]


def _field_errors(details: list[dict[str, Any]]) -> dict[str, list[str]]:
    """Group messages by field: the JSON field or query parameter, a dotted path
    when nested, and `body` when the body itself is invalid."""
    errors: dict[str, list[str]] = {}
    for detail in details:
        field = ".".join(str(part) for part in detail["loc"][1:]) or "body"
        message = detail["msg"].removeprefix("Value error, ")
        message = message[:1].upper() + message[1:]
        if not message.endswith("."):
            message += "."
        errors.setdefault(field, []).append(message)
    return errors


async def _validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    details = _validation_details(exc)
    types = {detail["type"] for detail in details}
    if "json_invalid" in types:
        return JSONResponse(
            status_code=400,
            content=_api_error_body(request, 400, "Malformed JSON body", "BadRequestError"),
        )
    content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if "model_attributes_type" in types and content_type != "application/json" and not content_type.endswith("+json"):
        return JSONResponse(
            status_code=415,
            content=_api_error_body(request, 415, "Content-Type must be application/json", "UnsupportedMediaTypeError"),
        )
    return JSONResponse(
        status_code=422,
        content=_api_error_body(request, 422, "Validation failed", "ValidationError", _field_errors(details)),
    )


async def _integrity_error_handler(request: Request, exc: IntegrityError) -> JSONResponse:
    await logger.awarning("integrity_error", detail=str(exc.orig))
    return JSONResponse(
        status_code=409,
        content=_api_error_body(
            request,
            409,
            "A record with the given data already exists.",
            "ConflictError",
        ),
    )


def _rate_limit_error_handler(request: Request, exc: RateLimitExceeded) -> Response:
    # Must stay synchronous: SlowAPIMiddleware replaces async handlers with
    # slowapi's default, which does not return the error envelope.
    response: Response = JSONResponse(
        status_code=429,
        content=_api_error_body(request, 429, "Rate limit exceeded", "RateLimitError"),
    )
    limiter = getattr(request.app.state, "limiter", None)
    view_rate_limit = getattr(request.state, "view_rate_limit", None)
    if limiter is not None and view_rate_limit is not None:
        # Same header injection slowapi's default handler performs.
        response = limiter._inject_headers(response, view_rate_limit)
    return response


async def _unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    request_id = getattr(request.state, "request_id", "unknown")
    await logger.aerror("unhandled_error", exc_info=exc, request_id=request_id)
    return JSONResponse(
        status_code=500,
        content=_api_error_body(
            request,
            500,
            "An unexpected error occurred.",
            "InternalServerError",
        ),
    )


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(HTTPException, _http_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(StarletteHTTPException, _http_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, _validation_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(IntegrityError, _integrity_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(RateLimitExceeded, _rate_limit_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, _unhandled_error_handler)
