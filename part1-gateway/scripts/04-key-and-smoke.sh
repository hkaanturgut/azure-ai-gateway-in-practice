#!/usr/bin/env bash
# Create a runtime API key (gateway-wide!) and send one chat request through the gateway.
# The key goes to .secrets/gateway.env (chmod 600, gitignored) and is never printed.
source "$(dirname "$0")/lib.sh"
MODEL="${1:-chat}"   # registration name from `az aigateway model list`

if ! az aigateway api-key show "${GW[@]}" --name "$KEY_NAME" -o none 2>/dev/null; then
  step "Create runtime key $KEY_NAME"
  az aigateway api-key create "${GW[@]}" --name "$KEY_NAME" --display-name "Blog demo app" -o none
fi

HOST=$(az aigateway show --name "$GATEWAY_NAME" -g "$RESOURCE_GROUP" "${SUB[@]}" \
  --query properties.frontend.defaultHostname -o tsv)
umask 077
{
  echo "AI_GATEWAY_BASE_URL=https://$HOST/default/models/openai/v1"
  printf 'AI_GATEWAY_API_KEY=%s\n' "$(az aigateway api-key list-secrets "${GW[@]}" --name "$KEY_NAME" --query primaryKey -o tsv)"
  echo "AI_GATEWAY_MODEL=$MODEL"
} > "$SECRETS/gateway.env"
echo "Wrote $SECRETS/gateway.env"

set -a; source "$SECRETS/gateway.env"; set +a
step "Smoke test: POST /chat/completions (a new key can take ~30 s to work)"
for attempt in 1 2 3 4 5 6; do
code=$(curl -sS -D "$EVIDENCE/smoke-headers.txt" -o "$EVIDENCE/smoke-body.json" -w '%{http_code}\n' \
  "$AI_GATEWAY_BASE_URL/chat/completions" \
  -H "Content-Type: application/json" -H "Authorization: Bearer $AI_GATEWAY_API_KEY" \
  -d "{\"model\":\"$MODEL\",\"messages\":[{\"role\":\"user\",\"content\":\"Give me three uses for an AI gateway in one line each.\"}]}")
echo "$code"; [ "$code" != 401 ] && break; sleep 10
done
jq '{model, usage, reply: .choices[0].message.content}' "$EVIDENCE/smoke-body.json"
# Strip anything credential-like from saved headers.
sed -i '' -E '/^(authorization|set-cookie|api-key)/Id' "$EVIDENCE/smoke-headers.txt"
