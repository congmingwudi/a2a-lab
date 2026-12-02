# Operations — running the lab once it is deployed

**What this file is for.** `plan/09-deployment-map.md` answers *what is deployed,
where, and why there*. This one answers *what do I do now* — the procedures that
come up while operating a lab that is already running. Each entry says what to
run, what to expect, and how to back out.

**The audience is the operator, six months later.** Every procedure here was
either performed or discovered on 2026-07-28, when the lab moved off the laptop
(WS13). Anything not yet performed says so.

- [Rotate the console personas' passwords](#rotate-the-console-personas-passwords)
- [Rotate the lab JWT keypair](#rotate-the-lab-jwt-keypair)
- [Rotate a platform credential](#rotate-a-platform-credential)
- [Deploy a code change vs a config change](#deploy-a-code-change-vs-a-config-change)
- [Move the brief watcher between hosts](#move-the-brief-watcher-between-hosts)
- [Keep the demo warm before a live run](#keep-the-demo-warm-before-a-live-run)
- [Sign off an insight, and keep the repo copy](#sign-off-an-insight-and-keep-the-repo-copy)
- [Iterate on the console without deploying](#iterate-on-the-console-without-deploying)
- [When the console looks broken](#when-the-console-looks-broken)
- [Why credentials are read at container start, not per request](#why-credentials-are-read-at-container-start-not-per-request)

---

## Rotate the console personas' passwords

Login is persona + that **role's** shared password (D36): `ryan` is the lab
owner (role `master of the universe`, password `A2ALAB_MASTER_PASSWORD`), `ana`
is an operator (`A2ALAB_OPERATOR_PASSWORD`), `vic` is a viewer
(`A2ALAB_VIEWER_PASSWORD`), per `config/users.yaml`. The owner role is distinct
from operator *only* so the operator password can be handed to colleagues
without also handing out the owner's login (D36) — same permissions, separate
credential.

```sh
# 1. change the values
#    A2ALAB_MASTER_PASSWORD= / A2ALAB_OPERATOR_PASSWORD= / A2ALAB_VIEWER_PASSWORD=   in .env

# 2. keep the credential store in step (D39)
uv run python scripts/env_sync.py push

# 3. push them to the running console
deploy/console/deploy_console.sh --skip-build
```

**Why step 3 is needed today**, and it is not the reason you would guess: the
passwords are not read from `a2alab/env/dev` at request time — they arrive in
the console's own scoped secret `a2alab/runtime/console`, and **that secret is
built by the deploy script**. `env_sync push` updates the whole-`.env` secret,
which the console never reads. See
[the last section](#why-credentials-are-read-at-container-start-not-per-request)
for why it is scoped that way, and what it would take to drop step 3.

`--skip-build` is correct here: this is a config change, and the secret block
runs regardless. Existing sessions **survive** — the JWT signing key is
untouched, so tokens issued before the rotation stay valid until they expire.

**Verify:**

```sh
set -a; source .env; set +a
curl -s -X POST "https://$CONSOLE_HOSTNAME/api/login" -H 'Content-Type: application/json' \
  -d "{\"username\":\"ryan\",\"password\":\"$A2ALAB_MASTER_PASSWORD\"}" | head -c 120
```

Expect a `token` and `user: {sub, name, role}`. A `401` with the *old* password
is the confirmation that matters.

---

## Rotate the lab JWT keypair

Different blast radius from a password: **every issued token dies immediately**,
because the key that signed them is gone. Do this only on suspected compromise.

```sh
rm .a2alab/lab_jwt_private.pem .a2alab/lab_jwt_public.pem
uv run python -c "import sys; sys.path.insert(0,'src'); from interop import identity; identity.ensure_keypair()"
deploy/console/deploy_console.sh --skip-build     # ships BOTH halves in the secret
```

The console **issues** tokens, so it holds the private half — unlike a seam that
only verifies. Both halves travel in `a2alab/runtime/console`, never on the task
definition. If the private key is missing the container generates its own and
the failure is invisible: login succeeds, then every request 401s with
`InvalidSignatureError` underneath (D53).

`.a2alab/lab_jwt_private.pem` is age-encrypted into the chezmoi dotfiles repo
(D45) — re-run the chezmoi sync after rotating, or the backup holds a key that
no longer opens anything.

---

## Rotate a platform credential

Anything in `.env` that a hosted seam uses — `ANTHROPIC_API_KEY`,
`SF_CLIENT_SECRET`, the Azure trio, `BRIDGE_TOKEN`, `A2ALAB_TOKEN`.

```sh
# .env, then:
uv run python scripts/env_sync.py push
# then re-run the deploy for each affected ECS seam (--skip-build is fine):
deploy/console/deploy_console.sh --skip-build
deploy/faces/deploy_faces.sh     --skip-build
deploy/briefs/deploy_briefs.sh
deploy/bridge/deploy_bridge.sh   --skip-build
```

**Which seams carry which credential is not obvious**, and getting it wrong
leaves one runtime on the old value. Check the credential list or mapping in
each deploy script and rerun only the affected carriers. The four ECS scripts
above carry `A2ALAB_TOKEN`, the shared Salesforce pair and
`ANTHROPIC_API_KEY`. Other carriers are:

| Carrier | Deploy entry point | Relevant credentials |
|---|---|---|
| Agentforce shim | `deploy/shim/deploy_shim.sh` | `A2ALAB_TOKEN`, Salesforce client pair (or shim-specific overrides) |
| Fan-out MCP | `deploy/fanout/deploy_fanout.sh` | Target auth, including the lab token and Salesforce pair |
| AgentCore runtimes | `deploy/agentcore/deploy.sh <claude\|openai\|strands>` | Model keys where used, Salesforce pair, `A2ALAB_TOKEN` mapped to `AF_SHIM_TOKEN` |
| Vertex AI Agent Engine | `deploy/adk/deploy_adk.py` | Salesforce pair and `A2ALAB_TOKEN` mapped to `AF_SHIM_TOKEN` |
| Heroku LangGraph | `deploy/heroku/deploy_langgraph.sh` | `ANTHROPIC_API_KEY`, `A2ALAB_TOKEN`, Salesforce pair |
| Obs harvest | `deploy/obs/deploy_harvest.sh` | Salesforce obs caller pair and other provider credentials in the harvest secret |

Rotate platform-held credentials too: the Foundry RemoteA2A connection stores
`x-lab-token` as a CustomKeys credential, provisioned by
`deploy/foundry/provision_foundry.py`. A Secrets Manager push alone does not
update Heroku config vars, Agent Engine env vars or the Foundry connection.

**A credential that is excluded from the task definition but not added to that
list is simply deleted.** That is how the hosted console ended up with no
persona passwords at all: the pattern rule correctly kept `*_PASSWORD` out of
the plain env, and nothing put it anywhere else (D53).

---

## Rotate the coding-agent telemetry key

The CloudWatch metrics API key behind WS9 build telemetry is an IAM
service-specific credential. The first one, minted 2026-07-26, carried a 90-day
expiry and died 2026-10-24. The CLI cannot set an expiry on a CloudWatch key
(`--credential-age-days` is Bedrock-only), and the replacement minted with
`scripts/rotate_cw_metrics_key.sh` on 2026-11-02 reports **no expiration** — so
the 90 days was a choice made when the first key was created (most likely the
console), not an AWS limit. Rotate on suspicion of exposure, or if a key is ever
minted with an expiry again.

```sh
scripts/rotate_cw_metrics_key.sh     # mint → Secrets Manager → verify → retire old
# then restart claude/codex from scripts/claude_otel.sh / scripts/codex_otel.sh, and after
# a few minutes of work:
uv run python scripts/obs_harvest.py coding     # 'ok', not 'blocked'
```

Nothing on the laptop changes — `scripts/otel_headers.sh` and
`scripts/codex_otel.sh` fetch the secret at launch. The script never prints the
key, and leaves the old key in place if the new one fails verification. A fresh
key is **not accepted immediately** — the first probe of the 2026-11-02 key got
403 and the same key passed a minute later — so the script retries for ~90s. If
it still fails, do NOT re-run it (IAM allows two keys per user per service, and
each run mints one): re-probe, then delete the old key by id.

**What an expired key looks like** — nothing errors. `otel_headers.sh` still
returns a header (the token is readable, just dead), CloudWatch answers each
export with `403 invalid API key` that no terminal shows, the harvest reports
`blocked: no claude_code.* … metrics`, and the cost sentinel (WS12/D44) says
*telemetry is stale, not quiet*. First check: `aws iam
list-service-specific-credentials --user-name "$A2ALAB_CW_METRICS_USER"`.

**Telemetry is not retroactive.** Metrics not accepted while the key was dead
are gone. Behavioural logs ride a *separate*, non-expiring logs key
(`scripts/setup_cw_logs_otlp.py`) and survive in the log group with no
retention limit, so a coding-logs harvest with a wider window
(`A2ALAB_CODING_LOGS_WINDOW_DAYS=30`) recovers those days.

The hosted expiry report flags the key at 30 days — but only because the harvest
Lambda carries `A2ALAB_CW_METRICS_USER` (`deploy/obs/deploy_harvest.sh`). Before
2026-11-02 it did not, and an unset user produced *no entry* rather than an
error, so the report read "0 expired" for nine days after the key died.

---

## Deploy a code change vs a config change

| Changed | Command | Why |
|---|---|---|
| `src/**`, `config/**`, a Dockerfile | full deploy, no flag | `COPY src ./src` and `COPY config ./config` bake these into the image |
| an env var, a rotated credential | `--skip-build` | the task definition, env and secret are rewritten either way |

`--skip-build` only skips the image. A code change deployed with it looks
deployed and runs yesterday's code — the env is right and the code reading it is
stale, which reads as a code bug. This cost three debugging rounds in one day
(a renamed env var, a new `targets.yaml`, a new `identity.PRIVATE_KEY_ENV`).

**When a fix does not take effect, check the image before re-reading the code:**

```sh
aws ecs describe-task-definition --region us-east-1 --task-definition a2alab-console \
  --query 'taskDefinition.containerDefinitions[0].image' --output text
# then confirm the code is actually in it:
docker run --rm <image> grep -c PRIVATE_KEY_ENV /app/src/interop/identity.py
```

---

## Move the brief watcher between hosts

The watcher services scheduled brief sessions that stall awaiting a host-side
Salesforce write. **Exactly one may run.** Two racing for the same session is
the one way to deliver a brief twice.

Before starting a watcher anywhere it has not run before:

```sh
# seed the hosted store from the local file, as a UNION (needs the WRITER role)
A2ALAB_PG_SECRET_ARN="$A2ALAB_PG_WRITER_SECRET_ARN" \
  uv run python -m briefs --push-state
```

**Skipping this costs real money.** The serviced-session set lives in
`lab.lab_state`, and a fresh store is empty — so the watcher re-services every
session still listed in recent deployment runs. On 2026-07-28 that was eight
days of them at ~10 minutes of web research each. Nothing was double-delivered
only because those tool calls had already been consumed (which is why the first
one reported `0 brief(s)`).

Stop the hosted watcher, or scale it to zero while working locally:

```sh
aws ecs update-service --region us-east-1 --cluster a2alab --service a2alab-briefs --desired-count 0
```

Nothing is lost while it is down — sessions idle awaiting the tool result and
are picked up on the next poll.

---

## Keep the demo warm before a live run

The hosted twins cold-start ~31–56s (`config/targets.yaml`), and a cold face
mid-demo blows the Path-A action budget — Agentforce returns 200 with an *empty*
delegated section, which looks like a bug on stage. So before an attended demo,
keep them warm:

```sh
uv run python scripts/demo_watch.py            # one warm pass over every warmup:true target
uv run python scripts/demo_watch.py --json     # machine-readable
uv run python scripts/demo_watch.py --targets claude-agentcore,openai-agentcore
```

One pass is one-shot. To hold the lab warm for the length of a demo, wrap it in a
**bounded, session-scoped loop** from inside a live Claude Code session:

```
/loop 8m uv run python scripts/demo_watch.py
```

`/loop` is a Claude Code session command — it re-runs the command every 8 minutes
**in the current session**, so it stops the moment you close the terminal. That is
exactly right for a pre-demo/attended watch and exactly **wrong** for standing
monitoring: an unattended, always-on watch is not this command's job. That job
belongs to a schedule, not a session — the cost sentinel (WS12/D44) is an Anthropic
Managed Agent on a cron-scheduled deployment that fires with no human present; the
obs analyst (D23) has the same shape but its deployment is created PAUSED, so it
runs only when someone presses Analyze or runs `scripts/obs_analysis.py run`. (The
EventBridge-fired Lambda in this area is the 6-hourly obs harvest, which feeds
both — see plan/09-deployment-map.md.) Use `/loop`
when you are *there*; use a schedule when you are not.

**What it actually does, and why it is a thin wrapper.** The console already knows
how to warm a target: `POST /api/warmup/{name}` composes the correct delegated
ping and records the duration to `warmups.jsonl` for the cross-platform cold-start
comparison. `demo_watch.py` only drives those existing endpoints — it discovers
the warmable set from `GET /api/warmup`, fires each, and checks `/healthz`. It
reimplements no warm-up logic, because a second copy would fork the very numbers
the console publishes. A failed warm-up exits non-zero, so a Stop-hook wired to
Slack turns each loop pass into a walk-away signal.

**Point it at the right console.** It defaults to `http://localhost:8200` (the
`run_console.sh` port); set `A2ALAB_CONSOLE_URL` to the hosted console to warm the
deployed twins. When the target console has `A2ALAB_TOKEN` set, `/api/warmup` is
gated — the script sends that token as `X-Lab-Token` (it loads `.env`, so a value
there is picked up; a `401` means the token it sent does not match the console's).

---

## Sign off an insight, and keep the repo copy

Sign-offs are stored in Aurora when hosted (`lab.lab_state`), because the file
they used to live in is a layer of the container image (D50).

```sh
# after approving in the console:
uv run python scripts/insight_reviews_sync.py pull    # store -> config/insight_reviews.yaml
git add config/insight_reviews.yaml && git commit
```

`push` migrates the other way (hand-edits, or sign-offs made before D50);
`diff` changes nothing and shows what differs.

---

## Iterate on the console without deploying

The console is the only component you change often, and since WS13 it is also
the only one worth running locally.

```sh
scripts/run_console.sh          # console alone -> http://localhost:8200
```

**It auto-reloads on Python changes.** `index.html` is read from disk on every
request, so HTML/CSS/JS edits appear on a browser refresh; `src/**.py` is
imported once, so without `--reload` an edited endpoint keeps serving the old
code and looks like the change did nothing. That asymmetry cost a debugging
round on a harvest 500 that was only a stale process. `CONSOLE_RELOAD=0`
disables it.

If a change still seems absent: **hard-refresh** (`Cmd+Shift+R`). The console
sends no cache headers on `/`, so a browser may reuse the page it has.

**Why the console alone is a complete environment.** `.env` carries
`A2ALAB_MODE=hosted`, so a locally-running console resolves every target to its
**hosted twin**: Run buttons reach the real Fargate faces and the real AgentCore
runtimes, Observability reads the real Aurora store, the Lab Guide answers from
the repo prose on disk. Nothing else needs to be running on the laptop, and
nothing you do locally touches the deployed console.

**`scripts/run_local.sh` is no longer the default.** It starts nineteen
processes — seventeen protocol faces (Claude, OpenAI, Strands, LangGraph and the Lab
Guide on all three protocols, plus the two Agentforce shims), the bridge and the
console — and adds the brief watcher when `.a2alab/brief.json` and `SF_*` are
present. Every one of the nineteen now has a hosted twin: the faces on Fargate or,
for LangGraph, Heroku (D77), and the bridge and console on ECS (`config/targets.yaml`
`modes.hosted`, plan/09-deployment-map.md L6). Reach for it when you are changing an **adapter** rather than
the console (`src/platforms/**`, `src/interop/servers/**`, the delegation guard)
and want to exercise it before deploying, because those are the faces' own code
and only that script runs them here.

**Publishing is a separate, deliberate step:**

| You changed | Command |
|---|---|
| `src/console/**` (incl. `index.html`), `config/**`, a Dockerfile | `deploy/console/deploy_console.sh` |
| only an env var or a credential | `deploy/console/deploy_console.sh --skip-build` |

`--skip-build` on a code change ships the **old image** — the env is right and
the code reading it is stale, which reads as a code bug. See the table above.

**Two local-vs-hosted differences worth knowing**, both deliberate:

- **The Harvest button fires the harvest Lambda everywhere, laptop included**
  (D54). The console defaults `A2ALAB_HARVEST_FUNCTION` to `a2alab-obs-harvest`,
  so a local console invokes the same hosted function asynchronously and the
  result lands in Aurora. The in-process sweep is reachable only by setting
  `A2ALAB_HARVEST_FUNCTION=""`, and it is not a working fallback: with `.env`'s
  reader Aurora secret every write fails as read-only, and there is no GCP key,
  so ADK fails. Use `uv run python scripts/obs_harvest.py` for a real local harvest.
- **Trace writes go to local `traces/` jsonl**, while reads merge local files
  *and* Aurora — so a locally-fired run appears immediately and hosted runs
  appear alongside it. A dev run does not pollute the hosted trace store.

---

## When the console looks broken

Work down this list — it is ordered by how often each was the answer.

1. **Is it the image?** See
   [above](#deploy-a-code-change-vs-a-config-change).
2. **Empty Observability section?** Postgres is the source of truth (D49). Check
   `A2ALAB_PG_SECRET_ARN` is on the task — the env derivation cannot see
   variables read through a module constant, so it has been missed twice.
3. **`/api/traces` empty but Aurora has rows?** The window is **6 hours**
   (`_REMOTE_WINDOW_S`). An idle overnight lab shows nothing. Not a fault.
4. **Login rejected, or every request 401 after a successful login?** The
   passwords or the JWT private key did not reach the container. Check the
   startup line: `[secret-env] console: loaded N keys from secret: …` and look
   for `A2ALAB_OPERATOR_PASSWORD` and `A2ALAB_JWT_PRIVATE_KEY` by name.
5. **Has the proxy block come back?** Until 2026-10-14 the corporate Zscaler denied
   the lab's domain as an uncategorized ("Miscellaneous or Unknown") site, which
   looked like a DNS timeout through the tunnel resolver. A recategorization fixed
   it (plan/19-zscaler-domain-unblock.md). If the console is unreachable only while
   the Zscaler client is connected, check the response's `Server` header:
   `cloudflare` means you are through; a Zscaler page or a reset means the category
   regressed, so re-file per plan/19. To test DNS or Cloudflare themselves, use the
   ALB `Host`-header route (plan/19 step 5).

```sh
aws logs tail /ecs/a2alab-console --since 10m --region us-east-1 | grep secret-env
```

---

## Why credentials are read at container start, not per request

**The obvious question:** every `.env` value is already in Secrets Manager
(`a2alab/env/dev`, D39). Why can the console not look a password up there at
login time, so rotating one is `env_sync push` and nothing else?

It could, and something like it is worth doing — but not against that secret,
and the redeploy is not caused by where the value is read.

**Scope is the reason for the per-seam secrets.** `a2alab/env/dev` holds the
whole `.env`: every platform credential, the GCP service-account key, the Aurora
master secret. `a2alab/runtime/console` holds the twelve-odd values the console
actually needs. Pointing the console at the whole-`.env` secret would make a
console compromise a compromise of every credential in the lab — the opposite of
what F1/D39 set out to do. (The console task role currently grants
`secretsmanager:GetSecretValue` on `a2alab/*`, which already includes
`env/dev` — a latent over-grant worth tightening to `a2alab/runtime/console`.)

**The redeploy is not about read timing.** It is there because the per-seam
secret is *built by the deploy script*, from a `keys = [...]` list that lives in
that script. `env_sync push` updates the whole-`.env` secret, which no container
reads. So even a per-request lookup against `a2alab/runtime/console` would still
need something to refresh that secret.

**What would actually remove the redeploy**, in the order that matters:

1. **A rotate script that rewrites the per-seam secrets from `.env`** — no
   image, no task definition, no service update. This is the real fix, and it is
   small. The obstacle is that the key lists live inside four shell scripts;
   they would move to one place both the deploy scripts and the rotate script
   read.
2. **A TTL re-read in `interop/secret_env.py`.** Today `load_secret_env()` runs
   once per process (`_loaded`) with `setdefault`, so a refreshed secret needs a
   restart. A short cache (say 300s) on the values that are checked per request
   would let a rotation take effect on its own.

With (1) alone, rotating becomes `env_sync push` + a rotate command + a service
restart. With (1) and (2), it becomes `env_sync push` + a rotate command. Both
are worth doing; neither was done on 2026-07-28, and the procedure at the top of
this file is the honest one until they are.
