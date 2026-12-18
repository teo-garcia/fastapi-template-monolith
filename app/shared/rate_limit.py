import ipaddress
from collections.abc import Callable

from starlette.requests import Request

UNKNOWN_CLIENT = "unknown"


def client_address_resolver(trust_proxy_hops: int) -> Callable[[Request], str]:
    """Rate-limit key: the socket peer, or the Nth X-Forwarded-For entry from the right.

    With 0 hops the header is ignored. Proxies append to the right, so counting
    from the right skips anything a client put on the left. The server must not
    rewrite the peer from the header itself (see gunicorn.conf.py).
    """

    def resolve(request: Request) -> str:
        peer = request.client.host if request.client else UNKNOWN_CLIENT
        if trust_proxy_hops < 1:
            return peer
        entries = [
            entry.strip() for header in request.headers.getlist("x-forwarded-for") for entry in header.split(",")
        ]
        if len(entries) < trust_proxy_hops:
            return peer
        candidate = entries[-trust_proxy_hops]
        try:
            return str(ipaddress.ip_address(candidate))
        except ValueError:
            return peer

    return resolve
