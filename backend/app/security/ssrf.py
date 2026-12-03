"""SSRF protection for every outbound fetch of a URL that came from search results."""
from __future__ import annotations

import asyncio
import ipaddress
import socket
from urllib.parse import urlsplit


class UnsafeURL(Exception):
    pass


BLOCKED_HOSTS = {"localhost", "metadata.google.internal", "metadata", "instance-data", "169.254.169.254"}
ALLOWED_PORTS = {None, 80, 443, 8080, 8443}


def _ip_is_public(ip: ipaddress._BaseAddress) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return not (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved
                or ip.is_unspecified or (isinstance(ip, ipaddress.IPv4Address) and ip in ipaddress.ip_network("100.64.0.0/10")))


def check_url_syntax(url: str) -> tuple[str, int | None]:
    if len(url) > 2048:
        raise UnsafeURL("URL too long")
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise UnsafeURL(f"scheme {parts.scheme!r} not allowed")
    if parts.username or parts.password:
        raise UnsafeURL("credentials in URL not allowed")
    host = (parts.hostname or "").rstrip(".").lower()
    if not host:
        raise UnsafeURL("missing host")
    if host in BLOCKED_HOSTS or host.endswith((".local", ".internal", ".localhost", ".lan", ".home")):
        raise UnsafeURL(f"host {host} not allowed")
    try:
        port = parts.port
    except ValueError as exc:
        raise UnsafeURL("bad port") from exc
    if port not in ALLOWED_PORTS:
        raise UnsafeURL(f"port {port} not allowed")
    try:
        ip = ipaddress.ip_address(host.strip("[]"))
        if not _ip_is_public(ip):
            raise UnsafeURL("private address not allowed")
    except ValueError:
        pass  # hostname, resolved below
    return host, port


async def assert_public_url(url: str) -> None:
    """Validate syntax and resolve DNS; every resolved address must be public."""
    host, port = check_url_syntax(url)
    try:
        ipaddress.ip_address(host.strip("[]"))
        return
    except ValueError:
        pass
    loop = asyncio.get_running_loop()
    try:
        infos = await asyncio.wait_for(loop.getaddrinfo(host, port or 443, type=socket.SOCK_STREAM), timeout=5)
    except (OSError, asyncio.TimeoutError) as exc:
        raise UnsafeURL(f"cannot resolve {host}") from exc
    addrs = {info[4][0] for info in infos}
    if not addrs:
        raise UnsafeURL(f"cannot resolve {host}")
    for addr in addrs:
        if not _ip_is_public(ipaddress.ip_address(addr.split("%")[0])):
            raise UnsafeURL(f"{host} resolves to a non-public address")
