#!/usr/bin/env bash
# Host the lab console on ECS Fargate, behind the ALB the bridge already has
# (WS13 item 1).
#
#   deploy/console/deploy_console.sh                # build, push, create-or-update
#   deploy/console/deploy_console.sh --skip-build   # redeploy the current image
#
# Written 2026-07-28 from the proven deploy/bridge script. First run happened
# 2026-07-28 (it surfaced the fail-open auth gap, hardened per D48) and it is the
# routine console-deploy path since. Its one risky step is the listener rule
# (below), which touches a load balancer Salesforce depends on — the rule is
# idempotent and leaves the bridge on the listener's DEFAULT action, so a
# re-run cannot break Path A.
#
# WHY THE BRIDGE'S ALB rather than one per service: a second load balancer is
# ~$16/month for nothing. The bridge ALB already terminates TLS on :443 with
# the imported Cloudflare Origin certificate for *.agenticthings.com, which
# covers every lab hostname — so an additional face costs a target group, a
# listener RULE and a Fargate task. Host-based routing keeps the bridge on the
# listener's DEFAULT action, so a mistake in this rule cannot break Path A:
# unmatched traffic still falls through to the bridge exactly as today.
#
# DNS IS NOT TOUCHED HERE, deliberately, exactly as the bridge cutover was
# done. The rule is verified against the ALB's own hostname with a Host header
# first; pointing console-lab at the ALB is a separate, reversible one-field
# edit in Cloudflare. See the note printed at the end.
#
# Requires: .env populated, an authenticated AWS session (aws sso login,
# Zscaler ON), and Docker signed in to the container registry.
set -euo pipefail
cd "$(dirname "$0")/../.."
set -a; source .env; set +a
: "${A2ALAB_TOKEN:?set A2ALAB_TOKEN in .env — a token this deploy ships is a token it requires (D80/F06)}"
: "${BRIDGE_TOKEN:?set BRIDGE_TOKEN in .env — a token this deploy ships is a token it requires (D80/F06)}"
: "${A2ALAB_FANOUT_MCP_TOKEN:?set A2ALAB_FANOUT_MCP_TOKEN in .env — a token this deploy ships is a token it requires (D80/F06)}"
: "${A2ALAB_MEMORY_DATA_SPACE:?set A2ALAB_MEMORY_DATA_SPACE in .env — Agentic Memory has no implicit data-space target (D112)}"
source deploy/aws_preflight.sh

REGION="${AWS_REGION:-us-east-1}"
NAME=a2alab-console
CLUSTER=a2alab
BRIDGE_NAME=a2alab-bridge             # whose ALB and cluster this joins
TASK_ROLE=a2alab-console-task
EXEC_ROLE=a2alab-console-exec
CONTAINER_PORT=8200
# The hostname this face answers on. No fallback default: a ${VAR:-...} here
# would route someone else's checkout at the author's hostname.
HOSTNAME_="${CONSOLE_HOSTNAME:?set CONSOLE_HOSTNAME in .env - e.g. console-lab.example.com}"
# Rule priority on the shared listener. Low numbers match first; the bridge is
# the default action and has no rule, so any free priority works.
RULE_PRIORITY="${CONSOLE_RULE_PRIORITY:-20}"
SKIP_BUILD="${1:-}"

ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
ECR="$ACCOUNT.dkr.ecr.$REGION.amazonaws.com/$NAME"

# ---- image ------------------------------------------------------------------
if [ "$SKIP_BUILD" != "--skip-build" ]; then
  aws ecr describe-repositories --repository-names "$NAME" --region "$REGION" >/dev/null 2>&1 \
    || aws ecr create-repository --repository-name "$NAME" --region "$REGION" >/dev/null
  aws ecr get-login-password --region "$REGION" \
    | docker login --username AWS --password-stdin "$ACCOUNT.dkr.ecr.$REGION.amazonaws.com" >/dev/null
  docker build --platform linux/arm64 -f deploy/console/Dockerfile -t "$NAME" .
  docker tag "$NAME:latest" "$ECR:latest"
  docker push "$ECR:latest" >/dev/null
  echo "pushed $ECR:latest"
fi

