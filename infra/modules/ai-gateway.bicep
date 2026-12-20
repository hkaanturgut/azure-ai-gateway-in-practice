// Standalone Azure AI Gateway (GA 2026-11-17). No AVM module and no Bicep types yet (BCP081).
// Models, aliases, policies, keys and the telemetry exporter are configured by tools/gateway.py.
param name string
param location string
param tags object = {}

#disable-next-line BCP081
resource gw 'Microsoft.ApiManagement/aigateways@2026-11-01' = {
  name: name
  location: location
  tags: tags
  identity: { type: 'SystemAssigned' }
  properties: {}
}

output name string = gw.name
#disable-next-line BCP081
output principalId string = gw.identity.principalId
