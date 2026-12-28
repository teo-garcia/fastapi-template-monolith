from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi.middleware import SlowAPIMiddleware

from app.config.settings import get_settings
from app.modules.tasks.router import router as tasks_router
from app.shared.database.engine import dispose_engine
from app.shared.exceptions.handlers import register_exception_handlers
from app.shared.health.router import router as health_router
from app.shared.logging.config import configure_logging
from app.shared.metrics.middleware import MetricsMiddleware
from app.shared.metrics.router import router as metrics_router
from app.shared.middleware.logging_mw import LoggingMiddleware
from app.shared.middleware.request_id import RequestIdMiddleware
from app.shared.middleware.response_envelope import ResponseEnvelopeMiddleware
from app.shared.middleware.security_headers import SecurityHeadersMiddleware
from app.shared.openapi.docs import mount_swagger_ui
from app.shared.openapi.envelope import custom_openapi
from app.shared.rate_limit import client_address_resolver
from app.shared.redis.client import redis_client
from app.shared.telemetry import configure_telemetry, shutdown_telemetry

logger = structlog.get_logger("app")


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    settings = get_settings()
    configure_logging(log_level=settings.log_level, json_output=settings.log_json)
    await logger.ainfo("starting", app=settings.app_name, version=settings.app_version)
    yield
    await logger.ainfo("shutting_down")
    await redis_client.aclose()
    await dispose_engine()
    shutdown_telemetry()


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        docs_url=None,
        redoc_url="/redoc" if settings.docs_enabled else None,
        openapi_url="/openapi.json" if settings.docs_enabled else None,
        lifespan=lifespan,
    )
    configure_telemetry(settings, app)
    if app.openapi_url is not None:
        mount_swagger_ui(app, app.openapi_url)

    # Middleware stack (last added = first executed). The rate limiter is added
    # first so rejected requests still get request IDs, security headers, logs,
    # and metrics from the outer middleware.
    app.add_middleware(SlowAPIMiddleware)
    if settings.metrics_enabled:
        app.add_middleware(MetricsMiddleware)
    app.add_middleware(ResponseEnvelopeMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)

    if settings.cors_enabled:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=[settings.cors_origin],
            allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"],
            allow_credentials=True,
            allow_headers=["*"],
        )

    app.add_middleware(LoggingMiddleware)
    app.add_middleware(RequestIdMiddleware)

    # Rate limiting
    from slowapi import Limiter

    limiter = Limiter(
        key_func=client_address_resolver(settings.trust_proxy_hops),
        default_limits=[settings.throttle_limit],
        headers_enabled=True,
        storage_uri=settings.redis_url,
        in_memory_fallback_enabled=True,
        swallow_errors=True,
        storage_options={"socket_connect_timeout": 1, "socket_timeout": 1},  # type: ignore[dict-item]
    )
    app.state.limiter = limiter

    # Exception handlers
    register_exception_handlers(app)

    @app.get("/")
    async def service_info() -> dict[str, str]:
        return {
            "name": settings.app_name,
            "status": "ok",
            "version": settings.app_version,
        }

    # Routers (health and metrics are outside the API prefix)
    app.include_router(health_router)
    if settings.metrics_enabled:
        app.include_router(metrics_router)
    app.include_router(tasks_router, prefix=settings.api_prefix)

    unthrottled_paths = {
        "/",
        "/docs",
        "/docs/oauth2-redirect",
        "/health",
        "/health/live",
        "/health/ready",
        "/metrics",
        "/openapi.json",
        "/redoc",
    }
    for route in app.routes:
        if getattr(route, "path", None) in unthrottled_paths:
            limiter.exempt(route.endpoint)  # type: ignore[attr-defined,no-untyped-call]

    # Documented after the routers are mounted so every operation is wrapped.
    app.openapi = lambda: custom_openapi(app)  # type: ignore[method-assign]

    return app


app = create_app()
