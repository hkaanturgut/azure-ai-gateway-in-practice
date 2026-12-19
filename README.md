# Azure AI Gateway in practice

A hands-on build of the standalone **Azure AI Gateway** (`Microsoft.ApiManagement/aigateways`,
GA at Ignite on 2026-11-17): one endpoint and one key for your apps, with token limits, cost
limits, regional failover and per-caller telemetry in front of keyless Microsoft Foundry backends.

Companion repo for the blog post and 5-minute video at https://www.hkaanturgut.com/blog/.

> **Two products share the name.** "AI gateway in API Management" is a set of policies on the APIM
> gateway. "Azure AI Gateway" is a separate resource with its own portal (ai.gateway.azure.com) and
> CLI (`az aigateway`). This repo uses the standalone one. See [docs/apim-vs-ai-gateway.md](docs/apim-vs-ai-gateway.md).

## Architecture

```
  demo app (OpenAI SDK)          load.py
        │  Authorization: Bearer <gateway runtime key>
        ▼
 ┌──────────── Azure AI Gateway (East US 2) ─────────────┐
 │ alias "chat" ─► pool: primary (prio 1) ─► secondary (prio 2)
 │ limits: tokens/min · cost/month                       │
 │ system-assigned identity ── Foundry User role ──┐     │
 └──────────────┬────────────────────┬─────────────┼─────┘
                ▼                    ▼             │ OTLP
   Foundry (East US 2)    Foundry (Sweden Central) │
   disableLocalAuth       disableLocalAuth         ▼
   deployment "chat"      deployment "chat"   Application Insights
```

Backends have **local auth disabled**, so the only way to reach a model is Entra ID, and the only
identity holding a role is the gateway. Apps can't go around it.

## What it shows (measured 2026-12-18, see [docs/findings.md](docs/findings.md))

| # | Demo | Result |
|---|---|---|
| 1 | One endpoint, one key, stock OpenAI SDK | ✅ `model: "chat"`, no region or Foundry URL in the app |
| 2 | Regional failover | ✅ 40 requests: 11 served by East US 2, then 11 by Sweden Central when the primary hit its quota. No config change |
| 3 | Token limit | ✅ 429 in ~40 ms "Token limit is exceeded", never reaches the backend |
| 4 | Cost limit | ✅ 403 "LLM cost quota is exceeded. Try again in 12 days…" |
| 5 | Per-caller telemetry | ✅ App Insights requests per key and per backend region. ⚠️ No token metrics there; tokens and cost are in response headers |

## Run it

Prereqs: Azure CLI 2.75+, `jq`, [uv](https://docs.astral.sh/uv/), a subscription where you're
Contributor + User Access Administrator on the resource group.

```sh
cp .env.example .env          # fill in subscription, model name and version
scripts/00-install-cli.sh     # az aigateway extension
scripts/01-backends.sh        # RG + 2 keyless Foundry accounts (what-if first)
scripts/02-gateway.sh         # the gateway
scripts/03-providers.sh       # import both accounts as model providers
scripts/04-key-and-smoke.sh   # runtime key + first request
uv run app/chat.py "hello through the gateway"
scripts/05-alias-and-policies.sh # alias, token + cost limits, App Insights
uv run app/load.py --n 40 --concurrency 8 --label spillover
scripts/99-cleanup.sh
```

Every `az` call passes `--subscription` from `.env`; the scripts never change your az defaults.
The runtime key is written to `.secrets/gateway.env` (mode 600, gitignored) and never printed.
**A runtime key is gateway-wide**, not scoped to one model. Delete it when you're done.

## Cost

| Item | Price |
|---|---|
| AI Gateway | Free until **2027-01-01**. Then 10k requests/month free, then $500/gateway/month incl. 10M requests, $20 per extra 1M |
| Foundry tokens | Billed by the model as usual. The demo uses small capacity and `max_tokens` |

## Limits worth knowing (as of 2026-12-18)

- Routes: chat completions, responses, embeddings and `/v1/messages` only. Assistants, audio and images stay in APIM.
- No format translation (APIM's unified model API translates; AI Gateway doesn't).
- Gateway policies (CLI 1.0.0b36): token limit, cost limit, request rate, IP filter. No content safety or semantic cache; A2A not supported. Use APIM alongside it if you need them.
- Network mode is fixed at creation. Private endpoints / VNet integration are preview.
- Canada: Canada East only.
- Migrating from the APIM `AIGateway` SKU must be done by **2027-01-15**. Resource ID, hostname and key header change.

Sources are listed in [docs/sources.md](docs/sources.md).

## License

MIT
