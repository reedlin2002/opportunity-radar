"""Guards for user-supplied URLs (URL import): SSRF protection, robots.txt and terms-of-service blocks."""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx

from radar.config import get_settings

# Sites whose terms of service forbid automated extraction even though robots.txt may allow it.
# Each entry documents why; see docs/DATA_SOURCES.md.
TOS_BLOCKED_DOMAINS: dict[str, str] = {
    "ycombinator.com": "Y Combinator 網站條款禁止 data mining、robots 與 scraping，請改用手動貼上 Markdown。",
    "reddit.com": "Reddit 內容需透過核准的 Data API 取得，未授權前不自動擷取。",
    "producthunt.com": "Product Hunt 需透過授權的 API 取得，預設不得商業使用。",
}

ALLOWED_PORTS = {None, 80, 443}


class UrlRejected(ValueError):
    pass


def _host_matches(host: str, domain: str) -> bool:
    return host == domain or host.endswith("." + domain)


def check_url_allowed(url: str) -> str:
    """Validate scheme, port, ToS block list and resolved addresses. Returns the normalised URL."""
    parts = urlsplit(url.strip())
    if parts.scheme not in {"http", "https"}:
        raise UrlRejected("只接受 http 或 https 網址。")
    host = (parts.hostname or "").lower()
    if not host:
        raise UrlRejected("網址缺少主機名稱。")
    if parts.port not in ALLOWED_PORTS:
        raise UrlRejected("只允許標準連接埠（80、443）。")
    if parts.username or parts.password:
        raise UrlRejected("網址不得包含帳號密碼。")
    for domain, reason in TOS_BLOCKED_DOMAINS.items():
        if _host_matches(host, domain):
            raise UrlRejected(reason)
    _reject_private_addresses(host)
    return parts.geturl()


def _reject_private_addresses(host: str) -> None:
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        raise UrlRejected(f"無法解析主機 {host}。") from exc
    for info in infos:
        address = ipaddress.ip_address(info[4][0])
        if (
            address.is_private
            or address.is_loopback
            or address.is_link_local
            or address.is_multicast
            or address.is_reserved
            or address.is_unspecified
        ):
            raise UrlRejected("不允許存取內部或保留網段的位址。")


def robots_allows(url: str, client: httpx.Client | None = None) -> bool:
    """True when robots.txt allows our user agent to fetch the URL (missing robots.txt means allowed)."""
    settings = get_settings()
    parts = urlsplit(url)
    robots_url = f"{parts.scheme}://{parts.netloc}/robots.txt"
    owns_client = client is None
    client = client or httpx.Client(timeout=10, headers={"User-Agent": settings.user_agent}, follow_redirects=True)
    try:
        resp = client.get(robots_url)
    except httpx.HTTPError:
        return True
    finally:
        if owns_client:
            client.close()
    if resp.status_code >= 400 or "text/html" in resp.headers.get("content-type", ""):
        return True
    parser = RobotFileParser()
    parser.parse(resp.text.splitlines())
    return parser.can_fetch(settings.user_agent, url) and parser.can_fetch("*", url)
