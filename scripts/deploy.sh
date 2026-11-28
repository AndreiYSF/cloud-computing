#!/usr/bin/env bash
# Deploys the whole TaskFlow environment into one resource group.
# Usage: ./scripts/deploy.sh   (requires: az login)
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
RG="${RG:-rg-taskflow-dev}"
LOCATION="${LOCATION:-swedencentral}"

log() { printf '\n==> %s\n' "$*"; }

log "Checking Azure login"
az account show --query "{subscription:name, user:user.name}" -o table
DEPLOYER_ID="$(az ad signed-in-user show --query id -o tsv)"
DEPLOYER_LOGIN="$(az ad signed-in-user show --query userPrincipalName -o tsv)"

log "Creating resource group $RG in $LOCATION"
az group create --name "$RG" --location "$LOCATION" -o none

log "Deploying infrastructure (Bicep)"
az deployment group create \
  --resource-group "$RG" \
  --name main \
  --template-file "$ROOT/infra/main.bicep" \
  --parameters "$ROOT/infra/main.bicepparam" \
  --parameters deployerObjectId="$DEPLOYER_ID" deployerLogin="$DEPLOYER_LOGIN" \
  -o none

out() { az deployment group show -g "$RG" -n main --query "properties.outputs.$1.value" -o tsv; }
KV_NAME="$(out keyVaultName)"

log "Storing secrets in Key Vault $KV_NAME"
# A fresh JWT signing key per deployment; old tokens simply stop working.
# Role assignments can take a minute to propagate, so retry.
JWT_SECRET="$(openssl rand -base64 48)"
for i in $(seq 1 12); do
  if az keyvault secret set --vault-name "$KV_NAME" --name jwt-secret --value "$JWT_SECRET" -o none 2>/dev/null; then
    break
  fi
  [ "$i" -eq 12 ] && { echo "Could not write to Key Vault" >&2; exit 1; }
  sleep 10
done

log "Done"
