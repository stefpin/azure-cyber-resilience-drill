# Step 07: daily backup of the gateway server.
#   - Policy: one backup a day at $BackupHour:00 ($BackupTimeZone), kept 14 days.
#   - Instant-restore snapshots kept 2 days in their own resource group (rg-<prefix>-irp1), where the attacker has no rights.
#   - The first backup starts now and takes about 20-40 minutes. The drill restores the newest backup taken before the attack.
. "$PSScriptRoot\00-config.ps1"
$b = $RG.backup.name; $v = $N.vault
$pol = az backup policy show -g $b -v $v -n DefaultPolicy -o json | ConvertFrom-Json
$pol.name = $N.policy
$t = '2025-01-01T{0:D2}:00:00Z' -f $BackupHour
$pol.properties.instantRpRetentionRangeInDays = 2
$pol.properties | Add-Member -NotePropertyName instantRPDetails -NotePropertyValue ([pscustomobject]@{ azureBackupRGNamePrefix = "rg-$P-irp"; azureBackupRGNameSuffix = '' }) -Force
$pol.properties.schedulePolicy.scheduleRunTimes = @($t)
$pol.properties.retentionPolicy.dailySchedule.retentionTimes = @($t)
$pol.properties.retentionPolicy.dailySchedule.retentionDuration.count = 14
$pol.properties.timeZone = $BackupTimeZone
$pf = Join-Path $SecretDir 'vm-policy.json'
$pol | ConvertTo-Json -Depth 20 | Set-Content -Path $pf -Encoding utf8
az backup policy create -g $b -v $v -n $N.policy --policy "@$pf" --backup-management-type AzureIaasVM -o none 2>&1 | Out-String | Write-Output
Az-Ok "backup policy $($N.policy) (daily $($BackupHour):00, 14 days)" | Out-Null

$vmId = az vm show -g $RG.prod.name -n $N.vm --query id -o tsv
az backup protection enable-for-vm -g $b -v $v --vm $vmId --policy-name $N.policy -o none 2>&1 | Out-String | Write-Output
Az-Ok "backup enabled for $($N.vm)" | Out-Null
$until = (Get-Date).AddDays(14).ToString('dd-MM-yyyy')
az backup protection backup-now -g $b -v $v --container-name $N.vm --item-name $N.vm --backup-management-type AzureIaasVM `
    --retain-until $until -o none 2>&1 | Out-String | Write-Output
Az-Ok 'first backup started (a clean baseline; it runs in the background)' | Out-Null

# In the drill, the attacker tries to cut retention from 14 to 7 days. Prepare that policy file now (the change is
# blocked by multi-user authorization when the attacker tries it).
$live = az backup policy show -g $b -v $v -n $N.policy -o json | ConvertFrom-Json
$live.properties.retentionPolicy.dailySchedule.retentionDuration.count = 7
$live | ConvertTo-Json -Depth 20 | Set-Content -Path (Join-Path $SecretDir 'vm-policy-7d.json') -Encoding utf8
Az-Ok 'prepared the 7-day policy the attacker will try (and fail) to apply' | Out-Null
Log 'step 07 done'
