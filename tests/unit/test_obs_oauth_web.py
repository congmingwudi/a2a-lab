"""ChatGPT web reader: auth-code proof, one-use grants, and read-only MCP."""

from __future__ import annotations

import base64
import hashlib
import importlib
import secrets
import time
import urllib.parse

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import FastAPI
from fastapi.testclient import TestClient

from console import obs_oauth
from interop.obs_oauth_tokens import SCOPE, sign_access_token, verify_access_token

ISSUER = "https://console.example.test"
RESOURCE = "https://obs.example.test/web/mcp"
SECRET = "test-secret-longer-than-thirty-two-characters"


def _authorize_params(challenge: str) -> dict[str, str]:
    return {
        "client_id": obs_oauth.CLIENT_ID,
        "redirect_uri": obs_oauth.REDIRECT_URI,
        "response_type": "code",
        "resource": RESOURCE,
        "scope": "obs:read offline_access",
        "state": "original-state",
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }


def _challenge(verifier: str) -> str:
    return (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    )


def _app(monkeypatch) -> TestClient:
    monkeypatch.setenv("A2ALAB_OBS_OAUTH_ISSUER", ISSUER)
    monkeypatch.setenv("A2ALAB_OBS_OAUTH_RESOURCE", RESOURCE)
    monkeypatch.setenv("A2ALAB_OBS_OAUTH_SECRET", SECRET)
    monkeypatch.setattr(obs_oauth, "_client_metadata", lambda: {"client_id": obs_oauth.CLIENT_ID})
    monkeypatch.setattr(
        obs_oauth, "_verify_client_assertion", lambda assertion, issuer: assertion == "valid"
    )

    def authenticate(username, password):
        if (username, password) != ("viewer", "correct"):
            raise ValueError("bad credentials")
        return "lab-jwt"

    monkeypatch.setattr(obs_oauth.identity, "authenticate", authenticate)
    app = FastAPI()
    obs_oauth.install_routes(app)
    return TestClient(app)


def _token_form(code: str, verifier: str, *, resource: str = RESOURCE) -> dict[str, str]:
    return {
        "grant_type": "authorization_code",
        "client_id": obs_oauth.CLIENT_ID,
        "client_assertion_type": obs_oauth.CLIENT_ASSERTION_TYPE,
        "client_assertion": "valid",
        "resource": resource,
        "redirect_uri": obs_oauth.REDIRECT_URI,
        "code": code,
        "code_verifier": verifier,
    }


def test_oauth_read_grant_and_refresh_are_single_use(monkeypatch):
    client = _app(monkeypatch)
    verifier = secrets.token_urlsafe(48)
    params = _authorize_params(_challenge(verifier))
    metadata = client.get("/.well-known/oauth-authorization-server").json()
    assert metadata["code_challenge_methods_supported"] == ["S256"]
    assert metadata["authorization_response_iss_parameter_supported"] is True
    assert client.get("/oauth/obs/authorize", params=params).status_code == 200
    denied = client.post(
        "/oauth/obs/authorize", data={**params, "username": "viewer", "password": "bad"}
    )
    assert denied.status_code == 401

    granted = client.post(
        "/oauth/obs/authorize",
        data={**params, "username": "viewer", "password": "correct"},
        follow_redirects=False,
    )
    assert granted.status_code == 302
    redirect = urllib.parse.urlparse(granted.headers["location"])
    assert redirect.scheme == "https" and redirect.netloc == "chatgpt.com"
    query = urllib.parse.parse_qs(redirect.query)
    assert query["state"] == ["original-state"]
    assert query["iss"] == [ISSUER]
    code = query["code"][0]

    token_response = client.post("/oauth/obs/token", data=_token_form(code, verifier))
    assert token_response.status_code == 200
    token = token_response.json()
    assert token["scope"] == SCOPE
    assert verify_access_token(SECRET, token["access_token"], issuer=ISSUER, audience=RESOURCE)
    assert client.post("/oauth/obs/token", data=_token_form(code, verifier)).status_code == 400
    refresh_form = {
        "grant_type": "refresh_token",
        "client_id": obs_oauth.CLIENT_ID,
        "client_assertion_type": obs_oauth.CLIENT_ASSERTION_TYPE,
        "client_assertion": "valid",
        "resource": RESOURCE,
        "refresh_token": token["refresh_token"],
    }
    renewed = client.post("/oauth/obs/token", data=refresh_form)
    assert renewed.status_code == 200
    assert renewed.json()["refresh_token"] != token["refresh_token"]
    assert client.post("/oauth/obs/token", data=refresh_form).status_code == 400


