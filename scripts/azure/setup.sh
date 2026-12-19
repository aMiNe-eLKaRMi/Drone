#!/bin/bash
# Create the Azure validation environment, on the Free F1 plan only.
# Before: az login --use-device-code   (account of the Azure for Students subscription)
# Usage:  setup.sh <app name> <region>     setup.sh --regions
set -euo pipefail
repository=aMiNe-eLKaRMi/Drone
group=rg-residia-mlops plan=plan-residia-free identity=id-residia-github
secrets=${RESIDIA_SECRETS:-$HOME/.config/residia-mlops}
export PATH=$HOME/.local/share/residia-mlops/azure-env/bin:$PATH PYTHONWARNINGS=ignore

az account show --query '{subscription:name, state:state}' -o table
if [[ ${1:-} == --regions ]]; then
  echo "Regions allowed by the policy of the subscription:"
  az policy assignment list --query "[].parameters.listOfAllowedLocations.value" -o tsv
  exit 0
fi
app=${1:?application name expected} region=${2:?region expected}
[[ $app =~ ^[a-z0-9][a-z0-9-]{1,58}[a-z0-9]$ ]] || { echo "Invalid name: $app" >&2; exit 1; }
echo
echo "To create: group $group, plan $plan (F1, free), app $app, identity $identity, in $region."
read -rp "Type yes to create these free resources: " answer
[[ $answer == yes ]] || exit 1

for provider in Microsoft.Web Microsoft.ManagedIdentity; do
  az provider register -n "$provider" --wait -o none # free, once per subscription
done
az group create -n "$group" -l "$region" -o none
az appservice plan create -g "$group" -n "$plan" --is-linux --sku F1 -l "$region" -o none
sku=$(az appservice plan show -g "$group" -n "$plan" --query sku.name -o tsv)
[[ $sku == F1 ]] || { echo "Unexpected plan $sku: stopping" >&2; exit 1; }
az webapp create -g "$group" -p "$plan" -n "$app" --runtime "PYTHON:3.11" --https-only true -o none
az webapp config set -g "$group" -n "$app" --min-tls-version 1.2 --ftps-state Disabled -o none
# No startup command yet: without code it would restart in a loop and use up the
# free quota. The deployment sets it, together with the code.
settings=$(mktemp)
trap 'rm -f "$settings"' EXIT
# Through a private file: the values never appear in the process list.
python3 - "$secrets" > "$settings" <<'PY'
import json, pathlib, sys
folder = pathlib.Path(sys.argv[1])
values = {
    "SCM_DO_BUILD_DURING_DEPLOYMENT": "true",
    "WEBSITES_PORT": "8000",
    "ENVIRONMENT": "azure",
    "SESSIONS": "1",
    "THREADS_PER_SESSION": "1",
    "INFERENCE_API_KEY": (folder / "inference_api_key").read_text(),
    "METRICS_TOKEN": (folder / "metrics_token").read_text(),
}
print(json.dumps([{"name": k, "value": v, "slotSetting": False} for k, v in values.items()]))
PY
az webapp config appsettings set -g "$group" -n "$app" --settings "@$settings" -o none

az identity create -g "$group" -n "$identity" -l "$region" -o none
# GitHub decides the subject format of the repository (names, or names and ids).
prefix=$(gh api "repos/$repository/actions/oidc/customization/sub" --jq '.sub_claim_prefix // empty')
prefix=${prefix:-repo:$repository}
for branch in main feat/devops-mlops-tp; do
  az identity federated-credential create -g "$group" --identity-name "$identity" \
    -n "github-${branch//\//-}" --issuer https://token.actions.githubusercontent.com \
    --subject "$prefix:ref:refs/heads/$branch" --audiences api://AzureADTokenExchange -o none
done
principal=$(az identity show -g "$group" -n "$identity" --query principalId -o tsv)
scope=$(az webapp show -g "$group" -n "$app" --query id -o tsv)
# Limited to this application, not to the subscription.
az role assignment create --assignee-object-id "$principal" --assignee-principal-type ServicePrincipal \
  --role "Website Contributor" --scope "$scope" -o none

host=$(az webapp show -g "$group" -n "$app" --query defaultHostName -o tsv)
az identity show -g "$group" -n "$identity" --query clientId -o tsv | tr -d '\n' | gh secret set AZURE_CLIENT_ID -R "$repository"
az account show --query tenantId -o tsv | tr -d '\n' | gh secret set AZURE_TENANT_ID -R "$repository"
az account show --query id -o tsv | tr -d '\n' | gh secret set AZURE_SUBSCRIPTION_ID -R "$repository"
gh secret set INFERENCE_API_KEY -R "$repository" < "$secrets/inference_api_key"
gh secret set METRICS_TOKEN -R "$repository" < "$secrets/metrics_token"
gh variable set AZURE_WEBAPP_NAME -R "$repository" --body "$app"
gh variable set AZURE_WEBAPP_URL -R "$repository" --body "https://$host"
echo "Ready: https://$host (empty until the first deployment)"
echo "After the first deployment: monitoring/scripts/set_azure_target.sh $host"
