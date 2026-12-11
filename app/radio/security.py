"""Security utilities for the Radio Network KPI API, explainer, and dashboard.

Provides:
  - Optional constant-time API key authentication (`RADIO_API_KEY` / `X-API-Key`)
  - Strict webhook URL validation with SSRF protection (HTTPS-only, blocks private/metadata IPs)
  - Cell ID input validation and HTML escaping (XSS / prompt-injection defense)
  - Security headers middleware for FastAPI responses
"""

from __future__ import annotations

import hmac
import html
import ipaddress
import os
import re
import socket
from urllib.parse import urlparse

from fastapi import Header, HTTPException, Request, status

CELL_ID_REGEX = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")
MAX_BATCH_ROWS = 5000
MAX_CSV_UPLOAD_BYTES = 25 * 1024 * 1024  # 25 MB


def sanitize_cell_id(cell_id: str) -> str:
    """Validate and return a safe cell identifier (blocks prompt/HTML/log injection)."""
    cleaned = str(cell_id).strip()
    if not CELL_ID_REGEX.match(cleaned):
        raise ValueError(
            "Invalid cell_id: must be 1-64 characters containing only letters, digits, '_', '-', or '.'."
        )
    return cleaned


def escape_html_text(value: object) -> str:
    """Escape dynamic text before rendering inside Streamlit HTML blocks (XSS protection)."""
    return html.escape(str(value), quote=True)


def verify_api_key(x_api_key: str | None = Header(default=None, alias="X-API-Key")) -> None:
    """FastAPI dependency enforcing X-API-Key when RADIO_API_KEY env var is configured."""
    expected = os.getenv("RADIO_API_KEY", "").strip()
    if not expected:
        # Offline/local demo mode: no key configured
        return
    if not x_api_key or not hmac.compare_digest(x_api_key.strip(), expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-API-Key header.",
        )


def _is_disallowed_ip(ip_str: str) -> bool:
    """Return True if an IP belongs to private, loopback, link-local/metadata, or reserved ranges."""
    addr = ipaddress.ip_address(ip_str)
    return (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    )


def validate_webhook_url(url: str, resolve_dns: bool = True) -> str:
    """Validate an outbound alert webhook URL against SSRF attacks.

    Rules:
      - Must use HTTPS scheme (`https://`)
      - Must not target localhost, private RFC1918 networks, or cloud metadata IPs (169.254.169.254)
      - If `ALLOWED_WEBHOOK_HOSTS` env var is set, hostname must match the allowlist
    """
    parsed = urlparse(url.strip())
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("Webhook URL must use HTTPS with a valid hostname.")

    host = parsed.hostname.lower()
    if host in {"localhost", "localhost.localdomain"} or host.endswith(".local"):
        raise ValueError(f"Webhook host '{host}' is blocked (local address).")

    allowlist_raw = os.getenv("ALLOWED_WEBHOOK_HOSTS", "").strip()
    if allowlist_raw:
        allowed = {h.strip().lower() for h in allowlist_raw.split(",") if h.strip()}
        if host not in allowed:
            raise ValueError(f"Webhook host '{host}' is not in ALLOWED_WEBHOOK_HOSTS.")

    # Direct IP check
    try:
        if _is_disallowed_ip(host):
            raise ValueError(f"Webhook IP '{host}' is in a restricted/private range.")
        return url.strip()
    except ValueError as exc:
        if "restricted/private" in str(exc):
            raise

    # DNS resolution check to stop DNS rebinding / internal hostnames pointing to private IPs
    if resolve_dns:
        try:
            infos = socket.getaddrinfo(host, parsed.port or 443, type=socket.SOCK_STREAM)
        except socket.gaierror as exc:
            raise ValueError(f"Webhook hostname '{host}' could not be resolved.") from exc
        for info in infos:
            resolved_ip = info[4][0]
            if _is_disallowed_ip(resolved_ip):
                raise ValueError(
                    f"Webhook host '{host}' resolved to restricted IP '{resolved_ip}'."
                )

    return url.strip()


async def add_security_headers(request: Request, call_next):
    """FastAPI HTTP middleware adding baseline defensive response headers."""
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Cache-Control", "no-store")
    return response