def test_invalid_client_resource_and_pkce_cannot_mint(monkeypatch):
    client = _app(monkeypatch)
    verifier = secrets.token_urlsafe(48)
    params = _authorize_params(_challenge(verifier))
    assert (
        client.get(
            "/oauth/obs/authorize", params={**params, "redirect_uri": "https://evil.test"}
        ).status_code
        == 400
    )
    granted = client.post(
        "/oauth/obs/authorize",
        data={**params, "username": "viewer", "password": "correct"},
        follow_redirects=False,
    )
    code = urllib.parse.parse_qs(urllib.parse.urlparse(granted.headers["location"]).query)["code"][
        0
    ]
    assert (
        client.post(
            "/oauth/obs/token", data={**_token_form(code, verifier), "client_assertion": "bad"}
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/oauth/obs/token", data=_token_form(code, verifier, resource="https://evil.test")
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/oauth/obs/token", data=_token_form(code, secrets.token_urlsafe(48))
        ).status_code
        == 400
    )
    assert client.post("/oauth/obs/token", data=_token_form(code, verifier)).status_code == 400


def test_client_assertion_checks_signature_audience_and_replay(monkeypatch):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    class Keys:
        def get_signing_key_from_jwt(self, _):
            return type("SigningKey", (), {"key": key.public_key()})()

    monkeypatch.setattr(obs_oauth, "_jwks_client", lambda: Keys())
    now = int(time.time())
    claims = {
        "iss": obs_oauth.CLIENT_ID,
        "sub": obs_oauth.CLIENT_ID,
        "aud": ISSUER + "/oauth/obs/token",
        "iat": now,
        "exp": now + 120,
        "jti": secrets.token_urlsafe(16),
    }
    assertion = jwt.encode(claims, key, algorithm="RS256")
    assert obs_oauth._verify_client_assertion(assertion, ISSUER)
    assert not obs_oauth._verify_client_assertion(assertion, ISSUER)
    bad = jwt.encode(
        {**claims, "jti": secrets.token_urlsafe(16), "aud": "https://evil.test"},
        key,
        algorithm="RS256",
    )
    assert not obs_oauth._verify_client_assertion(bad, ISSUER)


def test_web_lambda_requires_oauth_and_exposes_only_read_tool(monkeypatch):
    monkeypatch.setenv("A2ALAB_OBS_MCP_TOKEN", "legacy-token")
    monkeypatch.setenv("A2ALAB_OBS_OAUTH_ISSUER", ISSUER)
    monkeypatch.setenv("A2ALAB_OBS_OAUTH_RESOURCE", RESOURCE)
    monkeypatch.setenv("A2ALAB_OBS_OAUTH_SECRET", SECRET)
    monkeypatch.setenv("A2ALAB_PG_CLUSTER_ARN", "arn:aws:rds:test:cluster:test")
    monkeypatch.setenv("A2ALAB_OBS_WEB_PG_SECRET_ARN", "arn:aws:secretsmanager:test:web-reader")
    import obs_mcp.lambda_entry as entry

    importlib.reload(entry)

    def invoke(path, method="POST", token="", rpc="tools/list"):
        return entry.handler(
            {
                "requestContext": {"http": {"method": method, "path": path}},
                "headers": {"authorization": "Bearer " + token} if token else {},
                "body": '{"jsonrpc":"2.0","id":1,"method":"' + rpc + '"}',
            },
            None,
        )

    metadata = invoke("/.well-known/oauth-protected-resource", method="GET")
    assert metadata["statusCode"] == 200
    assert RESOURCE in metadata["body"]
    unauth = invoke("/web/mcp")
    assert unauth["statusCode"] == 401
    assert "resource_metadata" in unauth["headers"]["www-authenticate"]
    assert invoke("/web/mcp", token="legacy-token")["statusCode"] == 401
    token = sign_access_token(
        SECRET,
        {
            "iss": ISSUER,
            "aud": RESOURCE,
            "sub": "viewer",
            "scope": SCOPE,
            "iat": int(time.time()),
            "exp": int(time.time()) + 600,
        },
    )
    response = invoke("/web/mcp", token=token)
    assert response["statusCode"] == 200
    import json

    tools = json.loads(response["body"])["result"]["tools"]
    assert [tool["name"] for tool in tools] == ["query_obs_store"]
    assert tools[0]["annotations"]["readOnlyHint"] is True
    assert tools[0]["_meta"]["securitySchemes"] == [{"type": "oauth2", "scopes": [SCOPE]}]
    assert invoke("/", token="legacy-token")["statusCode"] == 200


