#!/usr/bin/env bash
# Remove everything this repo created. Billing for AI Gateway starts 2027-01-01.
source "$(dirname "$0")/lib.sh"
echo "This DELETES the key, both providers, the gateway and resource group $RESOURCE_GROUP."
read -r -p "Type the resource group name to confirm: " rg
[ "$rg" = "$RESOURCE_GROUP" ] || { echo "Aborted."; exit 1; }

az aigateway api-key delete "${GW[@]}" --name "$KEY_NAME" --yes 2>/dev/null || true
for f in "$SECRETS"/provider-*.json; do
  [ -f "$f" ] || continue
  ra=$(jq -r '.roleAssignmentId // empty' "$f")
  [ -n "$ra" ] && az role assignment delete --ids "$ra" "${SUB[@]}" || true
done
for role in primary secondary; do
  name=$(jq -r ".${role}AccountName.value" "$SECRETS/backends.json" 2>/dev/null || true)
  [ -n "$name" ] && az aigateway model-provider delete "${GW[@]}" --name "$name" --yes 2>/dev/null || true
done
az aigateway delete --name "$GATEWAY_NAME" -g "$RESOURCE_GROUP" "${SUB[@]}" --yes || true
az group delete -n "$RESOURCE_GROUP" "${SUB[@]}" --yes --no-wait
# Soft-deleted Foundry accounts keep their names for 48h; purge if you want to reuse them.
rm -f "$SECRETS"/gateway.env
echo "Deletion started."
