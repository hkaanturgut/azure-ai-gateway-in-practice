// Let the VM identity read Log Analytics (gateway telemetry for the live dashboard).
param workspaceName string
param principalId string

resource law 'Microsoft.OperationalInsights/workspaces@2023-09-01' existing = {
  name: workspaceName
}

var logAnalyticsReader = '73c42c96-874c-492b-b04d-ab87d138a893'

resource ra 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: law
  name: guid(law.id, principalId, logAnalyticsReader)
  properties: {
    principalId: principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', logAnalyticsReader)
  }
}
