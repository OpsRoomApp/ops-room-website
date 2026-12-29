"""OPS ROOM Admin API -- Real client-IP resolution (Cloudflare-aware).

Trust model: nginx is the only entry point to this API. nginx
unconditionally overwrites X-Real-IP with $remote_addr, which the
`real_ip_header CF-Connecting-IP` + `set_real_ip_from` block in nginx.conf
rewrites to the real visitor IP for Cloudflare peers (and leaves as the
socket IP for direct peers). X-Real-IP is therefore always the trusted,
spoof-proof resolved IP -- client-supplied X-Real-IP headers are replaced
by nginx, and nginx strips CF-Connecting-IP before forwarding (so that
injectable header never reaches us).

We prefer X-Real-IP first, then X-Forwarded-For (for any non-nginx dev
invocations), then the socket peer.
"""

from __future__ import annotations

import hashlib
import os

from fastapi import Request


def ip_ref(ip: str) -> str:
    """Return a short salted reference for an IP address (privacy, round 3).

    Stored instead of the raw address in support, feedback and bug report
    records. The same address always maps to the same value on one server, so
    staff can spot repeat senders, but the address cannot be read back without
    the server secret. Salt: LICENCE_ABUSE_SALT, then ANALYTICS_SALT, then
    JWT_SECRET. Never returns the raw IP.
    """
    salt = (
        os.environ.get("LICENCE_ABUSE_SALT")
        or os.environ.get("ANALYTICS_SALT")
        or os.environ.get("JWT_SECRET")
        or "opsroom-ip-ref"
    )
    value = (ip or "").strip()[:120]
    digest = hashlib.sha256(f"{salt}:ip-ref:{value}".encode("utf-8")).hexdigest()
    return "h:" + digest[:16]


def client_ip(request: Request) -> str:
    """Return the best-known client IP for in-memory rate limiting only.

    Do not log or store the returned value. Use ip_ref() for stored references.
    """
    real = request.headers.get("x-real-ip")
    if real:
        return real.split(",")[0].strip()

    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()

    if request.client:
        return request.client.host

    return "unknown"
