# Findings from the live run (2026-12-18, East US 2, CLI `aigateway` 1.0.0b36)

| # | What | Result | Evidence |
|---|---|---|---|
| 1 | `az aigateway create` | 1m25s. Type `Microsoft.ApiManagement/aigateways`, SKU **Standard**. Hostname is generated (`aigw-demo-<random>.eastus2-01.ai.gateway.azure.com`), not the gateway name | `evidence/gateway.json` |
| 2 | Two keyless Foundry accounts (`disableLocalAuth: true`) | ~13 min to provision, much slower than the gateway | |
| 3 | `model-provider create --foundry-resource-id` | Creates the provider but **imports nothing** and returns no role assignment. The Learn quickstart implies it imports. You need `--import-models` (or `model-provider import`) | `evidence/models-*.txt` |
| 4 | New runtime key | First request right after creation: **401** "Missing or invalid Entra ID token, or missing Data.All scope." Works a few seconds later | |
| 5 | Key headers | `Authorization: Bearer <key>` ✅, `api-key: <key>` ✅, `Ocp-Apim-Subscription-Key` ❌, `x-api-key` ❌ | |
| 6 | Useful response headers | `x-ms-region`, `x-ms-served-model`, `x-cost-per-month-consumed`, plus the backend's `x-ratelimit-*` passed through | `evidence/smoke-headers.txt` |
| 7 | Alias failover under load (40 req, 8 concurrent, backends at 10 req/min each) | 22 × 200 (**11 East US 2, 11 Sweden Central**), 11 × 429 from the backend (Sweden quota message passed through), 7 × 503 with `retry-after` once both were exhausted. No config change needed: the alias spills over on 429 by itself | `evidence/load-spillover.json` |
| 8 | Gateway token limit (150 tokens/min, per identity) | 5 × 200 (182 tokens, so it overshoots: the count lands after the response), then 3 × **429 in ~40 ms**: "Token limit is exceeded. Try again in 9 seconds." Never reaches the backend | `evidence/load-token-limit.json` |
| 9 | Gateway cost limit ($0.0003/month) | 2 × 200, then **403** "LLM cost quota is exceeded. Try again in 12 days, 22 hours…" (= next month, UTC). Header `x-cost-per-month-retry-after` in seconds | `evidence/cost-limit.txt` |
| 10 | Policy types in the CLI | Token limit, cost limit, request rate limit, IP filter. **No content safety, no semantic cache.** `content_filter_results` in responses come from Foundry, not the gateway | |
| 11 | Telemetry to App Insights | `AppRequests` per call with `Subscription Name` = key name (per-caller), `AppDependencies` per backend URL (which region served it). **No token metrics** in App Insights; token/cost per call is in the response headers | `evidence/kql-*.txt` |
| 12 | Cost of the whole run | Gateway free until 2027-01-01. Tokens: well under $0.01 | |
