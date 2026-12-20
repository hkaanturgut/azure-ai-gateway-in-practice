#!/usr/bin/env bash
# On the VM: write ~/.pbench-upstream-<run>.env (mode 600) from Key Vault with the VM's managed
# identity, then probe the gateway's /v1/responses route with that run's key. Never prints a key.
#   bash agensh/upstream-env.sh <run> <gateway-host> <key-vault> <identity-client-id>
set -euo pipefail
run="$1" host="$2" kv="$3" client_id="$4"
az login --identity --client-id "$client_id" -o none --only-show-errors
umask 077
f="$HOME/.pbench-upstream-$run.env"
{
  echo "LLM_UPSTREAM=https://$host/default/models/openai"
  printf 'LLM_UPSTREAM_TOKEN=%s\n' "$(az keyvault secret show --vault-name "$kv" -n "gw-key-$run" --query value -o tsv)"
} > "$f"
echo "wrote $f"
set -a; . "$f"; set +a
for attempt in 1 2 3 4 5 6; do
  code=$(curl -s -o /tmp/probe-$run.json -w '%{http_code}' "$LLM_UPSTREAM/v1/responses" \
    -H "Authorization: Bearer $LLM_UPSTREAM_TOKEN" -H "Content-Type: application/json" \
    -d '{"model":"chat","input":"Reply with exactly: gateway ok","max_output_tokens":20}')
  [ "$code" != 401 ] && break; sleep 10
done
echo "probe $run: HTTP $code"
jq -c '{model, status, text: (.output[]? | select(.type=="message") | .content[0].text), usage: .usage.total_tokens}' /tmp/probe-$run.json 2>/dev/null || head -c 300 /tmp/probe-$run.json
