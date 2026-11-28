using 'main.bicep'

param location = 'swedencentral'
param prefix = 'taskflow'
// Filled in by scripts/deploy.sh from `az ad signed-in-user show`
param deployerObjectId = ''
param deployerLogin = ''
