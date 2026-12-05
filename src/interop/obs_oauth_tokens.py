"""Small HS256 access-token contract shared by the console issuer and obs Lambda.

The key is separate from the legacy MCP bearer. The resource and scope are
required on every verification, so a lab console JWT cannot authorize SQL.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any

SCOPE = "obs:read"


def _encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def sign_access_token(secret: str, claims: dict[str, Any]) -> str:
    if len(secret) < 32:
        raise ValueError("OAuth signing secret is too short")
    header = _encode(b'{"alg":"HS256","typ":"JWT"}')
    payload = _encode(json.dumps(claims, separators=(",", ":"), sort_keys=True).encode())
    body = f"{header}.{payload}"
    signature = _encode(hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest())
    return f"{body}.{signature}"


def verify_access_token(
    secret: str, token: str, *, issuer: str, audience: str, now: int | None = None
) -> dict[str, Any] | None:
    if len(secret) < 32:
        return None
    try:
        header, payload, signature = token.split(".")
        if json.loads(_decode(header)) != {"alg": "HS256", "typ": "JWT"}:
            return None
        signed = f"{header}.{payload}"
        expected = _encode(hmac.new(secret.encode(), signed.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(signature, expected):
            return None
        claims = json.loads(_decode(payload))
        current = int(time.time()) if now is None else now
        if not isinstance(claims, dict):
            return None
        if claims.get("iss") != issuer or claims.get("aud") != audience:
            return None
        if claims.get("scope") != SCOPE or not isinstance(claims.get("sub"), str):
            return None
        issued, expires = claims.get("iat"), claims.get("exp")
        if not isinstance(issued, int) or not isinstance(expires, int):
            return None
        if issued > current + 60 or expires <= current or expires > issued + 600:
            return None
        return claims
    except (ValueError, TypeError, UnicodeError, json.JSONDecodeError):
        return None
