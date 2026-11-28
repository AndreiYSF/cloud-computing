using 'main.bicep'

param location = 'swedencentral'
param prefix = 'taskflow'
// deployerObjectId is passed by scripts/deploy.sh (az ad signed-in-user show)
param deployerObjectId = ''
