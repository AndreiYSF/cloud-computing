using 'main.bicep'

param prefix = 'taskflow'
// location defaults to the resource group location (LOCATION in deploy.sh)
// Filled in by scripts/deploy.sh from `az ad signed-in-user show`
param deployerObjectId = ''
param deployerLogin = ''
