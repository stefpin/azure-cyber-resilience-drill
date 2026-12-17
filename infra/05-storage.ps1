# Step 05: storage.
#   - Evidence documents: StorageV2 with hierarchical namespace (ADLS Gen2), zone-redundant (ZRS).
#   - Report archive: zone-redundant Blob storage with a time-based retention (WORM) policy of 7 days. Archived
#     reports can't be overwritten or deleted - not even by an administrator - until the retention period ends.
#   - Restore staging account in the clean room (Azure Backup writes the restored VM disks here).
# All three: no public network access, no shared keys (Microsoft Entra ID only), TLS 1.2. Apps reach the data through
# private endpoints (step 10). Trusted Azure services (Azure Backup) are allowed through the firewall.
# Demo note: the WORM policy is left UNLOCKED so you can remove the demo later. In production, lock it.
. "$PSScriptRoot\00-config.ps1"
$p = $RG.prod.name; $a = $RG.archive.name; $c = $RG.cleanroom.name
$common = @('--kind', 'StorageV2', '--min-tls-version', 'TLS1_2', '--allow-blob-public-access', 'false', '--allow-shared-key-access', 'false',
            '--public-network-access', 'Disabled', '--default-action', 'Deny', '--bypass', 'AzureServices', '--tags') + $Tags + @('-o', 'none')
az storage account create -g $p -n $N.stFiles -l $Loc --sku Standard_ZRS --hns true @common; Az-Ok "storage $($N.stFiles) (evidence documents)" | Out-Null
az storage account create -g $a -n $N.stArchive -l $Loc --sku Standard_ZRS @common; Az-Ok "storage $($N.stArchive) (report archive)" | Out-Null
az storage account create -g $c -n $N.stStaging -l $Loc --sku Standard_LRS @common; Az-Ok "storage $($N.stStaging) (restore staging)" | Out-Null

# Containers through Azure Resource Manager (works without network access to the data plane).
az storage container-rm create -g $p --storage-account $N.stFiles -n evidence-files -o none; Az-Ok 'container evidence-files' | Out-Null
az storage container-rm create -g $a --storage-account $N.stArchive -n report-archive -o none; Az-Ok 'container report-archive' | Out-Null
az storage container immutability-policy create -g $a --account-name $N.stArchive -c report-archive --period 7 -o none
Az-Ok 'WORM policy on report-archive (7 days, unlocked for the demo)' | Out-Null

# Give yourself data access (handy for browsing the containers in the Azure portal).
$me = az ad signed-in-user show --query id -o tsv
foreach ($id in @((az storage account show -g $p -n $N.stFiles --query id -o tsv), (az storage account show -g $a -n $N.stArchive --query id -o tsv))) {
    az role assignment create --assignee-object-id $me --assignee-principal-type User --role 'Storage Blob Data Owner' --scope $id -o none 2>&1 | Out-Null
    Az-Ok "you: Storage Blob Data Owner on $($id.Split('/')[-1])" | Out-Null
}
Log 'step 05 done'
