"""AWS Lambda entrypoint for the obs MCP server (D23).

Handler: obs_mcp/lambda_entry.handler — stdlib + boto3 only (the Data API
backend), so the deployment zip is just this repo's source. Env:
A2ALAB_PG_CLUSTER_ARN, A2ALAB_PG_SECRET_ARN (lab_reader),
A2ALAB_PG_WRITER_SECRET_ARN (save_brief + trace hops),
A2ALAB_OBS_MCP_TOKEN (bearer auth — matches the vault static_bearer
credential on the Anthropic side).
"""

from __future__ import annotations

import os
import json
import base64

from interop.secret_env import load_secret_env_and_log
from interop.obs_oauth_tokens import SCOPE, verify_access_token
from mcp_http.core import handle_message
from mcp_http.http import make_lambda_handler
from obs_mcp import SERVER_INFO
from obs_mcp.tools import (
    ReadOnlyObsTools,
    build_readonly_registry,
    build_registry,
    web_reader_client,
)

# A no-op unless A2ALAB_RUNTIME_SECRET_ARN is set (the token rides this
# function's own env today); done first so a future move of the token into the
# runtime secret needs no code change. make_lambda_handler then refuses to
# build with an empty token on a hosted runtime (WS25 A3, D80/F06).
load_secret_env_and_log("obs-mcp")

_legacy_handler = make_lambda_handler(
    build_registry(), os.environ.get("A2ALAB_OBS_MCP_TOKEN"), SERVER_INFO
)
# D131: the web route reads as lab_web_reader (five-table allow-list), never
# as lab_reader. Without its secret the route is unconfigured and returns 503.
_web_pg = web_reader_client()
_web_registry = build_readonly_registry(ReadOnlyObsTools(reader=_web_pg)) if _web_pg else None
_PRM_PATHS = (
    "/.well-known/oauth-protected-resource",
    "/.well-known/oauth-protected-resource/web/mcp",
)


def _json_response(status: int, payload: dict, headers: dict | None = None) -> dict:
    return {
        "statusCode": status,
        "headers": {"content-type": "application/json", **(headers or {})},
        "body": json.dumps(payload),
    }


def handler(event: dict, context) -> dict:
    """Preserve the analyst bearer route; expose a separate OAuth read route."""
    http = (event.get("requestContext") or {}).get("http") or {}
    method, path = http.get("method", ""), http.get("path", "/")
    resource = os.environ.get("A2ALAB_OBS_OAUTH_RESOURCE", "")
    issuer = os.environ.get("A2ALAB_OBS_OAUTH_ISSUER", "")
    secret = os.environ.get("A2ALAB_OBS_OAUTH_SECRET", "")
    metadata_url = resource.removesuffix("/web/mcp") + "/.well-known/oauth-protected-resource"

    # RFC 9728 §3.1: clients may probe the path-suffixed form for /web/mcp.
    if path in _PRM_PATHS and method == "GET":
        if not (resource and issuer and len(secret) >= 32):
            return _json_response(503, {"error": "OAuth reader is not configured"})
        return _json_response(
            200,
            {
                "resource": resource,
                "authorization_servers": [issuer],
                "scopes_supported": [SCOPE],
            },
        )
    if path != "/web/mcp":
        return _legacy_handler(event, context)
    if not (resource and issuer and len(secret) >= 32) or _web_registry is None:
        return _json_response(503, {"error": "OAuth reader is not configured"})
    if method != "POST":
        return _json_response(405, {"error": "method not allowed"})
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    authorization = headers.get("authorization", "")
    token = authorization[7:] if authorization.startswith("Bearer ") else ""
    if verify_access_token(secret, token, issuer=issuer, audience=resource) is None:
        return _json_response(
            401,
            {"error": "unauthorized"},
            {"www-authenticate": f'Bearer resource_metadata="{metadata_url}", scope="{SCOPE}"'},
        )
    try:
        raw = event.get("body") or ""
        if event.get("isBase64Encoded"):
            raw = base64.b64decode(raw).decode("utf-8")
        body = json.loads(raw)
        if not isinstance(body, dict):
            raise ValueError("MCP request must be an object")
    except (ValueError, UnicodeError):
        return _json_response(
            400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        )
    result = handle_message(body, _web_registry, SERVER_INFO)
    if result is None:
        return {"statusCode": 202, "headers": {}, "body": ""}
    return _json_response(200, result)
