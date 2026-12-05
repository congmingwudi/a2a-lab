"""Aurora Postgres access layer for the hosted obs store (ADR D23).

One store for five consumers: trace hops (PostgresSink), harvested platform
logs (PgObsStore, drop-in for the sqlite ObsStore's write surface), hosted
console reads, the analyst's ad-hoc SQL (via the obs MCP server), and M10's
Data 360 zero-copy federation.

Two access backends behind one ``PgClient.execute(sql, params)``:

- **data-api** — the RDS Data API (boto3 ``rds-data``). IAM-authed HTTPS,
  so Lambdas need no VPC attachment and reach the cluster with no 5432
  ingress at all. Selected when A2ALAB_PG_CLUSTER_ARN +
  A2ALAB_PG_SECRET_ARN are set. Which DB role you act as = which secret
  ARN you hold (writer vs reader), enforced by Postgres grants.

  Every lab component uses this path, so for its whole life the cluster's
  5432 ingress was closed to all but the lab host. WS19/D69 opened the ONE
  exception: the Data 360 Zero Copy connector cannot use the Data API, so a
  scoped, TLS-only 5432 rule now allows the Salesforce Data Cloud tenant's
  published IP ranges (eu-central-1) to reach the cluster endpoint as
  ``lab_reader`` — see ``deploy/obs/deploy_datacloud_ingress.sh`` and the
  ``ROLE_GRANTS`` that bound that role (15s statement_timeout, connection
  cap). No lab code opens a 5432 socket; that path exists solely for the
  connector.
- **dsn** — direct pg8000 connection (pure-Python driver, no binary
  wheels) for the lab host: backfills, provisioning, local console reads.
  Selected by A2ALAB_PG_DSN (postgres://user:pass@host:5432/a2alab).

Both backends take ``:name`` params. JSON values are passed as text and
cast in the SQL (``CAST(:x AS jsonb)``) so one SQL string serves both.
"""

from __future__ import annotations

import json
import os
import threading
import time
from typing import Any
from urllib.parse import unquote, urlparse

from observability.store import _clip_json, _shape_infra_series

CLUSTER_ARN_ENV = "A2ALAB_PG_CLUSTER_ARN"
SECRET_ARN_ENV = "A2ALAB_PG_SECRET_ARN"
DSN_ENV = "A2ALAB_PG_DSN"
DATABASE_ENV = "A2ALAB_PG_DATABASE"
DEFAULT_DATABASE = "a2alab"
SCHEMA = "lab"

