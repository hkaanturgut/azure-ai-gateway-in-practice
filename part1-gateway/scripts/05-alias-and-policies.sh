#!/usr/bin/env bash
# Alias "chat" over both regions (priority failover), gateway-wide token + cost limits,
# and an Application Insights telemetry exporter.
source "$(dirname "$0")/lib.sh"
B="$SECRETS/backends.json"
P=$(jq -r '.primaryAccountName.value' "$B")
S=$(jq -r '.secondaryAccountName.value' "$B")
TOKEN_LIMIT="${TOKEN_LIMIT:-2000}"     # tokens per minute per caller identity
COST_LIMIT="${COST_LIMIT:-1}"          # USD per month

step "Alias 'chat': $P (priority 0) → $S (priority 1)"
az aigateway model-alias set "${GW[@]}" --name chat --routing-name chat \
  --backend-model resource-id="$P/models/chat" priority=0 weight=100 \
  --backend-model resource-id="$S/models/chat" priority=1 weight=100 -o json > "$EVIDENCE/alias.json"
jq '{name, routing: .properties.aliasName, backends: .properties.backendModels}' "$EVIDENCE/alias.json"

step "Token limit: $TOKEN_LIMIT tokens/minute per caller"
az aigateway policy set-token-limit "${GW[@]}" --token-limit "$TOKEN_LIMIT" --token-period minute -o none

step "Cost limit: \$$COST_LIMIT per month"
az aigateway policy set-cost-limit "${GW[@]}" --amount "$COST_LIMIT" --period month -o none

evidence policies.json az aigateway policy list "${GW[@]}" -o json

step "Application Insights + telemetry exporter"
az deployment group create -g "$RESOURCE_GROUP" -n observability -f "$ROOT/infra/observability.bicep" \
  "${SUB[@]}" --query properties.outputs -o json > "$SECRETS/observability.json"
umask 077
jq '{connectionString: .connectionString.value}' "$SECRETS/observability.json" > "$SECRETS/appi.json"
if ! az aigateway telemetry-exporter show "${GW[@]}" --name appinsights -o none 2>/dev/null; then
  az aigateway telemetry-exporter create "${GW[@]}" --kind ApplicationInsights \
    --application-insights "$SECRETS/appi.json" -o none
fi
rm -f "$SECRETS/appi.json"
az aigateway telemetry-exporter list "${GW[@]}" -o table
