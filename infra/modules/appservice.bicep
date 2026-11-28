@description('Region for the resources')
param location string

@description('Name prefix for resources')
param prefix string

@description('Globally unique web app name')
param appName string

param identityId string
param identityClientId string
param appSubnetId string
param keyVaultName string
param sqlServerFqdn string
param sqlDatabaseName string
param appInsightsConnectionString string

@description('Extra app settings added by later modules (Service Bus, Storage, ...)')
param extraAppSettings object = {}

resource plan 'Microsoft.Web/serverfarms@2023-12-01' = {
  name: 'asp-${prefix}'
  location: location
  kind: 'linux'
  sku: {
    name: 'B1'
    tier: 'Basic'
  }
  properties: {
    reserved: true
  }
}

var baseSettings = {
  ENVIRONMENT: 'azure'
  SQL_SERVER: sqlServerFqdn
  SQL_DATABASE: sqlDatabaseName
  AZURE_CLIENT_ID: identityClientId
  JWT_SECRET: '@Microsoft.KeyVault(VaultName=${keyVaultName};SecretName=jwt-secret)'
  APP_BASE_URL: 'https://${appName}.azurewebsites.net'
  APPLICATIONINSIGHTS_CONNECTION_STRING: appInsightsConnectionString
  SCM_DO_BUILD_DURING_DEPLOYMENT: 'true'
}

resource app 'Microsoft.Web/sites@2023-12-01' = {
  name: appName
  location: location
  kind: 'app,linux'
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: { '${identityId}': {} }
  }
  properties: {
    serverFarmId: plan.id
    httpsOnly: true
    keyVaultReferenceIdentity: identityId
    virtualNetworkSubnetId: appSubnetId
    siteConfig: {
      linuxFxVersion: 'PYTHON|3.12'
      appCommandLine: 'bash startup.sh'
      // All outbound traffic goes through the VNet, so SQL resolves to its private IP
      vnetRouteAllEnabled: true
      alwaysOn: true
      ftpsState: 'Disabled'
      minTlsVersion: '1.2'
      http20Enabled: true
      appSettings: [for setting in items(union(baseSettings, extraAppSettings)): {
        name: setting.key
        value: setting.value
      }]
    }
  }
}

output name string = app.name
output url string = 'https://${app.properties.defaultHostName}'
