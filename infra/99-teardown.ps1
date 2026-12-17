# Remove the whole demo environment (run it yourself when you are finished):
#   powershell -ExecutionPolicy Bypass -File .\infra\99-teardown.ps1
# It touches only the rg-<prefix>-* resource groups and the sp-<prefix>-itops app registration.
. "$PSScriptRoot\00-config.ps1"
$b = $RG.backup.name; $v = $N.vault
$confirm = Read-Host "Delete ALL rg-$P-* resource groups and the demo attacker identity? Type DELETE to continue"
if ($confirm -ne 'DELETE') { 'Cancelled.'; return }

# 1. Backup protection. As the subscription owner you also hold the rights on the Resource Guard, so multi-user
#    authorization approves your own requests. Order matters: guard mapping -> immutability -> stop protection -> vault.
az backup vault resource-guard-mapping delete -g $b -n $v --yes -o none; Az-Ok 'multi-user authorization removed' | Out-Null
az backup vault update -g $b -n $v --immutability-state Disabled -o none; Az-Ok 'vault immutability disabled' | Out-Null
az backup protection disable -g $b -v $v -c $N.vm -i $N.vm --backup-management-type AzureIaasVM --delete-backup-data true --yes -o none
Az-Ok 'VM protection stopped (the backup data stays soft-deleted for 14 days)' | Out-Null
az backup vault delete -g $b -n $v --yes -o none; Az-Ok 'vault delete requested' | Out-Null

# 2. Immutable report archive: the retention policy is unlocked, so it can be removed.
$etag = az storage container immutability-policy show -g $RG.archive.name --account-name $N.stArchive -c report-archive --query etag -o tsv
if ($etag) {
    az storage container immutability-policy delete -g $RG.archive.name --account-name $N.stArchive -c report-archive --if-match $etag -o none
    Az-Ok 'archive WORM policy removed' | Out-Null
}

# 3. Resource groups (their role assignments, Front Door, networks, peerings and DNS go with them).
foreach ($k in $RG.Keys) {
    az group delete -n $RG[$k].name --yes --no-wait
    Az-Ok "delete requested: $($RG[$k].name)" | Out-Null
}

# 4. The demo's "stolen" automation identity.
$appId = az ad app list --display-name $N.sp --query "[0].appId" -o tsv
if ($appId) { az ad app delete --id $appId; Az-Ok "app registration $($N.sp) deleted" | Out-Null }

Log "teardown requested. Check in 15-30 minutes:  az group list --query ""[?starts_with(name, 'rg-$P-')].name"" -o tsv"
Log "If rg-$P-backup is still there, the vault still holds soft-deleted backup data: it clears after the 14-day window."
