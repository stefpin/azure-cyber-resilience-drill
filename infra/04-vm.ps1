# Step 04: the "gateway and evidence server": a small Windows Server VM with no public IP, managed through Run Command.
# It holds synthetic evidence files (C:\EvidenceData) that the ransomware in the drill encrypts.
. "$PSScriptRoot\00-config.ps1"
$p = $RG.prod.name
az vm create -g $p -n $N.vm -l $Loc --image Win2022Datacenter --size Standard_D2s_v5 --security-type Standard `
    --admin-username $Cfg.vmAdmin --admin-password $Cfg.vmPassword --vnet-name $N.vnetProd --subnet snet-vm `
    --public-ip-address '""' --nsg '""' --os-disk-name "$($N.vm)-osdisk" --storage-sku StandardSSD_LRS `
    --zone 1 --tags @Tags -o none 2>&1 | Out-String | Write-Output
Az-Ok "vm $($N.vm)" | Out-Null
# Seed the synthetic evidence files (the script is passed as a file: az.cmd truncates multi-line arguments).
$seed = Join-Path $Root 'scripts\vm-seed.ps1'
az vm run-command invoke -g $p -n $N.vm --command-id RunPowerShellScript --scripts "@$seed" --query "value[0].message" -o tsv
Az-Ok 'evidence files seeded on the VM' | Out-Null
Log 'step 04 done'
