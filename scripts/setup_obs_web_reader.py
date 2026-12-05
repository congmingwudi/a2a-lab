"""Provision the ChatGPT web reader's Postgres role and secret (D131).

    uv run python scripts/setup_obs_web_reader.py            # create or converge
    uv run python scripts/setup_obs_web_reader.py --rotate   # new password too

The /web/mcp route on a2alab-obs-mcp runs its SQL as `lab_web_reader`, a login
role that can SELECT the five documented obs tables and nothing else
(`observability.pg.WEB_READER_GRANTS`). `lab_reader` stays as it is for the
analyst and the Data 360 connector.

What this does, idempotently, as the cluster master (A2ALAB_PG_MASTER_SECRET_ARN):
  1. CREATE ROLE lab_web_reader LOGIN if absent;
  2. set its password: a fresh random one on first run or --rotate, otherwise
     the one already in the secret (so a re-run never strands the Lambda);
  3. create/update Secrets Manager `a2alab/obs/web-reader`, copying host/port/
     dbname from the existing reader secret, so the Data API can authenticate;
  4. apply WEB_READER_GRANTS (revoke-all, then grant the allow-list).

It prints the secret ARN; put it in .env as A2ALAB_OBS_WEB_PG_SECRET_ARN, then
`deploy/obs/expose_mcp.sh --code` ships it onto the function. The Lambda role's
existing `secretsmanager:GetSecretValue` on `a2alab/obs/*` already covers the
new secret, so no IAM change.
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import boto3  # noqa: E402
from dotenv import load_dotenv  # noqa: E402

from observability.pg import (  # noqa: E402
    SCHEMA,
    WEB_READER_GRANTS,
    WEB_READER_ROLE,
    WEB_READER_TABLES,
    PgClient,
)

SECRET_NAME = "a2alab/obs/web-reader"


def _secret(sm, secret_id: str) -> dict | None:
    try:
        return json.loads(sm.get_secret_value(SecretId=secret_id)["SecretString"])
    except sm.exceptions.ResourceNotFoundException:
        return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rotate", action="store_true", help="issue a new password")
    args = ap.parse_args()
    load_dotenv()

    cluster = os.environ["A2ALAB_PG_CLUSTER_ARN"]
    master = PgClient(cluster_arn=cluster, secret_arn=os.environ["A2ALAB_PG_MASTER_SECRET_ARN"])
    sm = boto3.client("secretsmanager", region_name=os.environ["AWS_REGION"])

    reader = _secret(sm, os.environ["A2ALAB_PG_SECRET_ARN"])
    if reader is None:
        raise SystemExit("A2ALAB_PG_SECRET_ARN does not resolve; cannot copy host/port/dbname")
    existing = _secret(sm, SECRET_NAME)

    exists = master.execute(
        "SELECT 1 AS x FROM pg_roles WHERE rolname = :r", {"r": WEB_READER_ROLE}
    )
    if not exists:
        master.execute(f"CREATE ROLE {WEB_READER_ROLE} LOGIN")
        print(f"created role {WEB_READER_ROLE}")

    rotate = args.rotate or existing is None or not exists
    password = secrets.token_urlsafe(32) if rotate else existing["password"]
    # token_urlsafe is [A-Za-z0-9_-], so the literal needs no escaping; ALTER
    # ROLE ... PASSWORD cannot take a bind parameter.
    master.execute(f"ALTER ROLE {WEB_READER_ROLE} LOGIN PASSWORD '{password}'")

    value = json.dumps(
        {
            "engine": reader.get("engine", "postgres"),
            "host": reader["host"],
            "port": reader["port"],
            "dbname": reader["dbname"],
            "username": WEB_READER_ROLE,
            "password": password,
        }
    )
    if existing is None:
        arn = sm.create_secret(
            Name=SECRET_NAME,
            Description="lab_web_reader: ChatGPT web obs reader, five-table allow-list (D131)",
            SecretString=value,
        )["ARN"]
        print(f"created secret {SECRET_NAME}")
    else:
        arn = sm.put_secret_value(SecretId=SECRET_NAME, SecretString=value)["ARN"]
        print(f"updated secret {SECRET_NAME}" + (" (rotated)" if rotate else ""))

    for stmt in WEB_READER_GRANTS:
        master.execute(stmt)
    print(f"applied {len(WEB_READER_GRANTS)} grant statements")

    # Report the posture rather than trusting the statements.
    grants = master.execute(
        "SELECT table_name, privilege_type FROM information_schema.role_table_grants "
        "WHERE grantee = :r AND table_schema = :s ORDER BY 1, 2",
        {"r": WEB_READER_ROLE, "s": SCHEMA},
    )
    seen = sorted({(g["table_name"], g["privilege_type"]) for g in grants})
    print("grants:", ", ".join(f"{t}:{p}" for t, p in seen))
    expected = {(t, "SELECT") for t in WEB_READER_TABLES}
    if set(seen) != expected:
        print(f"MISMATCH: expected exactly {sorted(expected)}")
        return 1
    print(f"\nA2ALAB_OBS_WEB_PG_SECRET_ARN={arn}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
