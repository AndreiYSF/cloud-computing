@description('Region for the resources')
param location string

@description('Name prefix for resources')
param prefix string

// Shared identity for the App Service and the Function App
resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: 'id-${prefix}'
  location: location
}

output id string = identity.id
output name string = identity.name
output clientId string = identity.properties.clientId
output principalId string = identity.properties.principalId
