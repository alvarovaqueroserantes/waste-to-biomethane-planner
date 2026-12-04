"""SSRF guard for outbound fetches of attacker-influenceable URLs (Phase 2 — D-007).

Candidate `website`/`map_link` values flow into provider fetches (e.g. BrightData
`url_collection`). A poisoned candidate pointing at `http://169.254.169.254/...`
or an internal address is an SSRF vector. `is_safe_outbound_url` enforces an
http(s) scheme and blocks loopback / private / link-local / reserved / metadata
targets (IP literals always; resolved hostnames best-effort).
"""
from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

_BLOCKED_HOSTS = {"localhost", "metadata", "metadata.google.internal"}


def _as_ip(host: str) -> ipaddress._BaseAddress | None:
    try:
        return ipaddress.ip_address(host)
    except ValueError:
        return None


def _blocked_ip(ip: ipaddress._BaseAddress) -> bool:
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )


def _resolve(host: str) -> list[ipaddress._BaseAddress]:
    out: list[ipaddress._BaseAddress] = []
    try:
        for info in socket.getaddrinfo(host, None):
            ip = _as_ip(info[4][0])
            if ip is not None:
                out.append(ip)
    except Exception:  # DNS failure → best-effort (the fetch will fail safely)
        pass
    return out


def is_safe_outbound_url(url: object, *, resolve: bool = True) -> bool:
    """True if `url` is an http(s) URL not pointing at an internal/loopback target."""
    try:
        parsed = urlparse(str(url))
    except Exception:
        return False
    if parsed.scheme not in ("http", "https"):
        return False
    host = (parsed.hostname or "").strip().lower().strip(".")
    if not host or host in _BLOCKED_HOSTS:
        return False
    literal = _as_ip(host.strip("[]"))
    if literal is not None:
        return not _blocked_ip(literal)
    if resolve:
        for ip in _resolve(host):
            if _blocked_ip(ip):
                return False
    return True
