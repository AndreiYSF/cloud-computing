#!/usr/bin/env bash
# Deploys the whole TaskFlow environment into one resource group.
# Usage: ./scripts/deploy.sh   (requires: az login, sqlcmd, python3, node/npm)
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
RG="${RG:-rg-taskflow-dev}"
LOCATION="${LOCATION:-austriaeast}"
BUILD_DIR="$(mktemp -d)"
trap 'rm -rf "$BUILD_DIR"' EXIT

log() { printf '\n==> %s\n' "$*"; }

retry() {
  # retry <attempts> <delay seconds> <command...>
  local attempts=$1 delay=$2 i
  shift 2
  for i in $(seq 1 "$attempts"); do
    if "$@"; then return 0; fi
    [ "$i" -lt "$attempts" ] && sleep "$delay"
  done
  return 1
}

log "Checking Azure login"
az account show --query "{subscription:name, user:user.name}" -o table
DEPLOYER_ID="$(az ad signed-in-user show --query id -o tsv)"
DEPLOYER_LOGIN="$(az ad signed-in-user show --query userPrincipalName -o tsv)"

log "Registering resource providers (no-op if already registered)"
for ns in Microsoft.Web Microsoft.Sql Microsoft.Network Microsoft.KeyVault Microsoft.ServiceBus \
          Microsoft.Storage Microsoft.Communication Microsoft.Insights Microsoft.OperationalInsights \
          Microsoft.ManagedIdentity; do
  az provider register --namespace "$ns" -o none
done

log "Creating resource group $RG in $LOCATION"
az group create --name "$RG" --location "$LOCATION" -o none

log "Deploying infrastructure (Bicep, ~10 minutes on a fresh group)"
deploy_infra() {
  az deployment group create \
    --resource-group "$RG" \
    --name main \
    --template-file "$ROOT/infra/main.bicep" \
    --parameters "$ROOT/infra/main.bicepparam" \
    --parameters deployerObjectId="$DEPLOYER_ID" deployerLogin="$DEPLOYER_LOGIN" \
    -o none
}
# A fresh VNet is sometimes not yet visible to Private DNS; a second pass fixes it
retry 3 30 deploy_infra || { echo "Infrastructure deployment failed" >&2; exit 1; }

out() { az deployment group show -g "$RG" -n main --query "properties.outputs.$1.value" -o tsv; }
KV_NAME="$(out keyVaultName)"
SQL_SERVER="$(out sqlServerName)"
SQL_FQDN="$(out sqlServerFqdn)"
SQL_DB="$(out sqlDatabaseName)"
IDENTITY_NAME="$(out identityName)"
IDENTITY_PRINCIPAL_ID="$(out identityPrincipalId)"
WEB_APP="$(out webAppName)"
WEB_URL="$(out webAppUrl)"
FUNC_APP="$(out functionAppName)"

# ---------------------------------------------------------------- secrets
log "Storing secrets in Key Vault $KV_NAME"
if ! az keyvault secret show --vault-name "$KV_NAME" --name jwt-secret -o none 2>/dev/null; then
  # Fresh JWT signing key for each new environment (role assignments may need a minute)
  JWT_SECRET="$(openssl rand -base64 48)"
  retry 12 10 az keyvault secret set --vault-name "$KV_NAME" --name jwt-secret --value "$JWT_SECRET" -o none \
    || { echo "Could not write to Key Vault" >&2; exit 1; }
fi

# ---------------------------------------------------------------- SQL user for the managed identity
# The DB is private. Creating the Entra user for the managed identity needs a direct
# connection, so public access is opened for this machine's IP only, then closed again.
log "Creating SQL user for managed identity $IDENTITY_NAME"
MY_IP="$(curl -s https://api.ipify.org)"
close_sql() {
  az sql server firewall-rule delete -g "$RG" -s "$SQL_SERVER" -n deploy-temp -o none 2>/dev/null || true
  retry 5 15 az sql server update -g "$RG" -n "$SQL_SERVER" --enable-public-network false -o none
}
# Right after creation the server can briefly be invisible to ARM, hence the retries
retry 5 15 az sql server update -g "$RG" -n "$SQL_SERVER" --enable-public-network true -o none
trap 'close_sql; rm -rf "$BUILD_DIR"' EXIT
retry 5 15 az sql server firewall-rule create -g "$RG" -s "$SQL_SERVER" -n deploy-temp \
  --start-ip-address "$MY_IP" --end-ip-address "$MY_IP" -o none

SQL_SCRIPT="
IF NOT EXISTS (SELECT 1 FROM sys.database_principals WHERE name = '$IDENTITY_NAME')
    CREATE USER [$IDENTITY_NAME] FROM EXTERNAL PROVIDER WITH OBJECT_ID = '$IDENTITY_PRINCIPAL_ID';
ALTER ROLE db_datareader ADD MEMBER [$IDENTITY_NAME];
ALTER ROLE db_datawriter ADD MEMBER [$IDENTITY_NAME];
ALTER ROLE db_ddladmin ADD MEMBER [$IDENTITY_NAME];
"
# Firewall changes take a moment, and a paused serverless DB needs ~1 minute to resume
retry 6 20 sqlcmd -S "tcp:$SQL_FQDN,1433" -d "$SQL_DB" \
  --authentication-method ActiveDirectoryAzCli -l 60 -b -Q "$SQL_SCRIPT" \
  || { echo "Could not create the SQL user" >&2; exit 1; }
close_sql
trap 'rm -rf "$BUILD_DIR"' EXIT
echo "SQL public access disabled again."

# ---------------------------------------------------------------- web app (API + frontend)
log "Building frontend"
(cd "$ROOT/frontend" && npm ci --silent && npm run build --silent)

log "Packaging backend + frontend"
mkdir -p "$BUILD_DIR/app"
rsync -a "$ROOT/backend/" "$BUILD_DIR/app/" \
  --exclude ".venv" --exclude "tests" --exclude "__pycache__" --exclude "*.db" \
  --exclude "uploads" --exclude ".env" --exclude ".pytest_cache" --exclude "static"
cp -R "$ROOT/frontend/dist" "$BUILD_DIR/app/static"
(cd "$BUILD_DIR/app" && zip -qr "$BUILD_DIR/backend.zip" .)

log "Deploying backend to $WEB_APP (remote build, a few minutes)"
az webapp deploy -g "$RG" -n "$WEB_APP" --src-path "$BUILD_DIR/backend.zip" --type zip --async false -o none

log "Waiting for the API to answer"
health_ok() { curl -fsS --max-time 30 "$WEB_URL/api/health" | grep -q '"database":"ok"'; }
if retry 20 15 health_ok; then
  curl -s "$WEB_URL/api/health"; echo
else
  echo "API did not become healthy; check: az webapp log tail -g $RG -n $WEB_APP" >&2
  exit 1
fi

# ---------------------------------------------------------------- function (email notifications)
log "Deploying Function $FUNC_APP (remote build)"
(cd "$ROOT/functions" && zip -qr "$BUILD_DIR/functions.zip" . -x ".venv/*" "tests/*" "*__pycache__*" "pytest.ini" "local.settings.json")
retry 3 30 az functionapp deployment source config-zip -g "$RG" -n "$FUNC_APP" \
  --src "$BUILD_DIR/functions.zip" --build-remote true -o none \
  || { echo "Function deployment failed" >&2; exit 1; }

log "Done"
echo "App: $WEB_URL"
