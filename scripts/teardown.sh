#!/usr/bin/env bash
# Deletes every TaskFlow resource (the whole resource group) and purges the
# soft-deleted Key Vault so its name can be reused by the next deploy.
# Usage: ./scripts/teardown.sh
set -euo pipefail

RG="${RG:-rg-taskflow-dev}"

if [ "$(az group exists --name "$RG")" != "true" ]; then
  echo "Resource group $RG does not exist, nothing to delete."
  exit 0
fi

KV_NAMES="$(az keyvault list -g "$RG" --query "[].name" -o tsv)"

echo "==> Deleting resource group $RG (takes a few minutes)"
az group delete --name "$RG" --yes

for kv in $KV_NAMES; do
  echo "==> Purging soft-deleted Key Vault $kv"
  az keyvault purge --name "$kv" -o none || true
done

echo "==> Done. Nothing from $RG is left running."
