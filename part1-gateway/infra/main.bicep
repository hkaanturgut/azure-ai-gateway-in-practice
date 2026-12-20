// Two Foundry (AIServices) accounts in two regions, one chat deployment each.
// The gateway itself is created with `az aigateway` (scripts/02-gateway.sh) because the
// Microsoft.ApiManagement/aigateways resource type is new and the CLI is the documented path.
//
// Local (key) auth is disabled on both accounts: the only way in is Entra ID, so apps
// can't bypass the gateway with a Foundry key.

targetScope = 'resourceGroup'

@description('Short prefix for resource names.')
param prefix string = 'aigw'

@description('Primary backend region. Keep it next to the gateway.')
param primaryLocation string = 'eastus2'

@description('Secondary backend region, used for the failover demo.')
param secondaryLocation string = 'swedencentral'

@description('Model name, e.g. from `az cognitiveservices model list`.')
param modelName string

@description('Model version.')
param modelVersion string

@description('Deployment SKU.')
param deploymentSku string = 'GlobalStandard'

@description('Capacity in thousands of tokens per minute. Keep it small for the demo.')
param capacity int = 10

var backends = [
  { role: 'primary', location: primaryLocation }
  { role: 'secondary', location: secondaryLocation }
]

resource foundry 'Microsoft.CognitiveServices/accounts@2025-06-01' = [for b in backends: {
  name: '${prefix}-${b.role}-${take(uniqueString(resourceGroup().id, b.location), 6)}'
  location: b.location
  kind: 'AIServices'
  sku: { name: 'S0' }
  identity: { type: 'SystemAssigned' }
  properties: {
    customSubDomainName: '${prefix}-${b.role}-${take(uniqueString(resourceGroup().id, b.location), 6)}'
    disableLocalAuth: true
    publicNetworkAccess: 'Enabled'
    allowProjectManagement: true
  }
}]

@batchSize(1)
resource chat 'Microsoft.CognitiveServices/accounts/deployments@2025-06-01' = [for (b, i) in backends: {
  parent: foundry[i]
  name: 'chat'
  sku: { name: deploymentSku, capacity: capacity }
  properties: {
    model: { format: 'OpenAI', name: modelName, version: modelVersion }
  }
}]

output primaryAccountName string = foundry[0].name
output primaryAccountId string = foundry[0].id
output secondaryAccountName string = foundry[1].name
output secondaryAccountId string = foundry[1].id
