from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "X-XSS-Protection": "0",
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    "Content-Security-Policy": "default-src 'self'",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}

_SWAGGER_PATHS = frozenset({"/docs", "/docs/oauth2-redirect"})
_SWAGGER_CSP = (
    "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:"
)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Adds security headers to every response (equivalent to helmet in Node).

    Swagger UI uses local assets and FastAPI renders its initialization inline.
    The built-in ReDoc page loads its assets from an external CDN.
    """

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        for header, value in SECURITY_HEADERS.items():
            if header == "Content-Security-Policy" and response.status_code == 200:
                if request.url.path == "/redoc":
                    continue
                if request.url.path in _SWAGGER_PATHS:
                    value = _SWAGGER_CSP
            response.headers.setdefault(header, value)
        return response
