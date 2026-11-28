targetScope = 'resourceGroup'

@description('Region for all resources (subscription policy allows only a few EU regions)')
param location string = resourceGroup().location

@description('Name prefix for resources')
param prefix string = 'taskflow'

@description('Object id of the Entra user running the deployment')
param deployerObjectId string

@description('Login (UPN) of the Entra user running the deployment; becomes SQL admin')
param deployerLogin string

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

module network 'modules/network.bicep' = {
  name: 'network'
  params: {
    location: location
    prefix: prefix
  }
}

module sql 'modules/sql.bicep' = {
  name: 'sql'
  params: {
    location: location
    serverName: 'sql-${prefix}-${suffix}'
    adminObjectId: deployerObjectId
    adminLogin: deployerLogin
    vnetId: network.outputs.vnetId
    peSubnetId: network.outputs.peSubnetId
  }
}

output keyVaultName string = keyVault.outputs.name
output identityClientId string = identity.outputs.clientId
output sqlServerName string = sql.outputs.serverName
output sqlServerFqdn string = sql.outputs.serverFqdn
output sqlDatabaseName string = sql.outputs.databaseName
