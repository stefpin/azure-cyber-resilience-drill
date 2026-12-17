# Step 02: networks.
#   - Production network in the primary region, with a subnet for the gateway server.
#   - Isolated clean room: no peering, all inbound traffic denied, no internet outbound (only Azure platform endpoints,
#     which the VM agent and Azure Backup need).
#   - Disaster-recovery network in the second region.
# Subnets use default outbound access so the VM agent and Run Command work without a public IP.
. "$PSScriptRoot\00-config.ps1"
$p = $RG.prod.name; $c = $RG.cleanroom.name; $d = $RG.dr.name

az network nsg create -g $p -n "nsg-$P-vm" -l $Loc --tags @Tags -o none; Az-Ok 'nsg for the gateway subnet' | Out-Null
az network vnet create -g $p -n $N.vnetProd -l $Loc --address-prefixes 10.60.0.0/16 --tags @Tags -o none; Az-Ok 'production vnet' | Out-Null
az network vnet subnet create -g $p --vnet-name $N.vnetProd -n snet-vm --address-prefixes 10.60.1.0/24 `
    --network-security-group "nsg-$P-vm" --default-outbound-access true -o none; Az-Ok 'subnet snet-vm' | Out-Null

az network nsg create -g $c -n "nsg-$P-cleanroom" -l $Loc --tags @Tags -o none; Az-Ok 'clean-room nsg' | Out-Null
az network nsg rule create -g $c --nsg-name "nsg-$P-cleanroom" -n allow-azure-platform --priority 100 `
    --direction Outbound --access Allow --protocol '*' --destination-address-prefixes AzureCloud --destination-port-ranges '*' -o none
az network nsg rule create -g $c --nsg-name "nsg-$P-cleanroom" -n deny-internet-out --priority 200 `
    --direction Outbound --access Deny --protocol '*' --destination-address-prefixes Internet --destination-port-ranges '*' -o none
az network nsg rule create -g $c --nsg-name "nsg-$P-cleanroom" -n deny-all-in --priority 4000 `
    --direction Inbound --access Deny --protocol '*' --source-address-prefixes '*' --destination-port-ranges '*' -o none
Az-Ok 'clean-room nsg rules' | Out-Null
az network vnet create -g $c -n $N.vnetClean -l $Loc --address-prefixes 10.70.0.0/16 --tags @Tags -o none; Az-Ok 'clean-room vnet' | Out-Null
az network vnet subnet create -g $c --vnet-name $N.vnetClean -n snet-clean --address-prefixes 10.70.1.0/24 `
    --network-security-group "nsg-$P-cleanroom" --default-outbound-access true -o none; Az-Ok 'subnet snet-clean' | Out-Null

az network vnet create -g $d -n $N.vnetSea -l $DrLoc --address-prefixes 10.61.0.0/16 --tags @Tags -o none; Az-Ok 'disaster-recovery vnet' | Out-Null
Log 'step 02 done'
