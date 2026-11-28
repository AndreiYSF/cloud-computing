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

module serviceBus 'modules/servicebus.bicep' = {
  name: 'servicebus'
  params: {
    location: location
    name: 'sb-${prefix}-${suffix}'
    appPrincipalId: identity.outputs.principalId
  }
}

module storage 'modules/storage.bicep' = {
  name: 'storage'
  params: {
    location: location
    name: 'st${prefix}${suffix}'
    appPrincipalId: identity.outputs.principalId
  }
}

module communication 'modules/communication.bicep' = {
  name: 'communication'
  params: {
    prefix: prefix
    suffix: suffix
    keyVaultName: keyVault.outputs.name
  }
}

module functionApp 'modules/function.bicep' = {
  name: 'function'
  params: {
    location: location
    prefix: prefix
    name: 'func-${prefix}-${suffix}'
    identityId: identity.outputs.id
    identityClientId: identity.outputs.clientId
    storageAccountName: storage.outputs.name
    storageBlobEndpoint: storage.outputs.blobEndpoint
    deploymentsContainer: storage.outputs.deploymentsContainer
    serviceBusNamespace: serviceBus.outputs.fullyQualifiedNamespace
    serviceBusQueue: serviceBus.outputs.queueName
    keyVaultName: keyVault.outputs.name
    acsSecretName: communication.outputs.connectionSecretName
    emailSender: communication.outputs.senderAddress
    appInsightsConnectionString: monitoring.outputs.appInsightsConnectionString
  }
}

module appService 'modules/appservice.bicep' = {
  name: 'appservice'
  params: {
    location: location
    prefix: prefix
    appName: 'app-${prefix}-${suffix}'
    identityId: identity.outputs.id
    identityClientId: identity.outputs.clientId
    appSubnetId: network.outputs.appSubnetId
    keyVaultName: keyVault.outputs.name
    sqlServerFqdn: sql.outputs.serverFqdn
    sqlDatabaseName: sql.outputs.databaseName
    appInsightsConnectionString: monitoring.outputs.appInsightsConnectionString
    extraAppSettings: {
      SERVICEBUS_NAMESPACE: serviceBus.outputs.fullyQualifiedNamespace
      SERVICEBUS_QUEUE: serviceBus.outputs.queueName
      STORAGE_ACCOUNT: storage.outputs.name
      STORAGE_CONTAINER: storage.outputs.attachmentsContainer
    }
  }
}

output keyVaultName string = keyVault.outputs.name
output identityClientId string = identity.outputs.clientId
output sqlServerName string = sql.outputs.serverName
output sqlServerFqdn string = sql.outputs.serverFqdn
output sqlDatabaseName string = sql.outputs.databaseName
output identityName string = identity.outputs.name
output webAppName string = appService.outputs.name
output webAppUrl string = appService.outputs.url
output identityPrincipalId string = identity.outputs.principalId
output functionAppName string = functionApp.outputs.name
output serviceBusNamespaceName string = serviceBus.outputs.namespaceName
