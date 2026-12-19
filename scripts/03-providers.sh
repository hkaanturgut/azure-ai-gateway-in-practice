#!/usr/bin/env bash
# Import both Foundry accounts as model providers. The CLI grants the gateway identity
# "Foundry User" on each account and registers its deployments.
source "$(dirname "$0")/lib.sh"
B="$SECRETS/backends.json"
[ -f "$B" ] || { echo "Run 01-backends.sh first." >&2; exit 1; }

for role in primary secondary; do
  name=$(jq -r ".${role}AccountName.value" "$B")
  id=$(jq -r ".${role}AccountId.value" "$B")
  step "Import $role backend $name"
  az aigateway model-provider create "${GW[@]}" --name "$name" --foundry-resource-id "$id" -o json \
    | tee "$SECRETS/provider-$role.json" | jq '{roleAssignmentId, summary: (.summary // .properties // "see file")}'
done

step "Imported models"
for role in primary secondary; do
  name=$(jq -r ".${role}AccountName.value" "$B")
  evidence "models-$role.txt" az aigateway model list "${GW[@]}" --model-provider "$name" -o table
done
echo "Role assignments can take a few minutes to apply before inference works."
