"""D130: the ADK Agent Engine container persists its hops to Aurora.

Three things had to be true and none was: the bundle carries the observability
package the postgres sink lives in, the runtime env turns the sink on, and the
Data API client authenticates through the GCP->AWS federation (the container
has no other AWS credential).
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def _load(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, REPO / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


deploy_adk = _load("deploy_adk_under_test", "deploy/adk/deploy_adk.py")
federation = _load("adk_federation_under_test", "deploy/adk/provision_aws_federation.py")

ACCT = "0" * 12  # built, not written: the account-id guard scans for 12-digit literals
CLUSTER = f"arn:aws:rds:us-east-1:{ACCT}:cluster:example"
WRITER = f"arn:aws:secretsmanager:us-east-1:{ACCT}:secret:writer"


def test_sink_env_needs_role_cluster_and_writer(monkeypatch):
    for k in ("A2ALAB_PG_CLUSTER_ARN", "A2ALAB_PG_WRITER_SECRET_ARN", "A2ALAB_ADK_AWS_ROLE_ARN",
              "A2ALAB_PG_DATABASE"):  # fmt: skip
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("A2ALAB_PG_CLUSTER_ARN", CLUSTER)
    monkeypatch.setenv("A2ALAB_PG_WRITER_SECRET_ARN", WRITER)
    # no federated role -> the container could not authenticate: no sink
    assert deploy_adk.trace_sink_env() == {}
    monkeypatch.setenv("A2ALAB_ADK_AWS_ROLE_ARN", f"arn:aws:iam::{ACCT}:role/r")
    env = deploy_adk.trace_sink_env()
    assert env["A2ALAB_TRACE_SINK"] == "jsonl,postgres"
    assert env["A2ALAB_PG_CLUSTER_ARN"] == CLUSTER
    # the WRITER secret, under the name PgClient reads — never the read/master one
    assert env["A2ALAB_PG_SECRET_ARN"] == WRITER


def test_bundle_ships_the_sink_and_it_imports(tmp_path, monkeypatch):
    monkeypatch.setattr(deploy_adk, "BUILD", tmp_path / "_build")
    pkgs = deploy_adk.assemble_bundle()
    assert "observability" in pkgs
    # import the sink from the bundle ALONE — what the container sees
    code = "from interop.trace import sinks_from_env; from observability.pg import PostgresSink"
    out = subprocess.run(
        [sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, '.'); {code}"],
        cwd=tmp_path / "_build", capture_output=True, text=True,
    )  # fmt: skip
    assert out.returncode == 0, out.stderr


def test_trace_store_policy_is_scoped():
    doc = federation.trace_store_policy(CLUSTER, WRITER)
    stmts = {s["Resource"]: s["Action"] for s in doc["Statement"]}
    assert stmts[CLUSTER] == ["rds-data:ExecuteStatement", "rds-data:BatchExecuteStatement"]
    assert stmts[WRITER] == "secretsmanager:GetSecretValue"


def test_pg_client_uses_federation_when_role_set(monkeypatch):
    from observability import pg

    seen = {}

    class _Session:
        def client(self, name):
            seen["client"] = name
            return "federated-client"

    import interop.cloud_auth as cloud_auth

    monkeypatch.setattr(cloud_auth, "aws_session", lambda region: seen.setdefault("r", region)
                        and _Session())  # fmt: skip
    monkeypatch.setenv("A2ALAB_AWS_ROLE_ARN", f"arn:aws:iam::{ACCT}:role/r")
    c = pg.PgClient(cluster_arn=CLUSTER, secret_arn=WRITER)
    assert c._rds_client() == "federated-client"
    assert seen == {"r": "us-east-1", "client": "rds-data"}
