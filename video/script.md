# Video: "Azure AI Gateway in 5 minutes" (target 4:50–5:10)

Setup before recording: gateway, both providers, key and alias already created (creation takes
minutes; show it pre-recorded or sped up). Terminal font 18pt+. Key never on screen: run
`04-key-and-smoke.sh`, which writes it to `.secrets/` without printing.

| Time | Screen | Say (roughly) |
|---|---|---|
| 0:00–0:25 | Face cam / title card | "Every team in your company wants GPT, Claude, Llama. That's N apps with N keys and nobody knows who spent what. Microsoft just shipped a product for this: Azure AI Gateway. It went GA at Ignite in November, and it's free until January 1st. Let's build it." |
| 0:25–0:55 | README architecture diagram | "One gateway, one endpoint, one key per app. Behind it, two Foundry accounts in two regions with key auth turned off, so the only identity that can call a model is the gateway's." |
| 0:55–1:20 | Slide: APIM vs AI Gateway table | "Careful: two products share the name. AI gateway in API Management is policies on APIM. Azure AI Gateway is its own resource, own portal, own CLI. That's the one we're using." |
| 1:20–2:10 | Terminal: `02-gateway.sh` output, `03-providers.sh` | "az aigateway create, system identity on. Then model-provider create points it at a Foundry account. The CLI grants Foundry User to the gateway and imports every deployment. Same for the second region." |
| 2:10–2:45 | Terminal: `04-key-and-smoke.sh`, then `app/chat.py` | "A runtime key, and here's the important part: it's gateway-wide, so treat it like a root key. Now the app: stock OpenAI SDK, base URL is the gateway, model is the alias 'chat'. No region, no Foundry endpoint in the app." |
| 2:45–3:40 | Portal: alias pool + token limit; terminal: `load.py --label limit` | "In the portal I make the alias a pool: primary first, Sweden second. Then a token limit, two thousand a minute per key. Fire forty requests... 200s, then 429s with retry-after. That's your noisy-neighbour problem solved." |
| 3:40–4:15 | Foundry: drop primary; terminal: `load.py --label failover` | "Now I take the primary away. Same app, same alias: all 200s, served from Sweden. The app never knew." |
| 4:15–4:40 | App Insights query | "OpenTelemetry out of the box: caller, model, tokens. Here's tokens per app per five minutes, which is your chargeback report." |
| 4:40–5:00 | Slide: limits + dates | "What it doesn't do yet: semantic caching, A2A, audio and images. Keep APIM for those. If you're on the APIM AI Gateway SKU, migrate before January 15th. Code's in the repo, link below." |

## Shots to capture during the live run (also used in the blog)

- [ ] `az aigateway show` output (type + Succeeded)
- [ ] `az aigateway model list` for both providers
- [ ] first chat reply in terminal
- [ ] portal: alias pool
- [ ] portal: token limit + cost limit
- [ ] load.py summary showing 429s
- [ ] load.py failover summary
- [ ] App Insights query result
- [ ] Foundry account: Keys disabled

## Recording

QuickTime (File → New Screen Recording) or OBS at 1920×1080. Then trim/join:

```sh
ffmpeg -i raw.mov -vf "scale=1920:-2" -c:v libx264 -crf 20 -preset slow -c:a aac -b:a 160k video/out/aigw-5min.mp4
```
