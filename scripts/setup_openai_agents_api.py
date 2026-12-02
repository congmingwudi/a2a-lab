"""Inspect or apply the D123 saved Agents API agent definition.

Default is a local dry run. `--apply` requires the dedicated write key and
creates/updates the saved agent; it never prints credentials.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

import yaml
from dotenv import load_dotenv


def definition(path: Path) -> tuple[dict, str]:
    spec = yaml.safe_load(path.read_text())
    payload = {key: spec[key] for key in ("name", "model", "instructions", "tools")}
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    return payload, digest


def main() -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--config", type=Path, default=Path("config/openai_agents_api.yaml"))
    args = parser.parse_args()
    payload, digest = definition(args.config)
    print(f"model={payload['model']} config_hash={digest}")
    if not args.apply:
        print("dry run: no API call; use --apply to create or update")
        return 0
    if not os.getenv("OPENAI_AGENTS_API_KEY"):
        print("OPENAI_AGENTS_API_KEY is required", file=sys.stderr)
        return 2
    from openai import OpenAI

    client = OpenAI(api_key=os.environ["OPENAI_AGENTS_API_KEY"], max_retries=0)
    existing_id = os.getenv("OPENAI_AGENTS_API_AGENT_ID")
    api_payload = {**payload, "metadata": {"a2alab_config_hash": digest}}
    if existing_id:
        existing = client.beta.agents.retrieve(existing_id)
        if (existing.metadata or {}).get("a2alab_config_hash") == digest:
            print(f"unchanged agent_id={existing_id}")
            return 0
        agent = client.beta.agents.update(existing_id, **api_payload)
    else:
        agent = client.beta.agents.create(**api_payload)
    readback = client.beta.agents.retrieve(agent.id)
    if readback.model != payload["model"]:
        raise RuntimeError("saved agent model differs from requested model")
    if (readback.metadata or {}).get("a2alab_config_hash") != digest:
        raise RuntimeError("saved agent configuration hash was not retained")
    print(f"agent_id={agent.id} config_hash={digest}")
    print("Set OPENAI_AGENTS_API_AGENT_ID and OPENAI_AGENTS_API_CONFIG_HASH in the runtime secret")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
