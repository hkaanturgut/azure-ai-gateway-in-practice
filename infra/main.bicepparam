using 'main.bicep'

param prefix = 'agt'
param location = 'eastus2'
param secondaryLocation = 'swedencentral'
param ownerIp = readEnvironmentVariable('OWNER_IP')
param ownerObjectId = readEnvironmentVariable('OWNER_OBJECT_ID')
param adminSshPublicKey = readEnvironmentVariable('ADMIN_SSH_PUBLIC_KEY')
