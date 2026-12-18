import pytest
from starlette.requests import Request

from app.config.settings import Settings
from app.shared.rate_limit import client_address_resolver


def make_request(forwarded: list[str], peer: str = "10.0.0.9") -> Request:
    headers = [(b"x-forwarded-for", value.encode()) for value in forwarded]
    return Request({"type": "http", "headers": headers, "client": (peer, 1234)})


def test_zero_hops_ignores_forwarded_for() -> None:
    assert client_address_resolver(0)(make_request(["198.51.100.7"])) == "10.0.0.9"


def test_one_hop_uses_the_rightmost_entry() -> None:
    request = make_request(["192.0.2.1, 198.51.100.7"])
    assert client_address_resolver(1)(request) == "198.51.100.7"


def test_two_hops_use_the_second_entry_from_the_right() -> None:
    request = make_request(["192.0.2.1, 198.51.100.7, 203.0.113.5"])
    assert client_address_resolver(2)(request) == "198.51.100.7"


def test_repeated_headers_are_joined() -> None:
    request = make_request(["192.0.2.1", "198.51.100.7"])
    assert client_address_resolver(1)(request) == "198.51.100.7"


@pytest.mark.parametrize("forwarded", [[], ["198.51.100.7"], ["not-an-ip, also-bad"], ["1.2.3.4, <script>"]])
def test_falls_back_to_the_peer(forwarded: list[str]) -> None:
    hops = 2 if forwarded == ["198.51.100.7"] else 1
    assert client_address_resolver(hops)(make_request(forwarded)) == "10.0.0.9"


def test_trust_proxy_hops_is_validated() -> None:
    with pytest.raises(ValueError):
        Settings(trust_proxy_hops=-1)
    assert Settings().trust_proxy_hops == 0
