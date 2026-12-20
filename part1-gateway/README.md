# Part 1: Azure AI Gateway, hands on

Standalone Azure AI Gateway in front of two keyless Foundry accounts (East US 2, Sweden Central).
Results: [findings.md](findings.md). Policies: [policies.md](policies.md). Video script: [video/script.md](video/script.md).

```sh
cd part1-gateway
cp .env.example .env          # subscription, resource group, gateway name, model
scripts/00-install-cli.sh     # aigateway CLI extension
scripts/01-backends.sh        # RG + 2 keyless Foundry accounts (what-if first)
scripts/02-gateway.sh         # the gateway
scripts/03-providers.sh       # import both accounts as model providers (--import-models)
scripts/04-key-and-smoke.sh   # runtime key + first request
uv run app/chat.py "hello through the gateway"
scripts/05-alias-and-policies.sh # alias, token + cost limits, App Insights
uv run app/load.py --n 40 --concurrency 8 --label spillover
scripts/99-cleanup.sh
```

Every call passes `--subscription` from `.env`; the scripts never change your CLI defaults.
The runtime key goes to `.secrets/gateway.env` (mode 600, gitignored) and is never printed.
A runtime key is gateway-wide, not scoped to one model: delete it when you're done.