# One statement per entry — the Data API executes single statements only.
DDL: list[str] = [
    f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}",
    f"""CREATE TABLE IF NOT EXISTS {SCHEMA}.trace_events (
        trace_id             text NOT NULL,
        hop_seq              integer NOT NULL,
        ts                   double precision NOT NULL,
        ts_at                timestamptz,
        source               text,
        target               text,
        protocol             text,
        transport_detail     text,
        status               text,
        latency_ms           integer,
        platform_ref         text,
        request_payload_raw  jsonb,
        response_payload_raw jsonb,
        inserted_at          timestamptz NOT NULL DEFAULT now(),
        PRIMARY KEY (trace_id, hop_seq, ts)
    )""",
    f"CREATE INDEX IF NOT EXISTS idx_lab_trace_events_ts ON {SCHEMA}.trace_events (ts)",
    f"""CREATE INDEX IF NOT EXISTS idx_lab_trace_events_platform_ref
        ON {SCHEMA}.trace_events (platform_ref)""",
    # WS19/M10: a single-column surrogate key for the Data 360 Zero Copy DLO.
    # The row's real identity is the composite PK (trace_id, hop_seq, ts), but a
    # Data Cloud DLO wants ONE primary-key field. Generating it on the table
    # (rather than a DLO-side formula) keeps the key a repo artifact the
    # connector reads as just another SELECTable column — PostgresSink never
    # writes it, Postgres computes it. STORED so a federated SELECT returns it
    # without recomputation. Idempotent: ADD COLUMN IF NOT EXISTS.
    f"""ALTER TABLE {SCHEMA}.trace_events
        ADD COLUMN IF NOT EXISTS event_key text
        GENERATED ALWAYS AS (trace_id || '#' || hop_seq::text || '#' || ts::text) STORED""",
    # WS19: a UNIQUE index on event_key. The Data 360 DLO wants a SINGLE-column
    # primary key — the DLO→DMO mapping API refuses a composite key outright
    # ("We do not support multiple Primary"), and Data Cloud reflects the DB's
    # ACTUAL unique constraints, so a generated column with no unique index is
    # not offerable as a DLO PK ("Cannot set [event_key] as primary keys").
    # event_key is deterministic from the composite PK (trace_id#hop_seq#ts), so
    # this index is guaranteed valid and never conflicts. It does NOT replace the
    # table's composite PK — it is the single-column surrogate Zero Copy keys on.
    f"""CREATE UNIQUE INDEX IF NOT EXISTS uq_lab_trace_events_event_key
        ON {SCHEMA}.trace_events (event_key)""",
    # WS19: the Zero Copy federation VIEW the Data 360 DLO reads from. Why a view
    # and not the base table: Data Cloud reflects the SOURCE table's real PRIMARY
    # KEY and forces the DLO to key on it — so a stream over trace_events ALWAYS
    # lands a composite (trace_id, hop_seq, ts) DLO PK, which the DLO→DMO mapping
    # API then rejects. A VIEW carries no PK constraint, so the DLO's declared
    # single PK (event_key) stands. The view is ALSO the residency boundary made
    # structural: it selects only the scalar hop columns + event_key and OMITS
    # the two jsonb payload columns, so the raw wire bytes cannot leave us-east-1
    # even by misconfiguration — they are not in the object Data Cloud can see.
    # SECURITY INVOKER (default) so it runs as lab_reader with its read-only
    # posture and 15s statement_timeout, not the owner's rights.
    f"""CREATE OR REPLACE VIEW {SCHEMA}.trace_events_zc AS
        SELECT event_key, trace_id, hop_seq, ts, ts_at, source, target,
               protocol, transport_detail, status, latency_ms, platform_ref,
               inserted_at
        FROM {SCHEMA}.trace_events""",
    # WS19/§4c: the TRACE-GRAIN federation view — one row per trace_id — the
    # second Zero Copy DLO reads from. Why it exists: end-to-end trace latency is
    # a TWO-LEVEL aggregation (sum the hops within a trace, then average across
    # traces), and Tableau Semantics' calc dialect has NO FIXED/LOD expression
    # (verified 2026-08-09 against the function reference) — so it cannot be a
    # semantic-model measure over the hop-grain DMO. The alternatives were a
    # calculated insight (which MATERIALIZES aggregates into eu-central-1, losing
    # the residency property) or this: push the GROUP BY down into Aurora as a
    # view and federate it live, exactly like trace_events_zc pushes the hop grain
    # down. The aggregation runs in us-east-1 at query time; nothing is copied to
    # the tenant region, and the dashboard's trace tiles stay a real EU->US
    # measurement.
    #
    # Keyed on trace_id (single column, no PK constraint on a view — the same
    # reason trace_events_zc exists rather than streaming the base table). Carries
    # NO jsonb, so the residency boundary is structural here too. wall_ms is the
    # end-to-end wall clock from the epoch-seconds `ts` (double precision) *1000;
    # total_latency_ms is the SUMMED per-hop work; all_ok is 1 iff EVERY hop in
    # the trace succeeded (BOOL_AND), cast to int so the DMO sees a number it can
    # AVG into a success rate. edge_source/edge_target are the hop_seq=0 endpoints
    # (the trace's entry edge), so trace tiles can group by platform.
    f"""CREATE OR REPLACE VIEW {SCHEMA}.trace_rollup_zc AS
        SELECT trace_id,
               COUNT(*)                                     AS hop_count,
               MAX(hop_seq)                                 AS max_depth,
               SUM(latency_ms)                              AS total_latency_ms,
               (MAX(ts) - MIN(ts)) * 1000                   AS wall_ms,
               (BOOL_AND(status = 'ok'))::int               AS all_ok,
               MIN(ts_at)                                   AS started_at,
               MAX(CASE WHEN hop_seq = 0 THEN source END)   AS edge_source,
               MAX(CASE WHEN hop_seq = 0 THEN target END)   AS edge_target
        FROM {SCHEMA}.trace_events
        GROUP BY trace_id""",
    f"""CREATE TABLE IF NOT EXISTS {SCHEMA}.obs_sessions (
        platform        text NOT NULL,
        native_id       text NOT NULL,
        lab_session_id  text,
        title           text,
        status          text,
        created_at      text,
        updated_at      text,
        usage_json      jsonb,
        raw_json        jsonb,
        harvested_at    double precision,
        PRIMARY KEY (platform, native_id)
    )""",
    f"""CREATE TABLE IF NOT EXISTS {SCHEMA}.obs_events (
        platform            text NOT NULL,
        native_session_id   text NOT NULL,
        event_id            text NOT NULL,
        event_type          text,
        processed_at        text,
        summary             text,
        usage_json          jsonb,
        raw_json            jsonb,
        harvested_at        double precision,
        PRIMARY KEY (platform, event_id)
    )""",
    f"""CREATE INDEX IF NOT EXISTS idx_lab_obs_events_session
        ON {SCHEMA}.obs_events (platform, native_session_id)""",
    f"""CREATE TABLE IF NOT EXISTS {SCHEMA}.obs_harvest (
        platform        text PRIMARY KEY,
        last_harvest_at double precision,
        status          text,
        detail          text
    )""",
    f"""CREATE TABLE IF NOT EXISTS {SCHEMA}.obs_briefs (
        id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        brief_date   date NOT NULL,
        session_id   text,
        queries_run  integer,
        brief_md     text NOT NULL,
        created_at   timestamptz NOT NULL DEFAULT now()
    )""",
    # WS12 settled the open question in plan/07: one briefs table, one reader,
    # a `kind` discriminator — not a second table and a second migration. The
    # ALTER is separate from the CREATE because the table predates the column
    # in every deployed environment; `IF NOT EXISTS` makes it a no-op on both
    # paths. The default backfills the observability analyst's existing rows,
    # which is correct — they were all its briefs before the sentinel existed.
    f"""ALTER TABLE {SCHEMA}.obs_briefs
        ADD COLUMN IF NOT EXISTS kind text NOT NULL DEFAULT 'observability'""",
    # WS13: small operator artifacts that the console reads but does not
    # compute — today the credential expiry snapshot, which lived only in
    # `.a2alab/expiry.json`. A hosted console has no `.a2alab`, so anything
    # read from a local file is a laptop dependency wearing a cache costume.
    # Deliberately a key/value table rather than a column per artifact: these
    # are whole documents produced by a script and rendered verbatim, and a
    # second one should not need a migration.
    f"""CREATE TABLE IF NOT EXISTS {SCHEMA}.lab_state (
        key        text PRIMARY KEY,
        payload    jsonb NOT NULL,
        updated_at timestamptz NOT NULL DEFAULT now()
    )""",
    # WS18: console usage analytics. One row per tracked interaction —
    # unauthenticated visit, persona sign-in, top-level section nav — written
    # by /api/track and read back as aggregates by the "A2A Lab Monitoring"
    # section. Deliberately PII-free: no IP is stored (country comes from
    # Cloudflare's CF-IPCountry header, which is a two-letter code, not an
    # address), and `visitor_id` is a random UUID the browser mints in
    # localStorage — enough to count unique/returning visitors, tied to no
    # person. `persona`/`role` are stamped from the verified JWT, null when
    # the caller is anonymous, so the visit event that fires before sign-in is
    # honestly anonymous rather than mislabelled.
    f"""CREATE TABLE IF NOT EXISTS {SCHEMA}.usage_events (
        event_id    bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        occurred_at timestamptz NOT NULL DEFAULT now(),
        event       text NOT NULL,
        visitor_id  text,
        persona     text,
        role        text,
        country     text,
        locale      text,
        section     text,
        detail      jsonb
    )""",
    f"CREATE INDEX IF NOT EXISTS idx_lab_usage_events_at ON {SCHEMA}.usage_events (occurred_at)",
    f"""CREATE INDEX IF NOT EXISTS idx_lab_usage_events_event_at
        ON {SCHEMA}.usage_events (event, occurred_at)""",
    # Track B (plan/explore-moirai-timeseries-forecasting.md): cross-cloud
    # infrastructure metrics — a DENSE, regular time grid, the sibling of the
    # M11 agent-log harvest and the better TSFM fit. One row per (cloud,
    # resource, metric, timestamp) data point pulled from CloudWatch, GCP Cloud
    # Monitoring and Azure Monitor by the infra sources. `ts_at` is the metric's
    # OWN timestamp (the sample's wall clock at the cloud), text ISO8601 UTC to
    # match the sqlite twin exactly (D49) — distinct from `harvested_at`, the
    # epoch-seconds moment WE pulled it. `value` is double precision; `labels`
    # is jsonb for per-series dimensions (statistic, period, any resource tags).
    # The composite PK makes a re-harvest of an overlapping window idempotent,
    # the same re-run safety trace_events and obs_events have.
    f"""CREATE TABLE IF NOT EXISTS {SCHEMA}.infra_metrics (
        cloud           text NOT NULL,
        resource        text NOT NULL,
        metric          text NOT NULL,
        ts_at           text NOT NULL,
        value           double precision,
        unit            text,
        labels          jsonb,
        harvested_at    double precision,
        PRIMARY KEY (cloud, resource, metric, ts_at)
    )""",
    f"""CREATE INDEX IF NOT EXISTS idx_lab_infra_metrics_ts
        ON {SCHEMA}.infra_metrics (cloud, resource, metric, ts_at)""",
]

