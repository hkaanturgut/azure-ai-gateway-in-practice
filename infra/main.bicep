// Agent teams on Azure: Foundry models behind Azure AI Gateway, Agensh on a Linux VM.
// Azure Verified Modules (AVM) for everything that has one. The AI Gateway has no AVM module and
// no published Bicep types yet, so it is a plain resource (BCP081 warning is expected).
targetScope = 'subscription'

@description('Short name used in every resource name.')
param prefix string = 'agt'

@description('Region for the resource group, gateway, VM and primary Foundry account.')
param location string = 'eastus2'

@description('Region for the secondary Foundry account (failover).')
param secondaryLocation string = 'swedencentral'

@description('Your public IP, the only source allowed to SSH to the VM.')
param ownerIp string

@description('Your Entra object ID: VM admin login, Key Vault secrets officer.')
param ownerObjectId string

@description('SSH public key for the break-glass local admin. Normal login is Entra ID.')
param adminSshPublicKey string

@description('Region for the VM and its network. East US 2 and v5/v6 sizes were capacity-restricted for this subscription (2026-12-20); v7 sizes are open.')
param vmLocation string = 'canadacentral'

param vmSize string = 'Standard_D16as_v7'
param openAiModel object = { name: 'gpt-5.4-mini', version: '2026-03-17', capacityPrimary: 780, capacitySecondary: 100 }

var rgName = 'rg-${prefix}-agent-teams'
var suffix = take(uniqueString(subscription().id, rgName), 5)
var tags = { project: 'agent-teams', repo: 'hkaanturgut/azure-ai-gateway-in-practice' }

resource rg 'Microsoft.Resources/resourceGroups@2024-03-01' = {
  name: rgName
  location: location
  tags: tags
}

// ---------- Identity + secrets ----------

module vmIdentity 'br/public:avm/res/managed-identity/user-assigned-identity:0.6.0' = {
  scope: rg
  name: 'vm-identity'
  params: { name: 'id-${prefix}-vm-${vmLocation}', location: vmLocation, tags: tags }
}

module kv 'br/public:avm/res/key-vault/vault:0.15.0' = {
  scope: rg
  name: 'key-vault'
  params: {
    name: 'kv-${prefix}-${suffix}'
    location: location
    tags: tags
    enableRbacAuthorization: true
    enablePurgeProtection: false // demo vault: allow a clean teardown
    softDeleteRetentionInDays: 7
    publicNetworkAccess: 'Enabled'
    roleAssignments: [
      { principalId: ownerObjectId, principalType: 'User', roleDefinitionIdOrName: 'Key Vault Secrets Officer' }
      { principalId: vmIdentity.outputs.principalId, principalType: 'ServicePrincipal', roleDefinitionIdOrName: 'Key Vault Secrets User' }
    ]
  }
}

// ---------- Observability ----------

module law 'br/public:avm/res/operational-insights/workspace:0.16.2' = {
  scope: rg
  name: 'log-analytics'
  params: { name: 'log-${prefix}', location: location, tags: tags, dataRetention: 30, dailyQuotaGb: '2' }
}

module appi 'br/public:avm/res/insights/component:0.8.0' = {
  scope: rg
  name: 'app-insights'
  params: { name: 'appi-${prefix}', location: location, tags: tags, workspaceResourceId: law.outputs.resourceId }
}

// ---------- Foundry (keyless) ----------

module foundryPrimary 'br/public:avm/res/cognitive-services/account:0.19.3' = {
  scope: rg
  name: 'foundry-primary'
  params: {
    name: 'ais-${prefix}-primary-${suffix}'
    kind: 'AIServices'
    location: location
    tags: tags
    customSubDomainName: 'ais-${prefix}-primary-${suffix}'
    disableLocalAuth: true
    publicNetworkAccess: 'Enabled'
    managedIdentities: { systemAssigned: true }
    diagnosticSettings: [ { workspaceResourceId: law.outputs.resourceId } ]
    deployments: [
      {
        name: 'gpt-mini'
        model: { format: 'OpenAI', name: openAiModel.name, version: openAiModel.version }
        sku: { name: 'GlobalStandard', capacity: openAiModel.capacityPrimary }
      }
    ]
  }
}

