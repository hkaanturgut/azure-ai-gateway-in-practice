"""Configure the AI Gateway after `infra/main.bicep` is deployed.

    uv run tools/gateway.py            # everything (idempotent)
    uv run tools/gateway.py --show     # print aliases, policies and runtime URLs

What it does, in order:
  1. Imports both Foundry accounts as model providers (grants the gateway identity Foundry User).
  2. Alias `chat` -> gpt-mini primary (p0), gpt-mini secondary (p1)
  3. One runtime key per experiment run (solo, team-codex, team-copilot, codex-1/2/4/8). The key
     values go straight to Key Vault as `gw-key-<run>`; this script never prints them.
  4. Gateway-wide token and cost limits. The counter key is `identity`, so every run key has its
     own bucket: one run can't spend another run's budget.
  5. Application Insights telemetry exporter.

Uses the `az aigateway` CLI extension (1.0.0b36). Every call passes --subscription.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SUB = os.environ.get("AZURE_SUBSCRIPTION_ID", "fc4b39c5-adad-4de0-a91a-06dd08aa2e8f")
DEPLOYMENT = "agent-teams"
RUNS = ["solo", "team-codex", "team-copilot", "codex-1", "codex-2", "codex-4", "codex-8"]
TOKEN_LIMIT_PER_MIN = int(os.environ.get("TOKEN_LIMIT_PER_MIN", "400000"))
ACTIVE_REGION = os.environ.get("ACTIVE_REGION", "primary")  # which Foundry account serves `chat`
COST_LIMIT_PER_MONTH = float(os.environ.get("COST_LIMIT_PER_MONTH", "10"))


def az(*args: str, parse: bool = True, check: bool = True):
    cmd = ["az", *args, "--subscription", SUB, "--only-show-errors"]
    if parse:
        cmd += ["-o", "json"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if check and r.returncode != 0:
        sys.exit(f"az {' '.join(args[:3])} failed:\n{r.stderr.strip()}")
    if not parse:
        return r
    return json.loads(r.stdout) if r.stdout.strip() else None


def outputs() -> dict:
    d = az("deployment", "sub", "show", "-n", DEPLOYMENT, "--query", "properties.outputs")
    return {k: v["value"] for k, v in d.items()}


def step(msg: str) -> None:
    print(f"\n▶ {msg}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args()

    o = outputs()
    rg, gw, kv = o["resourceGroup"], o["gatewayName"], o["keyVaultName"]
    G = ["--gateway-name", gw, "-g", rg]
    primary = o["foundryPrimaryId"].rsplit("/", 1)[-1]
    secondary = o["foundrySecondaryId"].rsplit("/", 1)[-1]

    if a.show:
        show(G, gw, rg)
        return

    step("Import Foundry accounts as model providers")
    for rid in (o["foundryPrimaryId"], o["foundrySecondaryId"]):
        name = rid.rsplit("/", 1)[-1]
        res = az("aigateway", "model-provider", "create", *G, "--name", name,
                 "--foundry-resource-id", rid, "--import-models")
        print(f"  {name}: {res.get('summary')}  models={[m['name'] for m in res.get('models', [])]}")

    step("Aliases")
    az("aigateway", "model-alias", "set", *G, "--name", "chat", "--routing-name", "chat",
       "--backend-model", f"resource-id={secondary if ACTIVE_REGION == 'secondary' else primary}/models/gpt-mini", "priority=0", "weight=100")
    # One backend only: Codex/Copilot replay encrypted reasoning items that only the
    # Foundry account which produced them can decrypt. A failover mid-session returns
    # 400 invalid_encrypted_content (seen live 2026-12-20). Secondary stays imported.
    print(f"  chat -> gpt-mini ({ACTIVE_REGION} account only; the other one is imported, not routed)")

    step("Runtime keys -> Key Vault")
    for run in RUNS:
        exists = az("aigateway", "api-key", "show", *G, "--name", run, parse=False, check=False)
        if exists.returncode != 0:
            az("aigateway", "api-key", "create", *G, "--name", run, "--display-name", f"Agensh run {run}")
        secret = az("aigateway", "api-key", "list-secrets", *G, "--name", run)["primaryKey"]
        with tempfile.NamedTemporaryFile("w", delete=False) as f:
            os.chmod(f.name, 0o600)
            f.write(secret)
        try:
            az("keyvault", "secret", "set", "--vault-name", kv, "-n", f"gw-key-{run}",
               "--file", f.name, "--query", "id", parse=False)
        finally:
            os.unlink(f.name)
        del secret
        print(f"  {run}: key stored as {kv}/gw-key-{run}")

    step(f"Limits per key: {TOKEN_LIMIT_PER_MIN:,} tokens/min, ${COST_LIMIT_PER_MONTH}/month")
    az("aigateway", "policy", "set-token-limit", *G, "--token-limit", str(TOKEN_LIMIT_PER_MIN),
       "--token-period", "minute")
    az("aigateway", "policy", "set-cost-limit", *G, "--amount", str(COST_LIMIT_PER_MONTH), "--period", "month")

    step("Telemetry exporter -> Application Insights")
    have = az("aigateway", "telemetry-exporter", "list", *G) or []
    if not any(e.get("name") == "appinsights" for e in have):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            os.chmod(f.name, 0o600)
            json.dump({"connectionString": o["appInsightsConnectionString"]}, f)
        try:
            az("aigateway", "telemetry-exporter", "create", *G, "--kind", "ApplicationInsights",
               "--application-insights", f.name)
        finally:
            os.unlink(f.name)
    print("  appinsights ✓")

    show(G, gw, rg)


def show(G: list[str], gw: str, rg: str) -> None:
    host = az("aigateway", "show", "--name", gw, "-g", rg,
              "--query", "properties.frontend.defaultHostname")
    info = {
        "gateway": gw,
        "host": host,
        "openai_base_url": f"https://{host}/default/models/openai",
        "aliases": [
            {"name": x.get("name"), "routing": x.get("properties", {}).get("aliasName"),
             "endpoints": x.get("properties", {}).get("endpoints")}
            for x in (az("aigateway", "model-alias", "list", *G) or [])
        ],
        "policies": az("aigateway", "policy", "list", *G),
        "keys": [k.get("name") for k in (az("aigateway", "api-key", "list", *G) or [])],
    }
    out = ROOT / ".secrets" / "gateway.json"  # gitignored; contains no keys
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(info, indent=2))
    print(json.dumps(info, indent=2))


if __name__ == "__main__":
    t = time.time()
    main()
    print(f"\ndone in {time.time() - t:.0f}s")
