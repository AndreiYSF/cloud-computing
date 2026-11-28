targetScope = 'resourceGroup'

@description('Region for all resources (subscription policy allows only a few EU regions)')
param location string = resourceGroup().location

@description('Name prefix for resources')
param prefix string = 'taskflow'

@description('Object id of the Entra user running the deployment')
param deployerObjectId string

// Short suffix for globally unique names, stable for the same resource group
var suffix = take(uniqueString(resourceGroup().id), 6)

module monitoring 'modules/monitoring.bicep' = {
  name: 'monitoring'
  params: {
    location: location
    prefix: prefix
  }
}

module identity 'modules/identity.bicep' = {
  name: 'identity'
  params: {
    location: location
    prefix: prefix
  }
}

module keyVault 'modules/keyvault.bicep' = {
  name: 'keyvault'
  params: {
    location: location
    name: 'kv-${prefix}-${suffix}'
    appPrincipalId: identity.outputs.principalId
    deployerObjectId: deployerObjectId
  }
}

output keyVaultName string = keyVault.outputs.name
output identityClientId string = identity.outputs.clientId