module foundrySecondary 'br/public:avm/res/cognitive-services/account:0.19.3' = {
  scope: rg
  name: 'foundry-secondary'
  params: {
    name: 'ais-${prefix}-secondary-${suffix}'
    kind: 'AIServices'
    location: secondaryLocation
    tags: tags
    customSubDomainName: 'ais-${prefix}-secondary-${suffix}'
    disableLocalAuth: true
    publicNetworkAccess: 'Enabled'
    managedIdentities: { systemAssigned: true }
    deployments: [
      {
        name: 'gpt-mini'
        model: { format: 'OpenAI', name: openAiModel.name, version: openAiModel.version }
        sku: { name: 'GlobalStandard', capacity: openAiModel.capacitySecondary }
      }
    ]
  }
}

// ---------- AI Gateway (no AVM module yet) ----------

module gateway 'modules/ai-gateway.bicep' = {
  scope: rg
  name: 'ai-gateway'
  params: { name: 'aigw-${prefix}-${suffix}', location: location, tags: tags }
}

// ---------- Network + VM ----------

module nsg 'br/public:avm/res/network/network-security-group:0.5.4' = {
  scope: rg
  name: 'nsg-agents'
  params: {
    name: 'nsg-${prefix}-agents-${vmLocation}'
    location: vmLocation
    tags: tags
    securityRules: [
      {
        name: 'allow-ssh-owner'
        properties: {
          priority: 100
          direction: 'Inbound'
          access: 'Allow'
          protocol: 'Tcp'
          sourceAddressPrefix: '${ownerIp}/32'
          sourcePortRange: '*'
          destinationAddressPrefix: '*'
          destinationPortRange: '22'
        }
      }
    ]
  }
}

module vnet 'br/public:avm/res/network/virtual-network:0.11.0' = {
  scope: rg
  name: 'vnet'
  params: {
    name: 'vnet-${prefix}-${vmLocation}'
    location: vmLocation
    tags: tags
    addressPrefixes: [ '10.40.0.0/16' ]
    subnets: [
      { name: 'snet-agents', addressPrefix: '10.40.1.0/24', networkSecurityGroupResourceId: nsg.outputs.resourceId }
    ]
  }
}

// Free Developer SKU: break-glass SSH from the portal (no subnet, no public IP of its own).
module bastion 'br/public:avm/res/network/bastion-host:0.8.2' = {
  scope: rg
  name: 'bastion'
  params: {
    name: 'bas-${prefix}-${vmLocation}'
    location: vmLocation
    tags: tags
    skuName: 'Developer'
    virtualNetworkResourceId: vnet.outputs.resourceId
  }
}

module vm 'br/public:avm/res/compute/virtual-machine:0.23.0' = {
  scope: rg
  name: 'vm-agents'
  params: {
    name: 'vm-${prefix}-agents'
    location: vmLocation
    tags: tags
    availabilityZone: -1
    vmSize: vmSize
    osType: 'Linux'
    imageReference: { publisher: 'Canonical', offer: 'ubuntu-24_04-lts', sku: 'server', version: 'latest' }
    osDisk: { diskSizeGB: 256, managedDisk: { storageAccountType: 'Premium_LRS' }, caching: 'ReadWrite' }
    adminUsername: 'azureuser'
    disablePasswordAuthentication: true
    publicKeys: [ { path: '/home/azureuser/.ssh/authorized_keys', keyData: adminSshPublicKey } ]
    customData: loadTextContent('cloud-init.yaml')
    managedIdentities: { systemAssigned: true, userAssignedResourceIds: [ vmIdentity.outputs.resourceId ] }
    extensionAadJoinConfig: { enabled: true }
    roleAssignments: [
      { principalId: ownerObjectId, principalType: 'User', roleDefinitionIdOrName: 'Virtual Machine Administrator Login' }
    ]
    nicConfigurations: [
      {
        nicSuffix: '-nic'
        ipConfigurations: [
          {
            name: 'ipconfig1'
            subnetResourceId: vnet.outputs.subnetResourceIds[0]
            pipConfiguration: { publicIpNameSuffix: '-pip' }
          }
        ]
      }
    ]
  }
}

output resourceGroup string = rg.name
output gatewayName string = gateway.outputs.name
output gatewayPrincipalId string = gateway.outputs.principalId
output foundryPrimaryId string = foundryPrimary.outputs.resourceId
output foundrySecondaryId string = foundrySecondary.outputs.resourceId
output keyVaultName string = kv.outputs.name
output appInsightsConnectionString string = appi.outputs.connectionString
output vmName string = vm.outputs.name
output vmIdentityClientId string = vmIdentity.outputs.clientId

// Dashboard: VM identity reads gateway telemetry
module lawReader 'modules/law-reader.bicep' = {
  scope: rg
  name: 'law-reader'
  params: { workspaceName: law.outputs.name, principalId: vmIdentity.outputs.principalId }
}
