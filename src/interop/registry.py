"""Target registry: config/targets.yaml maps a target name to
{platform, protocol, endpoint, auth}. The bridge, shims, custom tools, and
the matrix harness all resolve targets here — adding a platform is one
directory under src/platforms/ plus one entry in targets.yaml."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

# Relative by default (the repo layout), overridable by env so code running
# somewhere without the repo — an Agent Engine container, a Lambda — can point
# at a bundled copy. Deployed agents that build clients by TARGET NAME need
# this; the ones that build clients straight from endpoint env vars do not.
DEFAULT_TARGETS_PATH = Path(os.environ.get("A2ALAB_TARGETS_PATH") or "config/targets.yaml")


@dataclass
class Target:
    name: str
    platform: str  # claude | agentforce | openai | ...
    protocol: str  # rest | mcp | a2a | agentforce-api
    endpoint: str | None = None
    auth: dict[str, Any] = field(default_factory=dict)
    status: str = "native"  # native | via-bridge | via-shim | blocked-beta
    options: dict[str, Any] = field(default_factory=dict)
    aliases: list[str] = field(default_factory=list)


_ENV_REF = re.compile(r"\$\{(\w+)\}")


def _expand_env(value: Any) -> Any:
    """Expand ${VAR} references in strings so targets.yaml can point at
    .env-provided endpoints and secrets without duplicating them. Unset vars
    expand to "" (falsy) — a literal "${A2ALAB_TOKEN}" leaking into an auth
    header would look configured while authenticating nothing."""
    if isinstance(value, str):
        return _ENV_REF.sub(lambda m: os.environ.get(m.group(1), ""), value)
    if isinstance(value, dict):
        return {k: _expand_env(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_expand_env(v) for v in value]
    return value


class Registry:
    def __init__(self, targets: dict[str, Target], modes: dict[str, dict[str, str]] | None = None):
        self.targets = targets
        self.modes = modes or {}
        # Renamed targets keep answering to their old names (aliases in
        # targets.yaml): platform-side callers pin target names in places
        # the lab can't hot-swap (the Agentforce twins' published scripts).
        self.aliases = {alias: t.name for t in targets.values() for alias in t.aliases}

    @classmethod
    def load(cls, path: str | Path = DEFAULT_TARGETS_PATH) -> "Registry":
        raw = yaml.safe_load(Path(path).read_text()) or {}
        targets = {}
        for name, spec in (raw.get("targets") or {}).items():
            spec = _expand_env(spec)
            targets[name] = Target(
                name=name,
                platform=spec["platform"],
                protocol=spec["protocol"],
                endpoint=spec.get("endpoint"),
                auth=spec.get("auth") or {},
                status=spec.get("status", "native"),
                options=spec.get("options") or {},
                aliases=spec.get("aliases") or [],
            )
        return cls(targets, modes=raw.get("modes") or {})

    def get(self, name: str) -> Target:
        name = self.aliases.get(name, name)
        if name not in self.targets:
            raise KeyError(f"unknown target '{name}' — known targets: {sorted(self.targets)}")
        return self.targets[name]

    @property
    def mode(self) -> str:
        return os.environ.get("A2ALAB_MODE", "local")

    def resolve_name(self, name: str) -> str:
        """Apply the active deployment mode's remap (A2ALAB_MODE, e.g.
        local -> hosted): the bridge, custom tools, and console scenario runs
        follow the remap so one env flip repoints every experiment at the
        hosted runtimes without touching Salesforce or scenario config.
        Unknown mode or unmapped target resolves to itself; aliases resolve
        to their canonical name first."""
        name = self.aliases.get(name, name)
        return self.modes.get(self.mode, {}).get(name, name)

    def client_for(self, name: str, *, exact: bool = False):
        """Instantiate the RemoteAgentClient for a target. Callers own the
        client's lifetime — hold one per target (they cache tokens, sessions,
        and connections), don't build one per request.

        The active A2ALAB_MODE remap applies unless exact=True — the matrix
        harness passes exact so every cell measures the target it names."""
        target = self.get(name if exact else self.resolve_name(name))
        kwargs: dict[str, Any] = {"auth": target.auth, "target_name": target.name}
        if target.options.get("timeout"):
            kwargs["timeout"] = float(target.options["timeout"])
        if target.protocol == "rest":
            from interop.clients.rest import RestClient

            return RestClient(target.endpoint, **kwargs)
        if target.protocol == "mcp":
            from interop.clients.mcp import McpClient

            return McpClient(target.endpoint, **kwargs)
        if target.protocol == "a2a":
            from interop.clients.a2a import A2AClient

            for opt in ("card_path", "transport", "protocol_version"):
                if target.options.get(opt):
                    kwargs[opt] = target.options[opt]
            return A2AClient(target.endpoint, **kwargs)
        if target.protocol == "agentforce-api":
            from platforms.agentforce.client import AgentforceClient

            return AgentforceClient.from_target(target)
        if target.protocol == "agentcore-http":
            from interop.clients.agentcore import AgentCoreClient

            return AgentCoreClient.from_target(target)
        if target.protocol == "foundry-api":
            from platforms.foundry.client import FoundryClient

            return FoundryClient.from_target(target)
        if target.protocol == "openai-agents-api":
            from platforms.openai.agents_api_client import AgentsApiClient

            return AgentsApiClient.from_target(target)
        raise ValueError(f"no client for protocol '{target.protocol}'")
