@description('Name prefix for resources')
param prefix string

@description('Globally unique suffix')
param suffix string

@description('Key Vault where the ACS connection string is stored')
param keyVaultName string

resource emailService 'Microsoft.Communication/emailServices@2023-04-01' = {
  name: 'ecs-${prefix}-${suffix}'
  location: 'global'
  properties: {
    dataLocation: 'Europe'
  }
}

// Azure managed domain (xxxx.azurecomm.net): no DNS setup needed, enough for a demo
resource domain 'Microsoft.Communication/emailServices/domains@2023-04-01' = {
  parent: emailService
  name: 'AzureManagedDomain'
  location: 'global'
  properties: {
    domainManagement: 'AzureManaged'
    userEngagementTracking: 'Disabled'
  }
}

resource acs 'Microsoft.Communication/communicationServices@2023-04-01' = {
  name: 'acs-${prefix}-${suffix}'
  location: 'global'
  properties: {
    dataLocation: 'Europe'
    linkedDomains: [domain.id]
  }
}

resource vault 'Microsoft.KeyVault/vaults@2023-07-01' existing = {
  name: keyVaultName
}

// The connection string never leaves Azure: it goes straight into Key Vault
resource connectionSecret 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: vault
  name: 'acs-connection-string'
  properties: {
    value: acs.listKeys().primaryConnectionString
  }
}

output senderAddress string = 'DoNotReply@${domain.properties.mailFromSenderDomain}'
output connectionSecretName string = connectionSecret.name