# ---- credentials -> Secrets Manager (D39/F1) --------------------------------
# Same rule as every other hosted seam: secrets are fetched at container start
# from one secret, never carried on the task definition.
SECRET_NAME=a2alab/runtime/console
SECRET_JSON=$(python3 - <<'PY'
import json, os, pathlib
keys = [
    "A2ALAB_TOKEN",          # the console's own service token
    "ANTHROPIC_API_KEY",     # the Lab Guide answers in-process
    "OPENAI_API_KEY",
    "OPENAI_AGENTS_API_KEY",  # D123 dedicated managed-session runtime key
    "SF_CLIENT_ID", "SF_CLIENT_SECRET",
    "SF_CLIENT_ID_OPENAI", "SF_CLIENT_SECRET_OPENAI",
    "SF_MEMORY_AGENT_ID",  # D121 dedicated Agentforce memory BotDefinition
    # The _OBS connected app is a SECOND credential pair (D37/F6, per-caller
    # identity) and was missed on the first run: both landed in plaintext on
    # the task definition, which is exactly what this secret exists to prevent.
    "SF_CLIENT_ID_OBS", "SF_CLIENT_SECRET_OBS",
    # D102: host-side CMA executes in THIS console task. Its supplier-memory
    # seed/recall calls therefore need the dedicated memory ECA identity here,
    # not in the faces task.
    "SF_CLIENT_ID_MEMORY",
    # WS32: the POS ECA consumer key (JWT `iss`) for the customer-memory exhibit's
    # "ring up a purchase" button, which posts one order to the Ingestion API from
    # THIS task (per-caller identity, D37). The run-as user rides plain env.
    "SF_CLIENT_ID_POS",
    # D106/D109: the a2a_lab_af_a2a client-credentials pair. The console's
    # Components rows fetch the NATIVE Agentforce A2A card, which is the extended
    # /v1/card behind the same OrgJWT the a2a-native tool uses (the public
    # well-known card 401s). The SECRET is *_SECRET-shaped, so without this line
    # is_secret() drops it and the card row reports the missing variable.
    "SF_AF_A2A_CLIENT_ID", "SF_AF_A2A_CLIENT_SECRET",
    # D107: selectable customer key -> org-specific unified profile id. The
    # management API resolves it server-side; profile ids never reach the browser.
    "A2ALAB_MEMORY_CUSTOMER_MAP",
    # WS19/M10: the a2a_lab_tab_embed ECA consumer key (JWT `iss`) that mints the
    # Tableau Next frontdoor URL for the owner-only inline dashboard. The frontdoor
    # is minted with a JWT-BEARER assertion (client-credentials can't reach
    # /singleaccess — it never grants `web`), so the CONSUMER SECRET is not used
    # for this seam; the RS256 signing key (A2ALAB_TAB_EMBED_JWT_KEY) is loaded
    # from the local PEM below, exactly like the lab JWT keypair.
    "SF_CLIENT_ID_TAB_EMBED",
    "AZURE_TENANT_ID", "AZURE_CLIENT_ID", "AZURE_CLIENT_SECRET",
    "BRIDGE_TOKEN",
    "A2ALAB_FANOUT_MCP_TOKEN",   # bearer for the remote fan-out server (D41)
    # WS18/D62 usage analytics: the external AWS logger's API key. The env
    # builder below classifies it secret by name (*_KEY) and so drops it from
    # the plain task def — but excluding a credential without RELOCATING it just
    # deletes it (the SF_CLIENT_ID_OBS lesson). Its URL is not secret-shaped and
    # rides plain env via the os.environ scan. Without the key here, /api/track
    # stores rows but the Slack forward silently no-ops.
    "A2ALAB_LOGGING_API_KEY",
    # The persona passwords (D36). The is_secret() rule below keeps every
    # *_PASSWORD off the task definition, which is right — but excluding a
    # credential without RELOCATING it just deletes it. That is what happened
    # on the first hardened deploy: the hosted console held no passwords at
    # all and rejected every login with a correct-looking "wrong user or
    # password".
    "A2ALAB_MASTER_PASSWORD", "A2ALAB_OPERATOR_PASSWORD", "A2ALAB_VIEWER_PASSWORD",
    # The separate obs OAuth issuer signs short-lived obs:read access tokens.
    # It must match the key on the obs MCP Lambda, never the task definition.
    "A2ALAB_OBS_OAUTH_SECRET",
    # WS10 SP1: the MuleSoft Omni Gateway's client-credentials pair. The console
    # validates the gateway's POST /oauth/token against these two via
    # identity.authenticate_client, then mints a role=machine JWT. They are the
    # D48 blind spot AGAIN: authenticate_client reads them indirectly
    # (os.environ.get(id_env) where id_env comes from the SERVICE_CLIENTS dict),
    # so the ENV_JSON scan below — which only matches a literal-string subscript
    # of os.environ[...] — never sees them. Enumerate them here or the hosted console runs with both
    # unset, authenticate_client hits `continue` (not configured), and every
    # /oauth/token returns "invalid client": SP1 ships broken. Anypoint side is
    # the matching secured deployment variable (spec §4).
    "A2ALAB_MULE_GW_CLIENT_ID", "A2ALAB_MULE_GW_CLIENT_SECRET",
    # WS26/D82: the Jev unit gate's bearer. Same blind spot twice over — the
    # client reads it through API_KEY_ENV (invisible to the ENV_JSON scan) and
    # it is *_KEY-shaped (dropped by is_secret) — so without this line the
    # hosted gate always fails open. TYPESAFE_BASE_URL/_MODEL and the
    # A2ALAB_JEV_GATE_* bands are literal os.environ reads and ride plain env.
    "TYPESAFE_API_KEY",
]
payload = {k: os.environ[k] for k in keys if os.environ.get(k)}
if "A2ALAB_MEMORY_CUSTOMER_MAP" in payload:
    customer_map = json.loads(payload["A2ALAB_MEMORY_CUSTOMER_MAP"])
    if not isinstance(customer_map, dict) or not all(
        isinstance(k, str) and isinstance(v, str) and k and v
        for k, v in customer_map.items()
    ):
        raise SystemExit("A2ALAB_MEMORY_CUSTOMER_MAP must be a non-empty-string JSON object")

# The lab JWT keypair. The console ISSUES tokens (/api/login), so unlike a seam
# that only verifies it must carry the signing half. Both live in .a2alab/ —
# files no container has — and without them the container silently generates a
# fresh keypair per task: login appears to work, and every session dies at the
# next deploy because the key that signed it no longer exists.
key_dir = pathlib.Path(os.environ.get("A2ALAB_JWT_DIR", ".a2alab"))
for name, filename in (("A2ALAB_JWT_PRIVATE_KEY", "lab_jwt_private.pem"),
                       ("A2ALAB_JWT_PUBLIC_KEY", "lab_jwt_public.pem")):
    path = key_dir / filename
    if path.exists():
        payload[name] = path.read_text()

# WS19/M10: the RS256 key that signs the Tableau Next frontdoor JWT-bearer
# assertion. Same shape as the lab keypair — a .a2alab/ file no container has, so
# it must ride the secret. Without it the console offers the embed (the consumer
# key + run-as user are present in plain env) and then 503s on every frontdoor
# mint. Env var wins if already set; else the local PEM.
_embed_key = key_dir / "tab_embed_jwt_private.pem"
if os.environ.get("A2ALAB_TAB_EMBED_JWT_KEY"):
    payload["A2ALAB_TAB_EMBED_JWT_KEY"] = os.environ["A2ALAB_TAB_EMBED_JWT_KEY"]
elif _embed_key.exists():
    payload["A2ALAB_TAB_EMBED_JWT_KEY"] = _embed_key.read_text()

# D102: the memory ECA's RS256 key. The run-as user is a non-secret env value;
# this signing key is a local PEM and must be relocated into the runtime secret.
_memory_key = key_dir / "memory_jwt_private.pem"
if os.environ.get("A2ALAB_MEMORY_JWT_KEY"):
    payload["A2ALAB_MEMORY_JWT_KEY"] = os.environ["A2ALAB_MEMORY_JWT_KEY"]
elif _memory_key.exists():
    payload["A2ALAB_MEMORY_JWT_KEY"] = _memory_key.read_text()
else:
    raise SystemExit(
        f"memory signing key is required: set A2ALAB_MEMORY_JWT_KEY or create {_memory_key}"
    )
print(json.dumps(payload))
PY
)
aws secretsmanager describe-secret --region "$REGION" --secret-id "$SECRET_NAME" >/dev/null 2>&1 \
  && aws secretsmanager put-secret-value --region "$REGION" --secret-id "$SECRET_NAME" \
       --secret-string "$SECRET_JSON" >/dev/null \
  || aws secretsmanager create-secret --region "$REGION" --name "$SECRET_NAME" \
       --secret-string "$SECRET_JSON" >/dev/null
