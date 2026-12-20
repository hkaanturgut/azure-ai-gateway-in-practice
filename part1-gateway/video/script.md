# Video: "Azure AI Gateway in 5 minutes" (target 4:50–5:10)

Everything is already deployed (rg-aigw-demo). Before recording:
`set -a; . .secrets/gateway.env; set +a` in the terminal, font 18pt+, and wait 60 s between
load runs so the backend quotas reset. The key is never on screen.

| Time | Screen | Say (roughly) |
|---|---|---|
| 0:00–0:25 | Face cam / title | "Every team wants GPT, Claude, Llama. That's N apps with N keys, and nobody knows who spent what. Microsoft just shipped a product for this: Azure AI Gateway, GA at Ignite, free until January 1st. I built it and pushed it until it said no." |
| 0:25–0:55 | README diagram | "One gateway, one endpoint, one key per app. Behind it, two Foundry accounts in two regions with key auth turned off, so the only identity that can call a model is the gateway's." |
| 0:55–1:15 | APIM vs AI Gateway table | "Two products share the name. AI gateway in API Management is policies on APIM. Azure AI Gateway is its own resource, portal and CLI. This is the new one." |
| 1:15–2:00 | `cat docs/evidence/gateway.json`, `scripts/03-providers.sh` output | "az aigateway create: 85 seconds. Then model-provider create. Gotcha number one: add --import-models, or you get an empty provider. With it, the gateway gets Foundry User and every deployment is registered." |
| 2:00–2:35 | `uv run app/chat.py` | "Stock OpenAI SDK. Base URL is the gateway, model is the alias 'chat'. No region in the app. Look at the headers: which region served it, and the cost so far this month." |
| 2:35–3:25 | `uv run app/load.py --n 40 --concurrency 8 --label spillover` | "Each backend allows 10 requests a minute. Forty at once: East US 2 takes eleven, then Sweden Central takes eleven. I didn't configure failover beyond the alias priorities. Then both are full: 429s and 503s with retry-after." |
| 3:25–4:00 | `az aigateway policy set-token-limit … 150`, wait 60 s, `load.py --n 8 --concurrency 1 --max-tokens 100` | "Token limit, 150 a minute per caller. Five go through, then 429 in 40 milliseconds. It never touches the model." |
| 4:00–4:20 | `cat docs/evidence/cost-limit.txt` | "Cost limit: a 403, not a 429, and try again in twelve days, because it's monthly. Your client needs to handle those two differently." |
| 4:20–4:40 | Log Analytics KQL (docs/policies.md) | "App Insights: requests per key and which region served them. Tokens aren't there yet; they're in the headers." |
| 4:40–5:00 | Limits slide | "No semantic cache, no content safety policy, no A2A yet, so keep APIM for those. On the APIM AI Gateway tier? Migrate before January 15th. Repo and blog linked below." |

Reset the token limit after recording: `az aigateway policy set-token-limit … --token-limit 2000`.

## Recording

QuickTime (File → New Screen Recording) or OBS at 1920×1080, then:

```sh
ffmpeg -i raw.mov -vf "scale=1920:-2" -c:v libx264 -crf 20 -preset slow -c:a aac -b:a 160k video/out/aigw-5min.mp4
```
