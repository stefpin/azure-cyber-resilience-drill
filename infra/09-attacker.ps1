# Step 09: the "stolen IT-operations automation identity" that plays the attacker in the drill.
#   It is a Microsoft Entra service principal with:
#     - Contributor on the production and vault resource groups (what a compromised admin/automation account looks like)
#     - Storage Blob Data Contributor on the evidence-document and archive storage accounts
#   It has NO rights on the Resource Guard, the instant-restore snapshots, the archive's management plane, the clean
#   room or the standby web app. Its secret is saved in .secrets\attacker.json (never committed).
#   The attacker uses its own Azure CLI profile (.secrets\azcfg-attacker), so attack commands never use your identity.
. "$PSScriptRoot\00-config.ps1"
$attFile = Join-Path $SecretDir 'attacker.json'
$tenant = az account show --query tenantId -o tsv
$appId = az ad app list --display-name $N.sp --query "[0].appId" -o tsv
if (-not $appId) {
    $appId = az ad app create --display-name $N.sp --query appId -o tsv
    az ad sp create --id $appId -o none
    Az-Ok "app registration and service principal $($N.sp)" | Out-Null
}
$end = (Get-Date).ToUniversalTime().AddDays(30).ToString('yyyy-MM-ddTHH:mm:ssZ')
$secret = az ad app credential reset --id $appId --display-name 'drill' --end-date $end --query password -o tsv 2>$null
Az-Ok "attacker secret (valid 30 days)" | Out-Null
$spObj = az ad sp show --id $appId --query id -o tsv
@{ appId = $appId; secret = $secret; tenant = $tenant; objectId = $spObj } | ConvertTo-Json | Set-Content -Path $attFile -Encoding utf8

$scopes = @(
    @{ scope = (az group show -n $RG.prod.name --query id -o tsv); role = 'Contributor' },
    @{ scope = (az group show -n $RG.backup.name --query id -o tsv); role = 'Contributor' },
    @{ scope = (az storage account show -g $RG.prod.name -n $N.stFiles --query id -o tsv); role = 'Storage Blob Data Contributor' },
    @{ scope = (az storage account show -g $RG.archive.name -n $N.stArchive --query id -o tsv); role = 'Storage Blob Data Contributor' }
)
foreach ($s in $scopes) {
    az role assignment create --assignee-object-id $spObj --assignee-principal-type ServicePrincipal --role $s.role --scope $s.scope -o none 2>&1 | Out-Null
    Az-Ok "attacker: $($s.role) on $($s.scope.Split('/')[-1])" | Out-Null
}
$env:AZURE_CONFIG_DIR = Join-Path $SecretDir 'azcfg-attacker'
Start-Sleep -Seconds 20   # give the new secret a moment to become valid everywhere
az login --service-principal -u $appId "--password=$secret" --tenant $tenant -o none 2>&1 | Out-Null   # "=" form: secrets can start with "-"
az account set --subscription $Cfg.subscription
Az-Ok 'attacker Azure CLI profile signed in' | Out-Null
Remove-Item Env:\AZURE_CONFIG_DIR
Log 'step 09 done'