SECRET_ARN=$(aws secretsmanager describe-secret --region "$REGION" \
  --secret-id "$SECRET_NAME" --query 'ARN' --output text)
echo "secret ready: $SECRET_NAME"

# ---- roles -------------------------------------------------------------------
TRUST='{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"ecs-tasks.amazonaws.com"},"Action":"sts:AssumeRole"}]}'

EXEC_ARN=$(aws iam get-role --role-name "$EXEC_ROLE" --query 'Role.Arn' --output text 2>/dev/null) || {
  EXEC_ARN=$(aws iam create-role --role-name "$EXEC_ROLE" \
    --assume-role-policy-document "$TRUST" --query 'Role.Arn' --output text)
  aws iam attach-role-policy --role-name "$EXEC_ROLE" \
    --policy-arn arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy
  sleep 8
}
# The EXECUTION role pulls the image and resolves secrets at start; the TASK
# role is what the running code uses. Both need Secrets Manager here, for
# different reasons and at different times.
aws iam put-role-policy --role-name "$EXEC_ROLE" --policy-name read-console-secret \
  --policy-document "{\"Version\":\"2012-10-17\",\"Statement\":[{\"Effect\":\"Allow\",\"Action\":\"secretsmanager:GetSecretValue\",\"Resource\":\"$SECRET_ARN\"}]}"

