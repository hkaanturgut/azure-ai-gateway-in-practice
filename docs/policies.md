# Limits, failover and telemetry

These steps use the AI Gateway portal (https://ai.gateway.azure.com). The CLI flags for aliases
and limits are filled in here once verified against `az aigateway --help` on a live gateway.
Record each step: the screenshots go in `docs/evidence/` and the video.

## 1. Alias with a priority pool (failover)

1. Gateway → **Models** → **Aliases** → new alias `chat`.
2. Add the primary provider's `chat` deployment at **priority 1** and the secondary's at **priority 2**.
3. Apps now call `model: "chat"` and never name a region.

`az` equivalent: `TODO(verify): az aigateway alias --help`

## 2. Token limit

1. Alias `chat` → **Limits** → token limit, per caller (per key), e.g. **2,000 tokens/minute**.
2. Run: `uv run app/load.py --n 40 --concurrency 8 --max-tokens 200 --label limit`
3. Expect 200s first, then **429** with `retry-after`. Note the exact header names in the evidence file.

## 3. Cost limit

1. Alias `chat` → **Limits** → cost limit, e.g. **$1 / month** per caller.
2. Screenshot the setting and, if it trips, the response body.

## 4. Failover

1. Remove the primary capacity: Foundry portal → primary account → deployment `chat` → set
   capacity to the minimum, or delete the deployment (recreate later with `01-backends.sh`).
2. Run: `uv run app/load.py --n 20 --label failover`
3. Expect all 200s, served from the secondary. Check the region header or the trace.

## 5. Telemetry

1. Gateway → **Monitoring** → OpenTelemetry export → Application Insights connection string.
2. Run any load, then in App Insights → **Logs**:

```kusto
dependencies
| where timestamp > ago(1h)
| extend caller = tostring(customDimensions["gen_ai.caller"]),
         tokens = toint(customDimensions["gen_ai.usage.total_tokens"])
| summarize requests = count(), tokens = sum(tokens) by caller, bin(timestamp, 5m)
```

`TODO(verify)`: attribute names come from the live trace; fix this query to match.

## 6. Two open questions to settle on the live gateway

| Question | Docs say | Result |
|---|---|---|
| Content safety policy available? | GA blog: yes. Migration doc: "isn't supported" | TODO |
| Semantic caching available? | Not mentioned | TODO |