# Federation grants for lab_reader — the role the Data 360 Zero Copy connector
# authenticates as (D69/WS19). Applied by scripts/pg_migrate.py as the table
# OWNER, right after DDL, for the exact D46 reason the DDL moved there: until
# WS19 these settings existed ONLY because someone ran them by hand at
# provisioning, so nothing in the repo could recreate the reader's posture on a
# rebuilt cluster — config no script owned. Now it does.
#
# What is deliberately NOT here: CREATE ROLE and the password. The role's login
# secret is a Secrets Manager value synced like every other identity (D39/D45);
# putting a password in the repo would be the account-identifier rule's cousin.
# These statements assume lab_reader already exists and only shape what it may
# do — every one is idempotent (GRANT re-grants cleanly, ALTER ROLE is a set).
#
# The bound that matters for federation is statement_timeout: a runaway Tableau
# query is killed at 15s rather than pinning the scale-to-zero cluster. Postgres
# has no native per-role ROW cap, so the honest control is the timeout plus a
# CONNECTION LIMIT — the one lever WS19 adds — so a query storm from Data Cloud
# cannot exhaust connection slots. -1 (unlimited) was the provisioned default.
ROLE_GRANTS: list[str] = [
    "ALTER ROLE lab_reader SET default_transaction_read_only = on",
    "ALTER ROLE lab_reader SET statement_timeout = '15s'",
    # Bounds the 5432 federation path (Data API callers hold no persistent
    # connection). 15 leaves headroom for parallel Tableau tiles + the analyst
    # while still capping a runaway; raise in .env-land, not here, if a real
    # dashboard needs more.
    "ALTER ROLE lab_reader CONNECTION LIMIT 15",
    f"GRANT USAGE ON SCHEMA {SCHEMA} TO lab_reader",
    f"GRANT SELECT ON ALL TABLES IN SCHEMA {SCHEMA} TO lab_reader",
    # Future tables (a new obs table shipped in DDL above) auto-grant SELECT, so
    # the connector sees them without a re-grant. Scoped to tables the owner
    # creates in this schema — never CREATE, never write.
    f"ALTER DEFAULT PRIVILEGES IN SCHEMA {SCHEMA} GRANT SELECT ON TABLES TO lab_reader",
    # lab_writer's DML on the Track B table. lab_writer already holds SELECT/
    # INSERT/UPDATE/DELETE on every OTHER lab table (granted by hand at
    # provisioning — the D46 gap), but a newly-created table inherits nothing,
    # so the harvest's INSERT ... ON CONFLICT would fail with a permission
    # error. Scoped to this one new table on purpose: closing the schema-wide
    # writer-grant gap is a broader RBAC decision than Track B, left for its own
    # change. The owner (master) runs this in pg_migrate; harvest stays lab_writer.
    f"GRANT SELECT, INSERT, UPDATE, DELETE ON {SCHEMA}.infra_metrics TO lab_writer",
]

# D131: the ChatGPT web reader's role. `lab_reader` reads EVERY lab table (and,
# by its default privileges, every future one), which is right for our own
# analyst and the Data 360 connector but too wide for a third-party chat
# client: it would expose usage_events, lab_state and fanout_tasks too. So the
# /web/mcp route runs as its own login role that can SELECT exactly the five
# tables the query tool documents and nothing else. No default privileges, so a
# new table stays invisible until it is added here on purpose.
#
# Created (with its password and secret a2alab/obs/web-reader) by
# scripts/setup_obs_web_reader.py; these grants are re-applied there and by
# scripts/pg_migrate.py so the posture is code, not a hand-run (D46). The
# REVOKE first makes a re-run converge: a grant removed from this list is
# actually taken away, not merely no longer given.
WEB_READER_ROLE = "lab_web_reader"
WEB_READER_TABLES: tuple[str, ...] = (
    "trace_events",
    "obs_sessions",
    "obs_events",
    "obs_harvest",
    "obs_briefs",
)
WEB_READER_GRANTS: list[str] = [
    f"ALTER ROLE {WEB_READER_ROLE} SET default_transaction_read_only = on",
    f"ALTER ROLE {WEB_READER_ROLE} SET statement_timeout = '15s'",
    f"ALTER ROLE {WEB_READER_ROLE} CONNECTION LIMIT 5",
    f"REVOKE ALL ON ALL TABLES IN SCHEMA {SCHEMA} FROM {WEB_READER_ROLE}",
    f"REVOKE ALL ON ALL SEQUENCES IN SCHEMA {SCHEMA} FROM {WEB_READER_ROLE}",
    f"GRANT USAGE ON SCHEMA {SCHEMA} TO {WEB_READER_ROLE}",
    *(f"GRANT SELECT ON {SCHEMA}.{t} TO {WEB_READER_ROLE}" for t in WEB_READER_TABLES),
]

# Keys used in lab.lab_state. Named here so a typo is an ImportError rather
# than a silently empty read.
STATE_EXPIRY = "expiry"
# Insight sign-offs (D38). They lived only in config/insight_reviews.yaml,
# which is baked into the console image — so a sign-off made in the HOSTED
# console was written to a container filesystem and lost on the next restart.
# An approval is a named human act; losing one silently is the worst possible
# failure for it. The file remains the local store and the diffable artifact.
STATE_INSIGHT_REVIEWS = "insight_reviews"
# Which scheduled brief sessions the watcher has already serviced (WS13 item
# 3). Hosted, this is what stops a container restart re-delivering every
# brief still listed in recent deployment runs — duplicate
# A2ALab_Account_Brief__c records in a production org.
STATE_BRIEF_SESSIONS = "brief_serviced_sessions"

# The brief kinds that share lab.obs_briefs. Unknown values are accepted on
# write (a future analyst should not need a schema change) but the console
# asks for one of these.
BRIEF_OBSERVABILITY = "observability"
BRIEF_COST = "cost"


