"""Client-IP resolution that only honours X-Forwarded-For from trusted proxies."""

import ipaddress

from starlette.requests import Request

from app.core.config import get_settings


def _parse_networks(values: list[str]) -> list[ipaddress.IPv4Network | ipaddress.IPv6Network]:
    networks = []
    for value in values:
        try:
            networks.append(ipaddress.ip_network(value.strip(), strict=False))
        except ValueError:
            continue
    return networks


def _is_trusted(address: str, networks: list[ipaddress.IPv4Network | ipaddress.IPv6Network]) -> bool:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    return any(ip in network for network in networks)


def client_ip(request: Request) -> str:
    """Return the real client IP.

    X-Forwarded-For is only read when the direct peer is a configured trusted proxy; the chain is
    then walked right-to-left and the first address that is not itself a trusted proxy wins.
    """
    peer = request.client.host if request.client else "unknown"
    networks = _parse_networks(get_settings().trusted_proxies)
    if not networks or not _is_trusted(peer, networks):
        return peer
    forwarded = request.headers.get("x-forwarded-for", "")
    chain = [part.strip() for part in forwarded.split(",") if part.strip()]
    for hop in reversed(chain):
        if not _is_trusted(hop, networks):
            return hop
    return chain[0] if chain else peer
