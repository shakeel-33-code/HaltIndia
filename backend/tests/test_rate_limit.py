from __future__ import annotations

from fastapi import Request

from nomadgrid.shared.rate_limit import _client_ip


def _request(peer: str, forwarded: str | None = None) -> Request:
    headers: list[tuple[bytes, bytes]] = []
    if forwarded is not None:
        headers.append((b"x-forwarded-for", forwarded.encode()))
    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/v1/search/parking/nearby",
            "headers": headers,
            "client": (peer, 1234),
            "server": ("testserver", 80),
            "scheme": "http",
            "query_string": b"",
        }
    )


def test_untrusted_peer_cannot_forge_forwarded_client_ip() -> None:
    request = _request("203.0.113.10", "198.51.100.4")
    assert _client_ip(request, ("10.0.0.0/8",)) == "203.0.113.10"


def test_trusted_proxy_can_forward_valid_client_ip() -> None:
    request = _request("10.1.2.3", "198.51.100.4, 10.1.2.3")
    assert _client_ip(request, ("10.0.0.0/8",)) == "198.51.100.4"