class PgClient:
    """Named-parameter SQL over either the RDS Data API or a direct
    pg8000 connection. Thread-safe (a lock guards the dsn connection)."""

    def __init__(
        self,
        *,
        cluster_arn: str | None = None,
        secret_arn: str | None = None,
        dsn: str | None = None,
        database: str | None = None,
    ):
        self.cluster_arn = cluster_arn
        self.secret_arn = secret_arn
        self.dsn = dsn
        self.database = database or os.environ.get(DATABASE_ENV, DEFAULT_DATABASE)
        self._lock = threading.Lock()
        self._rds = None
        self._conn = None
        if not ((cluster_arn and secret_arn) or dsn):
            raise ValueError("PgClient needs cluster_arn+secret_arn (Data API) or dsn")

    @classmethod
    def from_env(cls) -> "PgClient":
        cluster_arn = os.environ.get(CLUSTER_ARN_ENV)
        secret_arn = os.environ.get(SECRET_ARN_ENV)
        dsn = os.environ.get(DSN_ENV)
        if cluster_arn and secret_arn:
            return cls(cluster_arn=cluster_arn, secret_arn=secret_arn)
        if dsn:
            return cls(dsn=dsn)
        raise RuntimeError(
            f"no Postgres config: set {CLUSTER_ARN_ENV}+{SECRET_ARN_ENV} or {DSN_ENV}"
        )

    @classmethod
    def configured(cls) -> bool:
        return bool(
            (os.environ.get(CLUSTER_ARN_ENV) and os.environ.get(SECRET_ARN_ENV))
            or os.environ.get(DSN_ENV)
        )

    # ---- execute ----------------------------------------------------------

    def execute(self, sql: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        if self.dsn:
            return self._execute_dsn(sql, params or {})
        return self._execute_data_api(sql, params or {})

    def execute_batch(self, sql: str, param_sets: list[dict[str, Any]]) -> int:
        """Run one write SQL over many parameter sets in a single round trip.

        The Data API's ``batch_execute_statement`` takes N parameter sets per
        call — a per-row ``execute()`` loop over a full metrics grid (~700
        points) is ~700 HTTP round trips and blows past a two-minute budget,
        while one batched call lands in seconds. Chunked under the Data API's
        per-call limit. Writes only, so no result rows to return — just the
        count submitted. The pg8000 path has a real connection, so a simple
        loop there is already cheap."""
        if not param_sets:
            return 0
        if self.dsn:
            for ps in param_sets:
                self._execute_dsn(sql, ps)
            return len(param_sets)
        return self._batch_data_api(sql, param_sets)

    def _batch_data_api(self, sql: str, param_sets: list[dict[str, Any]]) -> int:
        rds = self._rds_client()
        CHUNK = 200  # well under the Data API's per-call parameter-set ceiling
        for start in range(0, len(param_sets), CHUNK):
            chunk = param_sets[start : start + CHUNK]
            parameter_sets = [
                [{"name": k, "value": self._typed(v)} for k, v in ps.items()] for ps in chunk
            ]
            for attempt in range(8):
                try:
                    rds.batch_execute_statement(
                        resourceArn=self.cluster_arn,
                        secretArn=self.secret_arn,
                        database=self.database,
                        sql=sql,
                        parameterSets=parameter_sets,
                    )
                    break
                except Exception as exc:  # noqa: BLE001 - same transient classes as execute()
                    name = type(exc).__name__
                    transient = name in (
                        "HttpEndpointNotEnabledException",
                        "InternalServerErrorException",
                        "ServiceUnavailableError",
                    ) or ("resuming" in str(exc).lower() or "starting up" in str(exc).lower())
                    if not transient or attempt == 7:
                        raise
                    time.sleep(5)
        return len(param_sets)

    def _rds_client(self):
        """The Data API client — federation-aware (D130).

        The cluster ARN names its region (arn:aws:rds:<region>:...) — parsed so
        the SSO profile's default region can't misroute us. In the Agent Engine
        container (A2ALAB_AWS_ROLE_ARN set) there is no AWS credential chain at
        all: the client comes from interop.cloud_auth.aws_session(), which
        trades the container's Google identity for 1-hour role credentials.
        Those expire, so that path is NOT cached here — aws_session() caches
        and refreshes the credentials, and a client is cheap to rebuild.
        """
        region = self.cluster_arn.split(":")[3]
        from interop.cloud_auth import AWS_ROLE_VAR, aws_session

        if os.environ.get(AWS_ROLE_VAR):
            return aws_session(region).client("rds-data")
        if self._rds is None:
            import boto3

            self._rds = boto3.client("rds-data", region_name=region)
        return self._rds

    def ensure_schema(self) -> None:
        for stmt in DDL:
            self.execute(stmt)

    # ---- Data API backend -------------------------------------------------

    def _execute_data_api(self, sql: str, params: dict[str, Any]) -> list[dict[str, Any]]:
        rds = self._rds_client()
        parameters = [{"name": k, "value": self._typed(v)} for k, v in params.items()]
        # Scale-to-zero Aurora resumes on first touch and the Data API
        # throws transient errors until it's up (~15s); the HTTP endpoint
        # also flaps briefly right after being enabled. Retry those.
        resp = None
        for attempt in range(8):
            try:
                resp = rds.execute_statement(
                    resourceArn=self.cluster_arn,
                    secretArn=self.secret_arn,
                    database=self.database,
                    sql=sql,
                    parameters=parameters,
                    includeResultMetadata=True,
                )
                break
            except Exception as exc:  # noqa: BLE001 - classify, re-raise non-transient
                name = type(exc).__name__
                transient = name in (
                    "HttpEndpointNotEnabledException",
                    "InternalServerErrorException",
                    "ServiceUnavailableError",
                ) or ("resuming" in str(exc).lower() or "starting up" in str(exc).lower())
                if not transient or attempt == 7:
                    raise
                time.sleep(5)
        cols = [c["name"] for c in resp.get("columnMetadata") or []]
        rows: list[dict[str, Any]] = []
        for record in resp.get("records") or []:
            rows.append({cols[i]: self._untyped(f) for i, f in enumerate(record)})
        return rows

    @staticmethod
    def _typed(value: Any) -> dict[str, Any]:
        if value is None:
            return {"isNull": True}
        if isinstance(value, bool):
            return {"booleanValue": value}
        if isinstance(value, int):
            return {"longValue": value}
        if isinstance(value, float):
            return {"doubleValue": value}
        return {"stringValue": str(value)}

    @staticmethod
    def _untyped(field: dict[str, Any]) -> Any:
        if field.get("isNull"):
            return None
        for key in ("stringValue", "longValue", "doubleValue", "booleanValue"):
            if key in field:
                return field[key]
        if "arrayValue" in field:
            return field["arrayValue"]
        return next(iter(field.values()), None)

    # ---- pg8000 backend ---------------------------------------------------

    def _connect_dsn(self):
        if self._conn is None:
            import ssl

            import pg8000.native

            u = urlparse(self.dsn)
            ctx = ssl.create_default_context()
            # Aurora's cert chain isn't in certifi by default for the lab
            # host — require TLS but don't pin the RDS CA here.
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            self._conn = pg8000.native.Connection(
                user=unquote(u.username or ""),
                password=unquote(u.password or ""),
                host=u.hostname,
                port=u.port or 5432,
                database=(u.path or "/").lstrip("/") or self.database,
                ssl_context=ctx,
            )
        return self._conn

    def _execute_dsn(self, sql: str, params: dict[str, Any]) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._connect_dsn()
            rows = conn.run(sql, **params)
            cols = [c["name"] for c in conn.columns or []]
            return [dict(zip(cols, r)) for r in rows or []]

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None


# Postgres ARE equivalents of the Python rider regexes in store.py (D49). Kept
# beside each other deliberately: they must match the same text, and the reason
# there are two is the Data API size cap documented on _riders(), not a fork.
#   store.CALLER_RIDER_RE     = r"caller-agent:\\?n?\s*([\w-]+)"
#   store.LAB_TRACE_RIDER_RE  = r"lab-trace:\\?n?\s*([0-9a-fA-F-]{8,})"
CALLER_RIDER_SQL = r"caller-agent:\\?n?\s*([\w-]+)"
LAB_TRACE_RIDER_SQL = r"lab-trace:\\?n?\s*([0-9a-fA-F-]{8,})"

# The RDS Data API refuses any result over 1 MB. Harvested `raw_json` is capped
# at 100_000 chars per row at write time (_clip_json), and one session's events
# measured 2.43 MB in total — so a whole session cannot be fetched in one
# statement and list_events pages itself.
_DATA_API_RESULT_BUDGET = 900_000


class PgObsStore:
    """Postgres twin of the sqlite ObsStore's write surface — the four
    methods the harvest sources call (duck-typed, so sources are unchanged).
    Reads for the console live here too as they come online."""

    def __init__(self, client: PgClient | None = None):
        self.client = client or PgClient.from_env()

    def upsert_session(
        self,
        platform: str,
        native_id: str,
        *,
        lab_session_id: str | None = None,
        title: str | None = None,
        status: str | None = None,
        created_at: str | None = None,
        updated_at: str | None = None,
        usage: Any = None,
        raw: Any = None,
    ) -> None:
        self.client.execute(
            f"""INSERT INTO {SCHEMA}.obs_sessions
                (platform, native_id, lab_session_id, title, status,
                 created_at, updated_at, usage_json, raw_json, harvested_at)
                VALUES (:platform, :native_id, :lab_session_id, :title, :status,
                        :created_at, :updated_at, CAST(:usage_json AS jsonb),
                        CAST(:raw_json AS jsonb), :harvested_at)
                ON CONFLICT (platform, native_id) DO UPDATE SET
                  lab_session_id = COALESCE(EXCLUDED.lab_session_id,
                                            {SCHEMA}.obs_sessions.lab_session_id),
                  title = EXCLUDED.title, status = EXCLUDED.status,
                  created_at = EXCLUDED.created_at, updated_at = EXCLUDED.updated_at,
                  usage_json = EXCLUDED.usage_json, raw_json = EXCLUDED.raw_json,
                  harvested_at = EXCLUDED.harvested_at""",
            {
                "platform": platform,
                "native_id": native_id,
                "lab_session_id": lab_session_id,
                "title": title,
                "status": status,
                "created_at": created_at,
                "updated_at": updated_at,
                "usage_json": _clip_json(usage) if usage is not None else None,
                "raw_json": _clip_json(raw) if raw is not None else None,
                "harvested_at": time.time(),
            },
        )

    def upsert_event(
        self,
        platform: str,
        native_session_id: str,
        event_id: str,
        *,
        event_type: str | None = None,
        processed_at: str | None = None,
        summary: str | None = None,
        usage: Any = None,
        raw: Any = None,
    ) -> None:
        self.client.execute(
            f"""INSERT INTO {SCHEMA}.obs_events
                (platform, native_session_id, event_id, event_type,
                 processed_at, summary, usage_json, raw_json, harvested_at)
                VALUES (:platform, :native_session_id, :event_id, :event_type,
                        :processed_at, :summary, CAST(:usage_json AS jsonb),
                        CAST(:raw_json AS jsonb), :harvested_at)
                ON CONFLICT (platform, event_id) DO UPDATE SET
                  native_session_id = EXCLUDED.native_session_id,
                  event_type = EXCLUDED.event_type,
                  processed_at = EXCLUDED.processed_at,
                  summary = EXCLUDED.summary, usage_json = EXCLUDED.usage_json,
                  raw_json = EXCLUDED.raw_json, harvested_at = EXCLUDED.harvested_at""",
            {
                "platform": platform,
                "native_session_id": native_session_id,
                "event_id": event_id,
                "event_type": event_type,
                "processed_at": processed_at,
                "summary": (summary or "")[:2000] or None,
                "usage_json": _clip_json(usage) if usage is not None else None,
                "raw_json": _clip_json(raw) if raw is not None else None,
                "harvested_at": time.time(),
            },
        )

    def set_harvest_status(self, platform: str, status: str, detail: str = "") -> None:
        self.client.execute(
            f"""INSERT INTO {SCHEMA}.obs_harvest (platform, last_harvest_at, status, detail)
                VALUES (:platform, :at, :status, :detail)
                ON CONFLICT (platform) DO UPDATE SET
                  last_harvest_at = EXCLUDED.last_harvest_at,
                  status = EXCLUDED.status, detail = EXCLUDED.detail""",
            {"platform": platform, "at": time.time(), "status": status, "detail": detail[:2000]},
        )

    def upsert_metrics(self, rows: list[dict[str, Any]]) -> int:
        """Bulk-write infra_metrics points (Track B). Duck-typed with the
        sqlite ObsStore.upsert_metrics so an infra source is store-agnostic.

        Batched: a harvest window is a bounded grid (a handful of series × the
        points in the window) that still runs to hundreds of rows, and a
        per-row Data API round trip overran a two-minute budget — so the whole
        grid goes in one batch_execute_statement call (chunked). Idempotent on
        the composite PK, so a re-harvest of an overlapping window updates in
        place rather than duplicating. Returns the count written."""
        if not rows:
            return 0
        now = time.time()
        param_sets = [
            {
                "cloud": r["cloud"],
                "resource": r["resource"],
                "metric": r["metric"],
                "ts_at": r["ts_at"],
                "value": r.get("value"),
                "unit": r.get("unit"),
                "labels": _clip_json(r["labels"]) if r.get("labels") is not None else None,
                "harvested_at": now,
            }
            for r in rows
        ]
        return self.client.execute_batch(
            f"""INSERT INTO {SCHEMA}.infra_metrics
                    (cloud, resource, metric, ts_at, value, unit, labels, harvested_at)
                VALUES (:cloud, :resource, :metric, :ts_at, :value, :unit,
                        CAST(:labels AS jsonb), :harvested_at)
                ON CONFLICT (cloud, resource, metric, ts_at) DO UPDATE SET
                  value = EXCLUDED.value, unit = EXCLUDED.unit,
                  labels = EXCLUDED.labels, harvested_at = EXCLUDED.harvested_at""",
            param_sets,
        )

    def infra_metrics_series(
        self, *, since_iso: str | None = None, max_points: int = 240
    ) -> list[dict[str, Any]]:
        """The Track B grid as one entry per (cloud, resource, metric) series.

        Duck-typed with ObsStore.infra_metrics_series (D49). Unlike the sqlite
        twin, this downsamples IN SQL: a dense window across every series can be
        thousands of rows, and the Data API refuses any result over 1 MB (the
        same cap list_events pages around). A window function strides each
        series to ~max_points rows AND always keeps the last, so the result is
        bounded (~max_points × series) whatever the window holds. Only the label
        TEXT is pulled from jsonb, never the whole object — labels can carry
        resource dimensions and would bloat the payload for nothing here.

        The rows come back already grouped and ordered, so the shared shaper
        just packages them (its Python downsample is a no-op — SQL already
        thinned them)."""
        where = "WHERE ts_at >= :since" if since_iso else ""
        params: dict[str, Any] = {"maxpoints": int(max_points)}
        if since_iso:
            params["since"] = since_iso
        rows = self.client.execute(
            f"""
            WITH ranked AS (
              SELECT cloud, resource, metric, ts_at, value, unit,
                     labels->>'label' AS label, harvested_at,
                     row_number() OVER w AS rn,
                     count(*)     OVER w AS cnt
              FROM {SCHEMA}.infra_metrics {where}
              WINDOW w AS (PARTITION BY cloud, resource, metric ORDER BY ts_at)
            )
            SELECT cloud, resource, metric, ts_at, value, unit, label, harvested_at
            FROM ranked
            WHERE cnt <= :maxpoints
               OR rn = cnt
               OR (rn - 1) % GREATEST(1, (cnt / :maxpoints)::int) = 0
            ORDER BY cloud, resource, metric, ts_at
            """,
            params,
        )
        # The shared shaper reads a tuple in a fixed order; feed it the label as
        # a pre-extracted JSON object so its label lookup finds it (it expects a
        # labels_json string, so wrap the text back into the one key it reads).
        return _shape_infra_series(
            (
                (
                    r["cloud"],
                    r["resource"],
                    r["metric"],
                    r["ts_at"],
                    r["value"],
                    r["unit"],
                    json.dumps({"label": r["label"]}) if r.get("label") is not None else None,
                    r["harvested_at"],
                )
                for r in rows
            ),
            # SQL already thinned each series; do not thin again (that would drop
            # the evenly-strided points to a second, misaligned grid).
            max_points=10**9,
        )

    def session_updated_at(self, platform: str, native_id: str) -> str | None:
        rows = self.client.execute(
            f"""SELECT updated_at FROM {SCHEMA}.obs_sessions
                WHERE platform = :platform AND native_id = :native_id""",
            {"platform": platform, "native_id": native_id},
        )
        return rows[0]["updated_at"] if rows else None

    def openai_response_ids(self, limit: int = 50) -> list[str]:
        rows = self.client.execute(
            f"""SELECT platform_ref, MAX(ts) AS ts FROM {SCHEMA}.trace_events
                WHERE target = 'openai-platform' AND platform_ref IS NOT NULL
                GROUP BY platform_ref ORDER BY ts DESC LIMIT :limit""",
            {"limit": limit},
        )
        return [r["platform_ref"] for r in rows]

    # ---- brief feed (console + save_brief tool) ---------------------------

    def insert_brief(
        self,
        brief_md: str,
        *,
        session_id: str | None,
        queries_run: int,
        kind: str = BRIEF_OBSERVABILITY,
    ) -> None:
        self.client.execute(
            f"""INSERT INTO {SCHEMA}.obs_briefs
                    (brief_date, session_id, queries_run, brief_md, kind)
                VALUES (CURRENT_DATE, :session_id, :queries_run, :brief_md, :kind)""",
            {
                "session_id": session_id,
                "queries_run": queries_run,
                "brief_md": brief_md,
                "kind": kind,
            },
        )

    def list_briefs(
        self, limit: int = 20, kind: str | None = None, days: int | None = None
    ) -> list[dict[str, Any]]:
        """Newest first. `kind=None` returns every kind — which is what the
        analyst's own feed wants when it asks "what have I written before".

        `days` bounds the window by `created_at`, for the console's rolling
        view. It is deliberately separate from `limit`: a quiet week should
        show few briefs rather than backfilling older ones to reach a count,
        because "nothing was written this week" is exactly the state the panel
        needs to be able to express (D56).
        """
        clauses = []
        params: dict[str, Any] = {"limit": limit}
        if kind:
            clauses.append("kind = :kind")
            params["kind"] = kind
        if days:
            # NOT make_interval(days => :days): the Data API sends the value as
            # bigint and make_interval takes int, so Postgres rejects it with
            # "function make_interval(days => bigint) does not exist" — a type
            # error that reads like a missing function. Multiplying an interval
            # takes any numeric.
            clauses.append("created_at >= now() - (:days * INTERVAL '1 day')")
            params["days"] = days
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        return self.client.execute(
            f"""SELECT id, CAST(brief_date AS text) AS brief_date, session_id,
                       queries_run, brief_md, kind,
                       CAST(created_at AS text) AS created_at
                FROM {SCHEMA}.obs_briefs {where} ORDER BY id DESC LIMIT :limit""",
            params,
        )

    # ---- lab_state: operator artifacts a hosted console must not read from
    # a local file (WS13) ---------------------------------------------------

    def put_state(self, key: str, payload: Any) -> None:
        """Upsert one artifact. The producer is a script with the operator's
        cloud sessions; the reader is a console that may be running in a
        container with no `.a2alab` at all."""
        self.client.execute(
            f"""INSERT INTO {SCHEMA}.lab_state (key, payload, updated_at)
                VALUES (:key, CAST(:payload AS jsonb), now())
                ON CONFLICT (key) DO UPDATE SET
                  payload = EXCLUDED.payload, updated_at = EXCLUDED.updated_at""",
            {"key": key, "payload": json.dumps(payload, ensure_ascii=False)},
        )

    def get_state(self, key: str) -> dict[str, Any] | None:
        """The stored document plus `stored_at`, or None. Returns the artifact
        itself rather than a wrapper so callers render it unchanged — the
        freshness stamp is added as a field because an operator looking at a
        credential countdown needs to know how old it is."""
        rows = self.client.execute(
            f"""SELECT payload, CAST(updated_at AS text) AS updated_at
                FROM {SCHEMA}.lab_state WHERE key = :key""",
            {"key": key},
        )
        if not rows:
            return None
        payload = rows[0]["payload"]
        if isinstance(payload, str):
            payload = json.loads(payload)
        if isinstance(payload, dict):
            payload = {**payload, "stored_at": rows[0]["updated_at"]}
        return payload

    # ---- usage analytics (WS18) -------------------------------------------
    # The write is the /api/track proxy's job (writer secret); the reads feed
    # the "A2A Lab Monitoring" section. Kept here beside the other console
    # reads because the aggregation is pure SQL and belongs with the store,
    # not the request handler.

    def record_usage(
        self,
        event: str,
        *,
        visitor_id: str | None = None,
        persona: str | None = None,
        role: str | None = None,
        country: str | None = None,
        locale: str | None = None,
        section: str | None = None,
        detail: Any = None,
    ) -> None:
        """One usage row. `occurred_at` defaults to now() in the DB so the
        timestamp is the server's, not a client clock we cannot trust."""
        self.client.execute(
            f"""INSERT INTO {SCHEMA}.usage_events
                    (event, visitor_id, persona, role, country, locale, section, detail)
                VALUES (:event, :visitor_id, :persona, :role, :country, :locale,
                        :section, CAST(:detail AS jsonb))""",
            {
                "event": event[:64],
                "visitor_id": (visitor_id or None) and visitor_id[:64],
                "persona": (persona or None) and persona[:128],
                "role": (role or None) and role[:32],
                "country": (country or None) and country[:8],
                "locale": (locale or None) and locale[:32],
                "section": (section or None) and section[:64],
                "detail": _clip_json(detail) if detail is not None else None,
            },
        )

    def usage_stats(self, days: int | None = None) -> dict[str, Any]:
        """Rolling aggregates for the Monitoring section. `days=None` is the
        all-time window; otherwise the last N days by `occurred_at`.

        Returns totals, unique/returning visitors, a country and locale
        breakdown, the most-viewed sections and experiments, and how many
        visitors used the Lab Guide — everything the console renders, computed
        in SQL so the row set never has to cross the wire.
        """
        # See list_briefs: the Data API sends :days as bigint and make_interval
        # rejects it, so bound with a multiplied interval literal instead.
        where = "WHERE occurred_at >= now() - (:days * INTERVAL '1 day')" if days else ""
        params: dict[str, Any] = {}
        if days:
            params["days"] = days

        def q(sql: str) -> list[dict[str, Any]]:
            return self.client.execute(sql, params)

        totals = q(
            f"""SELECT
                    count(*) FILTER (WHERE event = 'site_visit')   AS visits,
                    count(*) FILTER (WHERE event = 'persona_login') AS logins,
                    count(*) FILTER (WHERE event = 'nav')          AS navs,
                    count(DISTINCT visitor_id)                     AS unique_visitors
                FROM {SCHEMA}.usage_events {where}"""
        )
        # A returning visitor is one whose id appears on more than one calendar
        # day in the window — a single long session is still one visitor.
        returning = q(
            f"""SELECT count(*) AS n FROM (
                    SELECT visitor_id
                    FROM {SCHEMA}.usage_events {where}
                    {"AND" if where else "WHERE"} visitor_id IS NOT NULL
                    GROUP BY visitor_id
                    HAVING count(DISTINCT date_trunc('day', occurred_at)) > 1
                ) t"""
        )
        by_country = q(
            f"""SELECT COALESCE(country, '??') AS country,
                       count(DISTINCT visitor_id) AS visitors
                FROM {SCHEMA}.usage_events {where}
                {"AND" if where else "WHERE"} event = 'site_visit'
                GROUP BY 1 ORDER BY visitors DESC, country LIMIT 30"""
        )
        by_locale = q(
            f"""SELECT COALESCE(locale, 'unknown') AS locale,
                       count(DISTINCT visitor_id) AS visitors
                FROM {SCHEMA}.usage_events {where}
                {"AND" if where else "WHERE"} event = 'site_visit'
                GROUP BY 1 ORDER BY visitors DESC, locale LIMIT 20"""
        )
        by_section = q(
            f"""SELECT section, count(*) AS views,
                       count(DISTINCT visitor_id) AS visitors
                FROM {SCHEMA}.usage_events {where}
                {"AND" if where else "WHERE"} event = 'nav' AND section IS NOT NULL
                GROUP BY section ORDER BY views DESC LIMIT 40"""
        )
        # Experiments viewed: nav rows into the experiment section carry the
        # scenario/cell name in detail->>'name'. Distinct from the section
        # count, which is one row for "the experiments section was opened".
        experiments = q(
            f"""SELECT detail->>'name' AS name, count(*) AS views,
                       count(DISTINCT visitor_id) AS visitors
                FROM {SCHEMA}.usage_events {where}
                {"AND" if where else "WHERE"} event = 'nav'
                    AND section = 'experiment' AND detail->>'name' IS NOT NULL
                GROUP BY 1 ORDER BY views DESC LIMIT 40"""
        )
        guide = q(
            f"""SELECT count(DISTINCT visitor_id) AS visitors, count(*) AS opens
                FROM {SCHEMA}.usage_events {where}
                {"AND" if where else "WHERE"} event = 'nav' AND section = 'guide'"""
        )
        # Logins by role: who is signing in and how often. persona_login rows
        # carry the role stamped from the verified JWT (never anonymous — an
        # unauthenticated caller cannot fire this event), so an empty role here
        # means an older row, surfaced as 'unknown' rather than dropped.
        logins_by_role = q(
            f"""SELECT COALESCE(role, 'unknown') AS role,
                       count(*)                    AS logins,
                       count(DISTINCT persona)     AS people
                FROM {SCHEMA}.usage_events {where}
                {"AND" if where else "WHERE"} event = 'persona_login'
                GROUP BY 1 ORDER BY logins DESC, role"""
        )
        # Where those logins came from — the country breakdown for sign-ins
        # specifically (distinct from by_country, which counts visitors).
        logins_by_country = q(
            f"""SELECT COALESCE(country, '??') AS country,
                       count(*)                  AS logins
                FROM {SCHEMA}.usage_events {where}
                {"AND" if where else "WHERE"} event = 'persona_login'
                GROUP BY 1 ORDER BY logins DESC, country LIMIT 30"""
        )
        t = totals[0] if totals else {}
        return {
            "window_days": days,
            "totals": {
                "visits": int(t.get("visits") or 0),
                "logins": int(t.get("logins") or 0),
                "navs": int(t.get("navs") or 0),
                "unique_visitors": int(t.get("unique_visitors") or 0),
                "returning_visitors": int((returning[0].get("n") if returning else 0) or 0),
            },
            "by_country": by_country,
            "by_locale": by_locale,
            "by_section": by_section,
            "experiments": experiments,
            "guide": guide[0] if guide else {"visitors": 0, "opens": 0},
            "logins_by_role": logins_by_role,
            "logins_by_country": logins_by_country,
        }

    # ---- reads (WS13 item 6 / D49) ----------------------------------------
    # Until 2026-07-28 the console's `_obs_store()` returned the sqlite
    # ObsStore unconditionally, so the Observability section rendered whatever
    # the LOCAL harvest had written to traces/lab.db while the hosted harvest
    # Lambda filled Aurora. Two stores drifting apart, invisibly, because the
    # laptop always had a lab.db to show. Hosting the console made it obvious:
    # a container has no lab.db at all, so the section was simply empty.
    #
    # The SQL below is a direct translation of the sqlite twin's, with two
    # differences forced by Postgres: jsonb columns need `::text` to come back
    # as strings, and a LIKE against jsonb has to cast first. The rider regexes
    # and the usage rollup are imported rather than copied.

    def summary(self) -> dict[str, Any]:
        from observability.store import accumulate_usage

        out: dict[str, Any] = {"platforms": {}}
        for row in self.client.execute(
            f"SELECT platform, COUNT(*) AS sessions FROM {SCHEMA}.obs_sessions GROUP BY platform"
        ):
            out["platforms"].setdefault(row["platform"], {})["sessions"] = row["sessions"]
        for row in self.client.execute(
            f"SELECT platform, COUNT(*) AS events FROM {SCHEMA}.obs_events GROUP BY platform"
        ):
            out["platforms"].setdefault(row["platform"], {})["events"] = row["events"]
        for row in self.client.execute(
            f"SELECT platform, last_harvest_at, status, detail FROM {SCHEMA}.obs_harvest"
        ):
            out["platforms"].setdefault(row["platform"], {})["harvest"] = {
                "at": row["last_harvest_at"],
                "status": row["status"],
                "detail": row["detail"],
            }
        for row in self.client.execute(
            f"""SELECT platform, usage_json::text AS usage_json
                FROM {SCHEMA}.obs_sessions WHERE usage_json IS NOT NULL"""
        ):
            accumulate_usage(out["platforms"], row["platform"], row["usage_json"])
        return out

    def list_sessions(
        self, platform: str | None = None, limit: int = 200, *, include_raw: bool = False
    ) -> list[dict[str, Any]]:
        # raw_json is OPT-IN because it is unbounded (clipped at 100k chars/row)
        # and this returns up to `limit` rows — pulling it for every listing
        # would blow the Data API's ~1 MB result budget for chatty platforms.
        # sqlite's `SELECT s.*` always includes it, so callers that read
        # raw ran fine locally and silently got an empty raw against Aurora
        # (the coding-telemetry activity tiles: sessions/metrics live in raw).
        raw_col = "s.raw_json::text AS raw_json," if include_raw else ""
        q = f"""SELECT s.platform, s.native_id, s.lab_session_id, s.title, s.status,
                       s.created_at, s.updated_at, s.usage_json::text AS usage_json,
                       {raw_col}
                       s.harvested_at,
                       (SELECT COUNT(*) FROM {SCHEMA}.obs_events e
                         WHERE e.platform = s.platform
                           AND e.native_session_id = s.native_id) AS event_count,
                       (SELECT COUNT(DISTINCT t.trace_id) FROM {SCHEMA}.trace_events t
                         WHERE t.platform_ref = s.native_id) AS lab_trace_count
                FROM {SCHEMA}.obs_sessions s"""
        params: dict[str, Any] = {"limit": limit}
        if platform:
            q += " WHERE s.platform = :platform"
            params["platform"] = platform
        # COALESCE, matching sqlite: created_at is nullable, and in Postgres a
        # NULL sorts FIRST under DESC — the nulls would push real sessions off
        # the end of the LIMIT.
        q += " ORDER BY COALESCE(s.created_at, '') DESC LIMIT :limit"
        return [dict(r) for r in self.client.execute(q, params)]

    def list_events(self, platform: str, native_session_id: str) -> list[dict[str, Any]]:
        """One session's harvested events, PAGED to fit the Data API's 1 MB cap.

        A busy session's raw payloads run to megabytes (2.43 MB measured), so a
        single SELECT fails with UnsupportedResultException — and it fails on
        exactly the sessions worth looking at. The page size is derived from the
        widest row in this session rather than guessed, because the rows vary by
        two orders of magnitude between platforms.
        """
        args = {"platform": platform, "sid": native_session_id}
        widest = self.client.execute(
            f"""SELECT COALESCE(MAX(LENGTH(raw_json::text)), 0) AS mx
                FROM {SCHEMA}.obs_events
                WHERE platform = :platform AND native_session_id = :sid""",
            args,
        )
        per_page = max(1, _DATA_API_RESULT_BUDGET // max(1, int(widest[0]["mx"] or 1)))

        out: list[dict[str, Any]] = []
        offset = 0
        while True:
            rows = self.client.execute(
                f"""SELECT platform, native_session_id, event_id, event_type,
                           processed_at, summary, usage_json::text AS usage_json,
                           raw_json::text AS raw_json, harvested_at
                    FROM {SCHEMA}.obs_events
                    WHERE platform = :platform AND native_session_id = :sid
                    ORDER BY COALESCE(processed_at, ''), event_id
                    LIMIT :limit OFFSET :offset""",
                {**args, "limit": per_page, "offset": offset},
            )
            out.extend(dict(r) for r in rows)
            if len(rows) < per_page:
                return out
            offset += per_page

    def _riders(self, needle: str, sql_pattern: str) -> dict[str, str]:
        """(platform:native_id) -> rider value extracted from harvested events.

        The D27 rider is text INSIDE the platform's own recorded payload, so
        this is a text-level join: it survives hops where no header or metadata
        field does, which is the whole reason it exists.

        The extraction runs in SQL, unlike the sqlite twin which scans in
        Python. Not a style choice — the RDS Data API caps a result at **1 MB**
        and the matching `raw_json` payloads total ~3.6 MB, so pulling them
        back to regex locally fails outright with UnsupportedResultException.
        `substring(... from ...)` returns the first capture group, so only the
        short rider value crosses the wire and the result is one small row per
        session.

        MIN() rather than "whichever row came first": the sqlite version takes
        an arbitrary matching event, so this is at worst equally arbitrary and
        at best deterministic.
        """
        return {
            f"{r['platform']}:{r['native_session_id']}": r["rider"]
            for r in self.client.execute(
                f"""SELECT platform, native_session_id,
                           MIN(substring(raw_json::text from :pattern)) AS rider
                    FROM {SCHEMA}.obs_events
                    WHERE raw_json::text LIKE :needle
                      AND substring(raw_json::text from :pattern) IS NOT NULL
                    GROUP BY platform, native_session_id""",
                {"needle": f"%{needle}%", "pattern": sql_pattern},
            )
            if r.get("rider")
        }

    def session_callers(self) -> dict[str, str]:
        return self._riders("caller-agent", CALLER_RIDER_SQL)

    def session_lab_traces(self) -> dict[str, str]:
        return self._riders("lab-trace", LAB_TRACE_RIDER_SQL)

    def lab_traces_for(self, native_id: str) -> list[str]:
        return [
            r["trace_id"]
            for r in self.client.execute(
                f"SELECT DISTINCT trace_id FROM {SCHEMA}.trace_events "
                "WHERE platform_ref = :native_id",
                {"native_id": native_id},
            )
        ]

    def close(self) -> None:
        self.client.close()


class PostgresSink:
    """TraceSink writing hops into lab.trace_events (ADR D23) — the cloud
    successor to DynamoDbSink as the durable store and the table Data 360's
    Aurora Postgres zero-copy connector federates for M10. Satisfies the
    TraceSink contract (emit(dict), never raises into the request path —
    TraceRecorder contains failures).

    Writes are OFF the request path: emit() queues and one worker thread
    inserts, in order. The cluster auto-pauses after 5 idle minutes (0 ACU),
    and the first Data API call after that waits ~25 s for the resume — inline,
    that stalled whichever request recorded the hop (a 0.4 s memory read
    returned at 27 s against Apex's 20 s callout, 2026-10-13). atexit drains
    the queue so a short-lived script or a SIGTERM'd task still lands its hops.

    Except in a Lambda (the shim, the fan-out server), which stays inline: the
    sandbox freezes when the handler returns, so a queued hop would wait for
    the next invocation — or be lost with a recycled environment, atexit unrun.
    """

    DRAIN_S = 30.0  # outlasts one Aurora resume; within Fargate's stop timeout

    def __init__(self, client: PgClient | None = None, *, background: bool | None = None):
        import atexit
        import queue

        self.client = client or PgClient.from_env()
        if background is None:
            background = not os.environ.get("AWS_LAMBDA_FUNCTION_NAME")
        self._queue: queue.Queue[dict[str, Any]] | None = None
        if background:
            self._queue = queue.Queue()
            threading.Thread(target=self._drain_forever, name="pg-trace-sink", daemon=True).start()
            atexit.register(self.flush, self.DRAIN_S)

    def emit(self, event_dict: dict[str, Any]) -> None:
        if self._queue is None:
            self._insert(event_dict)
        else:
            self._queue.put(event_dict)

    def flush(self, timeout: float = DRAIN_S) -> bool:
        """Wait until every queued hop is written (or failed); False on timeout."""
        deadline = time.monotonic() + timeout
        while self._queue is not None and self._queue.unfinished_tasks:
            if time.monotonic() > deadline:
                return False
            time.sleep(0.05)
        return True

    def _drain_forever(self) -> None:
        import sys

        while True:
            event_dict = self._queue.get()
            try:
                self._insert(event_dict)
            except Exception as exc:  # noqa: BLE001 - the worker must outlive one bad hop
                print(f"[trace] PostgresSink failed: {type(exc).__name__}: {exc}",
                      file=sys.stderr)  # fmt: skip
            finally:
                self._queue.task_done()

    def _insert(self, event_dict: dict[str, Any]) -> None:
        ts = float(event_dict.get("ts") or time.time())
        self.client.execute(
            f"""INSERT INTO {SCHEMA}.trace_events
                (trace_id, hop_seq, ts, ts_at, source, target, protocol,
                 transport_detail, status, latency_ms, platform_ref,
                 request_payload_raw, response_payload_raw)
                VALUES (:trace_id, :hop_seq, :ts, to_timestamp(:ts), :source, :target,
                        :protocol, :transport_detail, :status, :latency_ms, :platform_ref,
                        CAST(:request AS jsonb), CAST(:response AS jsonb))
                ON CONFLICT (trace_id, hop_seq, ts) DO NOTHING""",
            {
                "trace_id": event_dict["trace_id"],
                "hop_seq": int(event_dict.get("hop_seq") or 0),
                "ts": ts,
                "source": event_dict.get("source"),
                "target": event_dict.get("target"),
                "protocol": event_dict.get("protocol"),
                "transport_detail": event_dict.get("transport_detail"),
                "status": event_dict.get("status"),
                "latency_ms": event_dict.get("latency_ms"),
                "platform_ref": event_dict.get("platform_ref"),
                "request": json.dumps(
                    event_dict.get("request_payload_raw"), default=str, ensure_ascii=False
                ),
                "response": json.dumps(
                    event_dict.get("response_payload_raw"), default=str, ensure_ascii=False
                ),
            },
        )
