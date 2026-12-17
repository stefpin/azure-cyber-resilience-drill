# Step 06: Recovery Services vault and Resource Guard (multi-user authorization).
#   - Vault storage is zone-redundant (survives the loss of one datacentre in the region).
#   - Soft delete is ALWAYS ON for 14 days: deleted backups stay recoverable and nobody can switch this off.
#   - Immutability is enabled: recovery points can't be deleted or shortened before they expire.
#     Demo note: it stays "Unlocked" so you can remove the demo later. In production, lock it.
#   - The Resource Guard lives in its own resource group, owned by the security team. Risky vault operations (stop
#     protection and delete data, reduce retention, switch off immutability, remove the guard) then need approval from
#     someone with rights on the guard. In production, put the guard in a separate subscription or tenant.
. "$PSScriptRoot\00-config.ps1"
$b = $RG.backup.name; $g = $RG.guard.name
az backup vault create -g $b -n $N.vault -l $Loc --tags @Tags -o none; Az-Ok "vault $($N.vault)" | Out-Null
az backup vault backup-properties set -g $b -n $N.vault --backup-storage-redundancy ZoneRedundant -o none; Az-Ok 'vault storage: zone-redundant' | Out-Null
az backup vault backup-properties set -g $b -n $N.vault --soft-delete-feature-state AlwaysOn --soft-delete-duration 14 -o none
if (-not (Az-Ok 'soft delete: always on, 14 days')) {
    $state = az backup vault backup-properties show -g $b -n $N.vault --query "[0].properties.softDeleteFeatureState" -o tsv
    Log "soft delete is currently: $state (new vaults are often 'AlwaysON' already - that is fine)"
}
az backup vault update -g $b -n $N.vault --immutability-state Unlocked -o none; Az-Ok 'vault immutability enabled (unlocked)' | Out-Null

az dataprotection resource-guard create -g $g -n $N.guard -l $Loc --tags @Tags -o none; Az-Ok "resource guard $($N.guard)" | Out-Null
$guardId = az dataprotection resource-guard show -g $g -n $N.guard --query id -o tsv
az backup vault resource-guard-mapping update -g $b -n $N.vault --resource-guard-id $guardId -o none
Az-Ok 'multi-user authorization: vault protected by the Resource Guard' | Out-Null
Log 'step 06 done'
