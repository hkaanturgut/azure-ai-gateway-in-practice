# Limits, failover and telemetry

All of this is in `scripts/05-alias-and-policies.sh`. The commands, for reference
(`G="--gateway-name <gw> -g <rg> --subscription <sub>"`):

## Alias with a priority pool

```sh
az aigateway model-alias set $G --name chat --routing-name chat \
  --backend-model resource-id=<primary-provider>/models/chat   priority=0 weight=100 \
  --backend-model resource-id=<secondary-provider>/models/chat priority=1 weight=100
```

Lower priority handles requests first; weight splits traffic within one priority (1–30 targets).
When the primary returns 429, the gateway sends the request to the next priority by itself.

## Token, cost, rate and IP policies (gateway-wide)

```sh
az aigateway policy set-token-limit $G --token-limit 2000 --token-period minute   # 429 when exceeded
az aigateway policy set-cost-limit  $G --amount 1 --period month                  # 403 when exceeded
az aigateway policy set-rate-limit  $G ...                                         # requests per period
az aigateway policy set-ip-filter   $G ...
az aigateway policy list $G
```

Counter key defaults to `identity` (each key / Entra principal gets its own bucket).
Per-model limits: `az aigateway model policy`.

## Reproduce the tests

```sh
uv run app/load.py --n 40 --concurrency 8 --label spillover            # failover across regions
TOKEN_LIMIT=150 scripts/05-alias-and-policies.sh                        # or set-token-limit directly
uv run app/load.py --n 8 --concurrency 1 --max-tokens 100 --label token-limit
```

## Telemetry

```sh
az aigateway telemetry-exporter create $G --kind ApplicationInsights --application-insights appi.json
```

Requests per caller and status (Log Analytics):

```kusto
AppRequests
| where Name has "chat/completions"
| extend caller = tostring(Properties["Subscription Name"])
| summarize requests=count(), ok=countif(ResultCode=="200"),
            throttled=countif(ResultCode=="429"), blocked=countif(ResultCode=="403") by caller
```

Which region served:

```kusto
AppDependencies
| where Name has "chat"
| summarize calls=count(), ok=countif(ResultCode=="200"), throttled=countif(ResultCode=="429") by backend=Target
```

See [findings.md](findings.md) for the measured results.