TASK_ARN=$(aws iam get-role --role-name "$TASK_ROLE" --query 'Role.Arn' --output text 2>/dev/null) || {
  TASK_ARN=$(aws iam create-role --role-name "$TASK_ROLE" \
    --assume-role-policy-document "$TRUST" --query 'Role.Arn' --output text)
  sleep 8
}

# Aurora through the Data API, both roles: the console READS traces, obs rows
# and briefs, and WRITES hops for runs it fires. Writer secret included because
# a run started from the console records its own trace.
PG_STMTS=""
if [ -n "${A2ALAB_PG_CLUSTER_ARN:-}" ]; then
  PG_STMTS="{\"Effect\":\"Allow\",\"Action\":[\"rds-data:ExecuteStatement\",\"rds-data:BatchExecuteStatement\"],\"Resource\":\"$A2ALAB_PG_CLUSTER_ARN\"},
    {\"Effect\":\"Allow\",\"Action\":\"secretsmanager:GetSecretValue\",\"Resource\":\"arn:aws:secretsmanager:$REGION:$ACCOUNT:secret:a2alab/*\"},"
fi
# bedrock-agentcore:InvokeAgentRuntime — the Run buttons reach the hosted
# Claude/OpenAI runtimes, which have an IAM data plane and no URL (D26).
# lambda:InvokeFunction — the Harvest button fires the scheduled harvest
# Lambda asynchronously rather than sweeping in-process (D54): a full sweep
# outlives the ALB's 120s idle timeout, and that function already holds the
# platform credentials this container does not.
HARVEST_FN="${A2ALAB_HARVEST_FUNCTION:-a2alab-obs-harvest}"
aws iam put-role-policy --role-name "$TASK_ROLE" --policy-name console-access \
  --policy-document "{\"Version\":\"2012-10-17\",\"Statement\":[
    $PG_STMTS
    {\"Effect\":\"Allow\",\"Action\":\"lambda:InvokeFunction\",\"Resource\":\"arn:aws:lambda:$REGION:$ACCOUNT:function:$HARVEST_FN\"},
    {\"Effect\":\"Allow\",\"Action\":\"bedrock-agentcore:InvokeAgentRuntime\",\"Resource\":\"*\"}
  ]}"

# ---- network: join the bridge's VPC, subnets and ALB -------------------------
VPC=$(aws ec2 describe-vpcs --region "$REGION" --filters Name=isDefault,Values=true \
  --query 'Vpcs[0].VpcId' --output text)
SUBNETS=$(aws ec2 describe-subnets --region "$REGION" --filters Name=vpc-id,Values="$VPC" \
  --query 'Subnets[].SubnetId' --output text | tr '\t' ',')

ALB_ARN=$(aws elbv2 describe-load-balancers --region "$REGION" --names "$BRIDGE_NAME" \
  --query 'LoadBalancers[0].LoadBalancerArn' --output text 2>/dev/null) || {
  echo "no ALB named $BRIDGE_NAME — deploy the bridge first (deploy/bridge/deploy_bridge.sh)"
  exit 1
}
ALB_DNS=$(aws elbv2 describe-load-balancers --region "$REGION" --load-balancer-arns "$ALB_ARN" \
  --query 'LoadBalancers[0].DNSName' --output text)

# The task security group must accept traffic from the ALB's. Reuse the
# bridge's ALB SG as the source rather than opening the port to the world.
ALB_SG=$(aws elbv2 describe-load-balancers --region "$REGION" --load-balancer-arns "$ALB_ARN" \
  --query 'LoadBalancers[0].SecurityGroups[0]' --output text)
sg_id() { aws ec2 describe-security-groups --region "$REGION" \
  --filters Name=group-name,Values="$1" Name=vpc-id,Values="$VPC" \
  --query 'SecurityGroups[0].GroupId' --output text 2>/dev/null; }
TASK_SG=$(sg_id "$NAME-task")
if [ "$TASK_SG" = "None" ] || [ -z "$TASK_SG" ]; then
  TASK_SG=$(aws ec2 create-security-group --region "$REGION" --group-name "$NAME-task" \
    --description "console tasks, ALB only" --vpc-id "$VPC" --query 'GroupId' --output text)
  aws ec2 authorize-security-group-ingress --region "$REGION" --group-id "$TASK_SG" \
    --protocol tcp --port "$CONTAINER_PORT" --source-group "$ALB_SG" >/dev/null
fi

TG_ARN=$(aws elbv2 describe-target-groups --region "$REGION" --names "$NAME" \
  --query 'TargetGroups[0].TargetGroupArn' --output text 2>/dev/null) || {
  TG_ARN=$(aws elbv2 create-target-group --region "$REGION" --name "$NAME" \
    --protocol HTTP --port "$CONTAINER_PORT" --vpc-id "$VPC" --target-type ip \
    --health-check-path /healthz --health-check-interval-seconds 30 \
    --healthy-threshold-count 2 --unhealthy-threshold-count 3 \
    --query 'TargetGroups[0].TargetGroupArn' --output text)
}

# ---- the listener rule — the one step that touches Path A's load balancer ----
# A RULE, never a change to the default action: unmatched traffic keeps going
# to the bridge, so the worst case for a wrong host pattern is that the console
# is unreachable, not that Salesforce is.
add_rule() {
  local listener=$1
  local existing
  existing=$(aws elbv2 describe-rules --region "$REGION" --listener-arn "$listener" \
    --query "Rules[?Conditions[?Field=='host-header' && contains(Values, '$HOSTNAME_')]].RuleArn | [0]" \
    --output text 2>/dev/null)
  if [ "$existing" != "None" ] && [ -n "$existing" ]; then
    aws elbv2 modify-rule --region "$REGION" --rule-arn "$existing" \
      --actions Type=forward,TargetGroupArn="$TG_ARN" >/dev/null
    echo "  updated rule on $(basename "$listener")"
  else
    aws elbv2 create-rule --region "$REGION" --listener-arn "$listener" \
      --priority "$RULE_PRIORITY" \
      --conditions Field=host-header,Values="$HOSTNAME_" \
      --actions Type=forward,TargetGroupArn="$TG_ARN" >/dev/null
    echo "  created rule on $(basename "$listener")"
  fi
}
for port in 443 80; do
  L=$(aws elbv2 describe-listeners --region "$REGION" --load-balancer-arn "$ALB_ARN" \
    --query "Listeners[?Port==\`$port\`].ListenerArn | [0]" --output text 2>/dev/null)
  [ "$L" = "None" ] || [ -z "$L" ] || add_rule "$L"
done

# ---- task definition + service -----------------------------------------------
aws logs create-log-group --region "$REGION" --log-group-name "/ecs/$NAME" >/dev/null 2>&1 || true

ENV_JSON=$(A2ALAB_RUNTIME_SECRET_ARN="$SECRET_ARN" \
           DEPLOY_REGION="$REGION" python3 - <<'PY'
import json, os, pathlib, re

# Same derivation as the bridge: targets.yaml's ${VAR}s plus what the code
# actually reads, because a client can read os.environ for something that
# appears in no config file (SF_AGENT_ID is the case that taught this).
targets = pathlib.Path("config/targets.yaml").read_text()
body = "\n".join(ln.split("#", 1)[0] for ln in targets.splitlines())
referenced = set(re.findall(r"\$\{([A-Z0-9_]+)\}", body))
for path in pathlib.Path("src").rglob("*.py"):
    for m in re.finditer(r"""os\.environ(?:\.get)?[(\[]\s*["']([A-Z0-9_]{3,})["']""", path.read_text()):
        referenced.add(m.group(1))

SECRETS = {"A2ALAB_TOKEN", "BRIDGE_TOKEN", "SF_CLIENT_ID", "SF_CLIENT_SECRET",
           "SF_MEMORY_AGENT_ID",
           "SF_CLIENT_ID_OBS", "SF_CLIENT_SECRET_OBS",
           "SF_CLIENT_ID_OPENAI", "SF_CLIENT_SECRET_OPENAI",
           # The embed consumer key (JWT `iss`) is kept off the plain task def
           # like the other SF_CLIENT_ID*; the signing key (…JWT_KEY) is caught
           # by the KEY-name rule; the run-as username is not secret-shaped and
           # rides plain env so the code can read it.
           "SF_CLIENT_ID_TAB_EMBED", "SF_CLIENT_ID_MEMORY", "SF_CLIENT_ID_POS",
           "SF_AF_A2A_CLIENT_ID",
           # D107: the customer map rides the runtime secret only. Its name is
           # not secret-shaped, so without this entry the os.environ scan put
           # it on the plain task definition as well (architecture sweep
           # 2026-11-11: live on a2alab-console:160).
           "A2ALAB_MEMORY_CUSTOMER_MAP",
           "AZURE_TENANT_ID", "AZURE_CLIENT_ID", "AZURE_CLIENT_SECRET",
           "ANTHROPIC_API_KEY", "OPENAI_API_KEY", "OPENAI_AGENTS_API_KEY",
           "A2ALAB_FANOUT_MCP_TOKEN"}


def is_secret(name):
    """An enumerated list only excludes the secrets someone remembered.

    The first run put SF_CLIENT_ID_OBS, SF_CLIENT_SECRET_OBS and
    A2ALAB_FANOUT_MCP_TOKEN on the task definition in the clear because the
    list predated them. Names are a reliable signal here, so treat any
    SECRET/TOKEN/KEY/PASSWORD variable as sensitive by default — EXCEPT the
    `*_ARN` pointers (A2ALAB_PG_SECRET_ARN, A2ALAB_RUNTIME_SECRET_ARN), which
    name a secret rather than being one and MUST stay in plain env or the
    container cannot find what to fetch.
    """
    if name in SECRETS:
        return True
    if name.endswith("_ARN"):
        return False
    return any(w in name for w in ("SECRET", "TOKEN", "KEY", "PASSWORD"))
# The task has its own identity and region; the laptop's must not ride along.
# AWS_DEFAULT_REGION especially: this machine exports a different region than
# .env sets, and boto3 prefers it — the container then looks for its secret in
# the wrong region and fails with AccessDenied, which reads as a policy bug.
AMBIENT = {"AWS_PROFILE", "AWS_REGION", "AWS_DEFAULT_REGION", "AWS_ACCESS_KEY_ID",
           "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN", "PATH", "HOME", "PWD"}

env = {k: os.environ[k] for k in sorted(referenced)
       if os.environ.get(k) and not is_secret(k) and k not in AMBIENT}
env["A2ALAB_RUNTIME_SECRET_ARN"] = os.environ["A2ALAB_RUNTIME_SECRET_ARN"]
env["AWS_REGION"] = os.environ["DEPLOY_REGION"]
env["A2ALAB_MEMORY_DATA_SPACE"] = os.environ["A2ALAB_MEMORY_DATA_SPACE"]
# Hosted console: no traces/ directory, no .a2alab. Aurora is the only source.
env["A2ALAB_TRACE_SINK"] = "postgres"
env["A2ALAB_OBS_STORE"] = "postgres"
# Presence of this is what makes the Harvest button asynchronous (D54). Unset
# on a laptop, where the sweep runs in-process because nothing times it out.
env["A2ALAB_HARVEST_FUNCTION"] = os.environ.get("A2ALAB_HARVEST_FUNCTION", "a2alab-obs-harvest")
# Aurora, set EXPLICITLY — the scan above cannot see these. observability/pg.py
# reads them as os.environ.get(SECRET_ARN_ENV), i.e. through a module constant,
# and the regex only matches a string literal inside the call. The first run
# shipped A2ALAB_PG_CLUSTER_ARN (it appears literally elsewhere) but not
# A2ALAB_PG_SECRET_ARN, so PgClient.configured() was False and /api/traces,
# /api/obs/*, /api/cost-brief and build-telemetry all returned empty with the
# console otherwise healthy. deploy_bridge.sh sets these the same explicit way.
#
# The WRITER secret, matching the bridge and for the same reason: with
# A2ALAB_TRACE_SINK=postgres, PostgresSink INSERTs through PgClient.from_env(),
# which reads A2ALAB_PG_SECRET_ARN. Handing it the lab_reader ARN would leave
# the console reading fine and failing every trace write.
# AWS -> GCP federation for the Agent Engine targets the Run buttons reach
# (deploy/console/gcp_federation.sh). Renamed from the CONSOLE-scoped names on
# the way in: the generic pair in .env would put the LAPTOP into federation
# mode, where there is no AWS role to present.
if os.environ.get("A2ALAB_CONSOLE_GCP_AUDIENCE"):
    env["A2ALAB_GCP_WORKLOAD_AUDIENCE"] = os.environ["A2ALAB_CONSOLE_GCP_AUDIENCE"]
    env["A2ALAB_GCP_IMPERSONATE_SA"] = os.environ["A2ALAB_CONSOLE_GCP_SA"]

# The MuleSoft Agent Fabric broker ingress (WS10 SP1), set EXPLICITLY — the same
# D48 blind spot. targets.yaml's `mule-broker-a2a` reads it as
# `${A2ALAB_MULE_BROKER_URL}`, which registry._expand_env resolves via a dynamic
# os.environ.get(group), NOT a string-literal subscript the scan above can see.
# A MISSING var expands to "" (registry.py), so without this the hosted console
# resolves the broker target to an empty endpoint and errors on the card fetch
# rather than reaching the gateway. It is a CloudHub ingress URL, not a secret,
# so it belongs in plain env.
if os.environ.get("A2ALAB_MULE_BROKER_URL"):
    env["A2ALAB_MULE_BROKER_URL"] = os.environ["A2ALAB_MULE_BROKER_URL"]

# The Managed Agents ids, set EXPLICITLY — the third instance of the D48 blind
# spot. managed_backend.py reads them as os.environ.get(AGENT_ID_ENV), through
# module constants, and the scan above only matches string literals. Locally
# they come from .a2alab/managed.json, a file no container has, so without
# these the Claude faces start healthy and answer every call with "Managed
# Agents backend is not provisioned".
for _var in ("CLAUDE_MANAGED_AGENT_ID", "CLAUDE_MANAGED_ENV_ID"):
    if os.environ.get(_var):
        env[_var] = os.environ[_var]

# Managed-Agent deployment state that lives ONLY in .a2alab/ — the D48 blind
# spot, one entry per console feature that drives a hosted agent:
#   - fan-out orchestrator (WS8): the supplier-disruption Run button; cma.py
#     reads the agent/environment ids (+ the MCP variant's system prompt +
#     mcp_url) from fanout_*_orchestrator.json.
#   - obs analyst (D23): the Observability "Analyze" button; app.py's
#     /api/obs/analysis/run reads the deployment_id + mcp_url from
#     obs_analyst.json.
# Without these the feature can't run hosted (Analyze reported "not provisioned"
# forever, fan-out 409'd). Every blob is ids + a prompt + an API Gateway URL,
# NOT secrets: each MCP bearer stays in the Anthropic vault named by vault_id
# (and A2ALAB_FANOUT_MCP_TOKEN is already in the secret), so they belong in
# plain env. The code reads each as a whole-JSON env override.
_state_dir = pathlib.Path(os.environ.get("A2ALAB_STATE_DIR", ".a2alab"))
for _env_name, _fname in (
    ("A2ALAB_FANOUT_ORCH_STATE", "fanout_orchestrator.json"),
    ("A2ALAB_FANOUT_MCP_ORCH_STATE", "fanout_mcp_orchestrator.json"),
    ("A2ALAB_OBS_ANALYST_STATE", "obs_analyst.json"),
    ("A2ALAB_COST_SENTINEL_STATE", "cost_sentinel.json"),
):
    _p = _state_dir / _fname
    if os.environ.get(_env_name):
        env[_env_name] = os.environ[_env_name]
    elif _p.exists():
        # Reserialize to a single compact line — the file is pretty-printed.
        env[_env_name] = json.dumps(json.loads(_p.read_text()))

_cluster = os.environ.get("A2ALAB_PG_CLUSTER_ARN")
_writer = os.environ.get("A2ALAB_PG_WRITER_SECRET_ARN")
if _cluster and _writer:
    env["A2ALAB_PG_CLUSTER_ARN"] = _cluster
    env["A2ALAB_PG_SECRET_ARN"] = _writer
if os.environ.get("A2ALAB_PG_DATABASE"):
    env["A2ALAB_PG_DATABASE"] = os.environ["A2ALAB_PG_DATABASE"]
print(json.dumps([{"name": k, "value": str(v)} for k, v in env.items()]))
PY
)

TASKDEF=$(python3 - "$ENV_JSON" <<PY
import json, sys
print(json.dumps({
    "family": "$NAME",
    "networkMode": "awsvpc",
    "requiresCompatibilities": ["FARGATE"],
    "cpu": "512", "memory": "1024",
    "runtimePlatform": {"cpuArchitecture": "ARM64", "operatingSystemFamily": "LINUX"},
    "executionRoleArn": "$EXEC_ARN",
    "taskRoleArn": "$TASK_ARN",
    "containerDefinitions": [{
        "name": "$NAME",
        "image": "$ECR:latest",
        "essential": True,
        "portMappings": [{"containerPort": $CONTAINER_PORT, "protocol": "tcp"}],
        "environment": json.loads(sys.argv[1]),
        "logConfiguration": {
            "logDriver": "awslogs",
            "options": {
                "awslogs-group": "/ecs/$NAME",
                "awslogs-region": "$REGION",
                "awslogs-stream-prefix": "ecs",
            },
        },
    }],
}))
PY
)
TD_ARN=$(aws ecs register-task-definition --region "$REGION" --cli-input-json "$TASKDEF" \
  --query 'taskDefinition.taskDefinitionArn' --output text)

NET="awsvpcConfiguration={subnets=[${SUBNETS}],securityGroups=[${TASK_SG}],assignPublicIp=ENABLED}"
if aws ecs describe-services --region "$REGION" --cluster "$CLUSTER" --services "$NAME" \
     --query 'services[0].status' --output text 2>/dev/null | grep -q ACTIVE; then
  aws ecs update-service --region "$REGION" --cluster "$CLUSTER" --service "$NAME" \
    --task-definition "$TD_ARN" --force-new-deployment >/dev/null
  echo "service updated"
else
  aws ecs create-service --region "$REGION" --cluster "$CLUSTER" --service-name "$NAME" \
    --task-definition "$TD_ARN" --desired-count 1 --launch-type FARGATE \
    --network-configuration "$NET" \
    --load-balancers "targetGroupArn=$TG_ARN,containerName=$NAME,containerPort=$CONTAINER_PORT" \
    >/dev/null
  echo "service created"
fi

cat <<EOF

console service deploying on cluster $CLUSTER.

Verify BEFORE touching DNS — the ALB's own hostname with a Host header, which
is exactly how the bridge cutover was checked:

  aws ecs wait services-stable --region $REGION --cluster $CLUSTER --services $NAME
  curl -s -o /dev/null -w '%{http_code}\\n' -H 'Host: $HOSTNAME_' http://$ALB_DNS/healthz

Expect 200. If it is 503 the target group has no healthy task — read the logs:
  aws logs tail /ecs/$NAME --since 10m --region $REGION

Only then point $HOSTNAME_ at the ALB in Cloudflare (proxied, Full strict):
  CNAME $HOSTNAME_ -> $ALB_DNS
Rollback is the same field back to the tunnel. The tunnel keeps running
throughout, so DNS alone decides which origin serves the hostname.
EOF
