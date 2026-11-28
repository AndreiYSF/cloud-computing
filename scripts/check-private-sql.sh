#!/usr/bin/env bash
# Shows that the database is NOT reachable from the internet, but IS reachable from
# inside the VNet (the App Service reaches it through the private endpoint).
# Usage: ./scripts/check-private-sql.sh
set -uo pipefail

RG="${RG:-rg-taskflow-dev}"
out() { az deployment group show -g "$RG" -n main --query "properties.outputs.$1.value" -o tsv; }
SQL_SERVER="$(out sqlServerName)"
SQL_FQDN="$(out sqlServerFqdn)"
SQL_DB="$(out sqlDatabaseName)"
WEB_URL="$(out webAppUrl)"

echo "==> SQL server settings"
az sql server show -g "$RG" -n "$SQL_SERVER" \
  --query "{publicNetworkAccess:publicNetworkAccess, entraOnlyAuth:administrators.azureAdOnlyAuthentication}" -o table
echo "Firewall rules: $(az sql server firewall-rule list -g "$RG" -s "$SQL_SERVER" --query 'length(@)' -o tsv)"

echo
echo "==> Private endpoint"
az network private-dns record-set a list -g "$RG" -z "privatelink.database.windows.net" \
  --query "[].{record:name, privateIp:aRecords[0].ipv4Address}" -o table

echo
echo "==> Connecting from this machine (internet) with valid Entra credentials"
RESULT="$(sqlcmd -S "tcp:$SQL_FQDN,1433" -d "$SQL_DB" --authentication-method ActiveDirectoryAzCli \
  -l 30 -b -Q "SELECT 1" 2>&1)"
echo "$RESULT" | head -1
if echo "$RESULT" | grep -q -i "public network access"; then
  echo "RESULT: refused, the database is not exposed to the internet."
else
  echo "RESULT: unexpected answer (see above)."
fi

echo
echo "==> Connecting from inside the VNet (App Service health check)"
curl -s "$WEB_URL/api/health"
echo
