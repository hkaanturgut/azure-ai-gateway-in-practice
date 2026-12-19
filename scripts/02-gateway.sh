#!/usr/bin/env bash
# Create the standalone AI Gateway (Microsoft.ApiManagement/aigateways) with a system-assigned identity.
# Network mode can't be changed after creation; this demo uses public runtime access.
source "$(dirname "$0")/lib.sh"

if az aigateway show --name "$GATEWAY_NAME" -g "$RESOURCE_GROUP" "${SUB[@]}" -o none 2>/dev/null; then
  echo "Gateway exists."
else
  step "Create gateway $GATEWAY_NAME in $GATEWAY_LOCATION"
  time az aigateway create --name "$GATEWAY_NAME" -g "$RESOURCE_GROUP" "${SUB[@]}" \
    --location "$GATEWAY_LOCATION" --system-assigned true -o none
fi

step "Check type + provisioning state"
evidence gateway.json az aigateway show --name "$GATEWAY_NAME" -g "$RESOURCE_GROUP" "${SUB[@]}" \
  --query '{type:type,state:properties.provisioningState,sku:sku.name,location:location,host:properties.frontend.defaultHostname}' -o json