def test_web_route_reads_as_web_reader_and_never_falls_back(monkeypatch):
    """D131: /web/mcp runs SQL as lab_web_reader; with its secret unset the
    route is unconfigured (503) rather than silently reading as lab_reader."""
    monkeypatch.setenv("A2ALAB_OBS_MCP_TOKEN", "legacy-token")
    monkeypatch.setenv("A2ALAB_OBS_OAUTH_ISSUER", ISSUER)
    monkeypatch.setenv("A2ALAB_OBS_OAUTH_RESOURCE", RESOURCE)
    monkeypatch.setenv("A2ALAB_OBS_OAUTH_SECRET", SECRET)
    monkeypatch.setenv("A2ALAB_PG_CLUSTER_ARN", "arn:aws:rds:test:cluster:test")
    monkeypatch.setenv("A2ALAB_PG_SECRET_ARN", "arn:aws:secretsmanager:test:lab-reader")
    monkeypatch.delenv("A2ALAB_OBS_WEB_PG_SECRET_ARN", raising=False)
    import obs_mcp.lambda_entry as entry

    importlib.reload(entry)
    token = sign_access_token(
        SECRET,
        {
            "iss": ISSUER,
            "aud": RESOURCE,
            "sub": "viewer",
            "scope": SCOPE,
            "iat": int(time.time()),
            "exp": int(time.time()) + 600,
        },
    )
    event = {
        "requestContext": {"http": {"method": "POST", "path": "/web/mcp"}},
        "headers": {"authorization": "Bearer " + token},
        "body": '{"jsonrpc":"2.0","id":1,"method":"tools/list"}',
    }
    assert entry.handler(event, None)["statusCode"] == 503

    web_arn = "arn:aws:secretsmanager:test:web-reader"
    monkeypatch.setenv("A2ALAB_OBS_WEB_PG_SECRET_ARN", web_arn)
    importlib.reload(entry)
    assert entry._web_pg.secret_arn == web_arn
    query = entry._web_registry.get("query_obs_store")
    assert query.fn.__self__.reader is entry._web_pg


def test_web_reader_grants_are_exactly_the_documented_tables():
    from observability.pg import SCHEMA, WEB_READER_GRANTS, WEB_READER_ROLE, WEB_READER_TABLES
    from obs_mcp.tools import QUERY_DESCRIPTION

    assert set(WEB_READER_TABLES) == {
        "trace_events",
        "obs_sessions",
        "obs_events",
        "obs_harvest",
        "obs_briefs",
    }
    selects = {
        g.split(f" ON {SCHEMA}.")[1].split(" ")[0]
        for g in WEB_READER_GRANTS
        if g.startswith("GRANT SELECT ON ")
    }
    assert selects == set(WEB_READER_TABLES)
    # converges: revoke-all precedes any grant, and nothing schema-wide is granted
    first_grant = next(i for i, g in enumerate(WEB_READER_GRANTS) if g.startswith("GRANT"))
    assert any(g.startswith("REVOKE ALL ON ALL TABLES") for g in WEB_READER_GRANTS[:first_grant])
    assert not any("ON ALL TABLES" in g and g.startswith("GRANT") for g in WEB_READER_GRANTS)
    assert not any("DEFAULT PRIVILEGES" in g for g in WEB_READER_GRANTS)
    assert all(WEB_READER_ROLE in g for g in WEB_READER_GRANTS)
    for table in WEB_READER_TABLES:
        assert f"{SCHEMA}.{table}" in QUERY_DESCRIPTION
