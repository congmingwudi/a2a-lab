"""ChatGPT web OAuth authorization-code issuer for the read-only obs MCP route.

This lab-only authorization server reuses the hosted console's viewer login.
Codes and rotating refresh tokens live in the single console task's memory;
after a console restart, users authorize again. The legacy MCP bearer and
MuleSoft client-credentials endpoint are separate.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import html
import json
import os
import re
import secrets
import threading
import time
import urllib.parse
import urllib.request
from functools import lru_cache

import jwt
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response

from interop import identity
from interop.obs_oauth_tokens import SCOPE, sign_access_token

CLIENT_ID = "https://chatgpt.com/oauth/client.json"
REDIRECT_URI = "https://chatgpt.com/connector_platform_oauth_redirect"
CLIENT_ASSERTION_TYPE = "urn:ietf:params:oauth:client-assertion-type:jwt-bearer"
JWKS_URL = "https://chatgpt.com/oauth/jwks.json"
CODE_TTL = 300
ACCESS_TTL = 600
REFRESH_TTL = 7 * 86400
_PKCE_RE = re.compile(r"^[A-Za-z0-9_-]{43,128}$")
_lock = threading.Lock()
_codes: dict[str, dict] = {}
_refresh: dict[str, dict] = {}
_assertion_jtis: dict[str, int] = {}


def _config() -> tuple[str, str, str]:
    issuer = os.environ.get("A2ALAB_OBS_OAUTH_ISSUER", "").rstrip("/")
    resource = os.environ.get("A2ALAB_OBS_OAUTH_RESOURCE", "")
    secret = os.environ.get("A2ALAB_OBS_OAUTH_SECRET", "")
    if not issuer.startswith("https://") or not resource.startswith("https://") or len(secret) < 32:
        raise ValueError("obs OAuth issuer, resource, or signing secret is not configured")
    return issuer, resource, secret


def _token_url(issuer: str) -> str:
    return issuer + "/oauth/obs/token"


@lru_cache(maxsize=1)
def _client_metadata() -> dict:
    with urllib.request.urlopen(CLIENT_ID, timeout=5) as response:
        metadata = json.load(response)
    if (
        metadata.get("client_id") != CLIENT_ID
        or REDIRECT_URI not in metadata.get("redirect_uris", [])
        or "authorization_code" not in metadata.get("grant_types", [])
        or metadata.get("jwks_uri") != JWKS_URL
    ):
        raise ValueError("ChatGPT client metadata did not match the pinned client")
    return metadata


def _authorize_params(params: dict, resource: str) -> dict:
    if params.get("client_id") != CLIENT_ID or params.get("redirect_uri") != REDIRECT_URI:
        raise ValueError("client or redirect URI is not approved")
    if params.get("response_type") != "code" or params.get("resource") != resource:
        raise ValueError("response type or resource is invalid")
    if params.get("code_challenge_method") != "S256" or not _PKCE_RE.fullmatch(
        params.get("code_challenge", "")
    ):
        raise ValueError("S256 PKCE challenge is required")
    scopes = set((params.get("scope") or SCOPE).split())
    if SCOPE not in scopes or not scopes <= {SCOPE, "offline_access"}:
        raise ValueError("only obs:read and offline_access scopes are supported")
    _client_metadata()
    return params


def _prune(now: int) -> None:
    for table in (_codes, _refresh, _assertion_jtis):
        for key, value in list(table.items()):
            expires = value if isinstance(value, int) else value["exp"]
            if expires <= now:
                table.pop(key, None)


@lru_cache(maxsize=1)
def _jwks_client() -> jwt.PyJWKClient:
    return jwt.PyJWKClient(JWKS_URL, cache_jwk_set=True, lifespan=3600)


def _verify_client_assertion(assertion: str, issuer: str) -> bool:
    try:
        header = jwt.get_unverified_header(assertion)
        if header.get("alg") != "RS256":
            return False
        key = _jwks_client().get_signing_key_from_jwt(assertion).key
        claims = jwt.decode(
            assertion,
            key,
            algorithms=["RS256"],
            # RFC 7523 §3: aud may name the token endpoint or the issuer.
            audience=[_token_url(issuer), issuer],
            issuer=CLIENT_ID,
            options={"require": ["iss", "sub", "aud", "exp", "iat", "jti"]},
        )
        if claims.get("sub") != CLIENT_ID:
            return False
        jti = claims["jti"]
        now = int(time.time())
        if not isinstance(jti, str) or not jti or claims["exp"] > now + 300:
            return False
        with _lock:
            _prune(now)
            if jti in _assertion_jtis:
                return False
            _assertion_jtis[jti] = claims["exp"]
        return True
    except (jwt.PyJWTError, ValueError, TypeError):
        return False


def _form(params: dict, *, error: str = "") -> HTMLResponse:
    hidden = "".join(
        f'<input type="hidden" name="{html.escape(key, quote=True)}" '
        f'value="{html.escape(str(value), quote=True)}">'
        for key, value in params.items()
        if key
        in {
            "client_id",
            "redirect_uri",
            "response_type",
            "resource",
            "scope",
            "state",
            "code_challenge",
            "code_challenge_method",
        }
    )
    message = f"<p role='alert'>{html.escape(error)}</p>" if error else ""
    page = (
        "<!doctype html><html><head><meta name='referrer' content='no-referrer'>"
        "<title>A2A Lab observability access</title></head><body>"
        "<main><h1>Connect A2A Lab observability</h1>"
        "<p>ChatGPT will be allowed to query lab observability data."
        " It cannot save briefs or change records through this connection.</p>"
        + message
        + "<form method='post' action='/oauth/obs/authorize'>"
        + hidden
        + "<label>Lab username <input name='username' autocomplete='username' required></label>"
        + "<label>Lab password <input name='password' type='password' "
        "autocomplete='current-password' required></label>"
        + "<button type='submit'>Authorize read-only access</button></form></main></body></html>"
    )
    # form-action must allow the chatgpt.com redirect target: Chrome enforces it
    # across the 302 that follows a successful sign-in, not just the POST.
    return HTMLResponse(
        page,
        status_code=401 if error else 200,
        headers={
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; form-action 'self' https://chatgpt.com",
        },
    )


def _form_fields(body: bytes) -> dict[str, str]:
    parsed = urllib.parse.parse_qs(body.decode("utf-8"), keep_blank_values=True)
    if len(body) > 8192 or any(len(values) != 1 for values in parsed.values()):
        raise ValueError("invalid form")
    return {key: values[0] for key, values in parsed.items()}


def _tokens(issuer: str, resource: str, secret: str, record: dict) -> dict:
    now = int(time.time())
    access = sign_access_token(
        secret,
        {
            "iss": issuer,
            "aud": resource,
            "sub": record["sub"],
            "client_id": CLIENT_ID,
            "scope": SCOPE,
            "iat": now,
            "exp": now + ACCESS_TTL,
            "jti": secrets.token_urlsafe(16),
        },
    )
    refresh = secrets.token_urlsafe(48)
    with _lock:
        _prune(now)
        _refresh[refresh] = {**record, "exp": now + REFRESH_TTL}
    return {
        "access_token": access,
        "token_type": "Bearer",
        "expires_in": ACCESS_TTL,
        "refresh_token": refresh,
        "scope": SCOPE,
    }


def install_routes(app: FastAPI) -> None:
    @app.get("/.well-known/oauth-authorization-server")
    async def oauth_metadata():
        try:
            issuer, _, _ = _config()
        except ValueError:
            return JSONResponse({"error": "temporarily_unavailable"}, status_code=503)
        return {
            "issuer": issuer,
            "authorization_endpoint": issuer + "/oauth/obs/authorize",
            "token_endpoint": _token_url(issuer),
            "response_types_supported": ["code"],
            "grant_types_supported": ["authorization_code", "refresh_token"],
            "code_challenge_methods_supported": ["S256"],
            "client_id_metadata_document_supported": True,
            "token_endpoint_auth_methods_supported": ["private_key_jwt"],
            "token_endpoint_auth_signing_alg_values_supported": ["RS256"],
            "authorization_response_iss_parameter_supported": True,
            "scopes_supported": [SCOPE, "offline_access"],
        }

    @app.get("/oauth/obs/authorize")
    async def authorize_get(request: Request):
        try:
            _, resource, _ = _config()
            params = _authorize_params(dict(request.query_params), resource)
        except (ValueError, OSError):
            return JSONResponse({"error": "invalid_request"}, status_code=400)
        return _form(params)

    @app.post("/oauth/obs/authorize")
    async def authorize_post(request: Request):
        try:
            issuer, resource, _ = _config()
            params = _form_fields(await request.body())
            _authorize_params(params, resource)
        except (ValueError, OSError):
            return JSONResponse({"error": "invalid_request"}, status_code=400)
        try:
            identity.authenticate(params.get("username", ""), params.get("password", ""))
        except ValueError:
            return _form(params, error="Invalid lab sign-in")
        code = secrets.token_urlsafe(48)
        now = int(time.time())
        with _lock:
            _prune(now)
            _codes[code] = {
                "sub": params["username"],
                "client_id": CLIENT_ID,
                "redirect_uri": REDIRECT_URI,
                "challenge": params["code_challenge"],
                "resource": resource,
                "exp": now + CODE_TTL,
            }
        query = {"code": code, "iss": issuer}
        if params.get("state"):
            query["state"] = params["state"]
        location = REDIRECT_URI + "?" + urllib.parse.urlencode(query)
        return Response(
            status_code=302, headers={"Location": location, "Cache-Control": "no-store"}
        )

    @app.post("/oauth/obs/token")
    async def oauth_token(request: Request):
        try:
            issuer, resource, secret = _config()
            params = _form_fields(await request.body())
        except ValueError:
            return JSONResponse({"error": "invalid_request"}, status_code=400)
        if (
            params.get("client_id") != CLIENT_ID
            or params.get("client_assertion_type") != CLIENT_ASSERTION_TYPE
            or not _verify_client_assertion(params.get("client_assertion", ""), issuer)
        ):
            return JSONResponse({"error": "invalid_client"}, status_code=401)
        # RFC 8707: resource is optional on the token request; if sent, it must match.
        if params.get("resource", resource) != resource:
            return JSONResponse({"error": "invalid_target"}, status_code=400)
        grant = params.get("grant_type")
        if grant == "authorization_code":
            code = params.get("code", "")
            with _lock:
                record = _codes.pop(code, None)
            if not record or record["exp"] <= time.time():
                return JSONResponse({"error": "invalid_grant"}, status_code=400)
            verifier = params.get("code_verifier", "")
            challenge = (
                base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
                .rstrip(b"=")
                .decode()
            )
            if (
                not _PKCE_RE.fullmatch(verifier)
                or not hmac.compare_digest(challenge, record["challenge"])
                or params.get("redirect_uri") != record["redirect_uri"]
                or record["resource"] != resource
            ):
                return JSONResponse({"error": "invalid_grant"}, status_code=400)
        elif grant == "refresh_token":
            with _lock:
                record = _refresh.pop(params.get("refresh_token", ""), None)
            if not record or record["exp"] <= time.time() or record["resource"] != resource:
                return JSONResponse({"error": "invalid_grant"}, status_code=400)
        else:
            return JSONResponse({"error": "unsupported_grant_type"}, status_code=400)
        return JSONResponse(
            _tokens(issuer, resource, secret, record), headers={"Cache-Control": "no-store"}
        )
