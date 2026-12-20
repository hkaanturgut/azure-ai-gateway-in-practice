#!/usr/bin/env bash
# Resource group + two Foundry backends (primary and secondary region), keyless.
source "$(dirname "$0")/lib.sh"
: "${MODEL_NAME:?set in .env}"; : "${MODEL_VERSION:?set in .env}"

step "Register Microsoft.ApiManagement and Microsoft.CognitiveServices"
az provider register -n Microsoft.ApiManagement --wait "${SUB[@]}"
az provider register -n Microsoft.CognitiveServices --wait "${SUB[@]}"

step "Resource group $RESOURCE_GROUP"
az group create -n "$RESOURCE_GROUP" -l "$GATEWAY_LOCATION" "${SUB[@]}" -o none

PARAMS=(primaryLocation="$PRIMARY_LOCATION" secondaryLocation="$SECONDARY_LOCATION"
        modelName="$MODEL_NAME" modelVersion="$MODEL_VERSION")

step "What-if (read the diff)"
az deployment group what-if -g "$RESOURCE_GROUP" -f "$ROOT/infra/main.bicep" -p "${PARAMS[@]}" "${SUB[@]}"
read -r -p "Deploy? [y/N] " ok; [ "$ok" = "y" ] || exit 0

step "Deploy"
az deployment group create -g "$RESOURCE_GROUP" -n backends -f "$ROOT/infra/main.bicep" \
  -p "${PARAMS[@]}" "${SUB[@]}" --query properties.outputs -o json > "$SECRETS/backends.json"
cat "$SECRETS/backends.json"
