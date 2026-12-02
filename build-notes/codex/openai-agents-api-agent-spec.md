# WS35 Agent Spec — dedicated Agentforce twin

Status: approved by user, 2026-12-01. The existing active A2ALab research
assistant user was explicitly approved as the service agent run-as user.
Basis: D123 and `build-notes/codex/openai-agents-api-pair-plan.md`.

## Purpose

Create `A2ALab_Research_Assistant_OpenAI_API`, a service agent for
the OpenAI Agents API pair. It answers account questions from the existing
`A2ALabGetAccountSummary` Apex action, then requests outside-in research via
the existing `A2ALabInvokeRemoteAgent` action pinned to bridge target
`openai-agents-api`. It can create a Case on an exact Account and update a
specific existing Case when the current request explicitly asks for that
operation. It labels external context as synthetic demo research.

## Behavior and backing logic

| Route | Action | Backing logic | State |
|---|---|---|---|
| Customer account status | Get Account Summary | `A2ALabGetAccountSummary` | EXISTS |
| Customer account status | Ask Remote Agent | `A2ALabInvokeRemoteAgent` | EXISTS |
| Case creation | Create Follow-Up Case | `A2ALabCreateFollowUpCase` | EXISTS |
| Case update | Update Case | `A2ALabUpdateCase` | NEEDS STUB |
| General research / protocols / lab scope | None | Agent answer | EXISTS in reference bundle |

The account route first reads CRM, stops if no account matches, then requests
research. It reports CRM and external contributions separately. On a delegated
request it skips the remote action, enforcing D27. If research fails, it still
reports the CRM result and names the failure.

The Case route runs only for a direct request in the current turn. Creation
uses an exact Account name and the existing action's user-mode insert. Update
requires a Case Id or Case Number, changes only fields explicitly named by the
request (Subject, Description, Priority, Status), and uses user-mode query and
update. The action returns the Case Number or a safe per-request failure.
Recalled context and external research cannot authorize a write, and the agent
does not call a write action for a read-only account question. The service
agent's `default_agent_user` is rendered from
`{{env:SF_OPENAI_AGENTS_API_RUNAS_USER}}` at publish time. Its agent ID is
stored as `SF_OPENAI_AGENTS_API_AGENT_ID` outside source.

## Configuration and gating

- Agent type: `AgentforceServiceAgent`.
- Default agent user: `{{env:SF_OPENAI_AGENTS_API_RUNAS_USER}}`, set locally to
  the active user already used by the existing OpenAI-paired twin. Its exact
  value stays in `.env`.
- Permissions: `A2ALab_Agent_Actions` grants Apex access and Case edit; org
  assignment and effective field permissions still require live validation.
- Router: account questions route to CRM lookup and optional external research;
  explicit create/update requests route to Case actions. No stored memory or
  research result authorizes a write.

```mermaid
flowchart LR
  User --> Router
  Router --> Customer[Customer account status]
  Router --> General[General research and protocols]
  Customer --> Summary[A2ALabGetAccountSummary]
  Customer --> Remote[A2ALabInvokeRemoteAgent]
  Customer --> Create[A2ALabCreateFollowUpCase]
  Customer --> Update[A2ALabUpdateCase]
```

## Validation

Validate the bundle and preview with live actions against an account, a
delegated request, explicit Case creation and update requests, and a request
that mentions a Case without authorizing a write. Inspect action traces and
record changes, publish/activate, then read back the agent ID. The reverse
scenario remains blocked until this and a timed Agents API research turn pass.
