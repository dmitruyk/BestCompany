"""SSRF-safe HTTPS fetch for model- or user-influenced URLs."""
from __future__ import annotations

import ipaddress
import logging
import socket
from urllib.parse import urljoin, urlparse

import requests

logger = logging.getLogger(__name__)

MAX_REDIRECTS = 3
MAX_BODY_BYTES = 500_000
DEFAULT_TIMEOUT = 15
BLOCKED_HOSTS = {
    "localhost",
    "metadata.google.internal",
    "metadata.google.com",
}


def fetch_public_https_text(url: str, *, max_chars: int = 4000) -> str:
    """
    Fetch a public https URL and return truncated text.

    Rejects non-https schemes, localhost, private, link-local, and metadata hosts.
    Follows a small number of redirects and re-checks each hop.
    """
    current = (url or "").strip()
    if not current:
        return "Error fetching URL: empty URL"

    session = requests.Session()
    try:
        for _ in range(MAX_REDIRECTS + 1):
            refusal = public_https_refusal(current)
            if refusal:
                return f"Error fetching {url}: {refusal}"
            try:
                resp = session.get(
                    current,
                    timeout=DEFAULT_TIMEOUT,
                    allow_redirects=False,
                    headers={"User-Agent": "IdeaFactoryResearch/1.0"},
                    stream=True,
                )
            except requests.RequestException as exc:
                return f"Error fetching {url}: {exc}"

            if resp.is_redirect or resp.status_code in {301, 302, 303, 307, 308}:
                location = resp.headers.get("Location", "").strip()
                resp.close()
                if not location:
                    return f"Error fetching {url}: redirect without Location"
                current = urljoin(current, location)
                continue

            try:
                resp.raise_for_status()
                chunks: list[bytes] = []
                total = 0
                for chunk in resp.iter_content(chunk_size=16_384):
                    if not chunk:
                        continue
                    total += len(chunk)
                    if total > MAX_BODY_BYTES:
                        chunks.append(chunk[: max(0, MAX_BODY_BYTES - (total - len(chunk)))])
                        break
                    chunks.append(chunk)
                raw = b"".join(chunks)
            except requests.RequestException as exc:
                return f"Error fetching {url}: {exc}"
            finally:
                resp.close()

            text = raw.decode(resp.encoding or "utf-8", errors="replace")
            text = _strip_html(text)
            if len(text) > max_chars:
                text = text[:max_chars] + "... [truncated]"
            return text
        return f"Error fetching {url}: too many redirects"
    finally:
        session.close()


def public_https_refusal(url: str) -> str | None:
    """Return a refusal reason, or None when the URL is a public https target."""
    parsed = urlparse(url)
    if parsed.scheme != "https":
        return "only https URLs are allowed"
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host:
        return "missing host"
    if host in BLOCKED_HOSTS or host.endswith(".localhost") or host.endswith(".local"):
        return "internal host is blocked"
    if parsed.username or parsed.password:
        return "URLs with credentials are blocked"
    try:
        addr_infos = socket.getaddrinfo(host, parsed.port or 443, type=socket.SOCK_STREAM)
    except socket.gaierror:
        return "host did not resolve"
    if not addr_infos:
        return "host did not resolve"
    for info in addr_infos:
        ip_str = info[4][0]
        try:
            ip = ipaddress.ip_address(ip_str)
        except ValueError:
            return "invalid resolved address"
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
        ):
            return "private or metadata address is blocked"
        if ip_str in {"169.254.169.254", "fd00:ec2::254"}:
            return "metadata address is blocked"
    return None


def _strip_html(text: str) -> str:
    if "<" not in text or ">" not in text:
        return text
    out: list[str] = []
    in_tag = False
    for char in text:
        if char == "<":
            in_tag = True
            continue
        if char == ">":
            in_tag = False
            out.append(" ")
            continue
        if not in_tag:
            out.append(char)
    return " ".join("".join(out).split())
