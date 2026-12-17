# Step 10: private access to storage from both regions.
#   - Production network: a subnet for private endpoints and a subnet for App Service VNet integration.
#   - Second-region network: a subnet for App Service VNet integration, and global peering with production, so the
#     standby web app reaches the same private endpoints.
#   - Private DNS zone privatelink.blob.core.windows.net linked to both networks.
#   - Private endpoints for the evidence-document and archive storage accounts.
. "$PSScriptRoot\00-config.ps1"
$p = $RG.prod.name; $d = $RG.dr.name; $a = $RG.archive.name
az network vnet subnet create -g $p --vnet-name $N.vnetProd -n snet-pe --address-prefixes 10.60.3.0/24 -o none; Az-Ok 'subnet snet-pe' | Out-Null
az network vnet subnet create -g $p --vnet-name $N.vnetProd -n snet-app --address-prefixes 10.60.2.0/24 --delegations Microsoft.Web/serverFarms -o none; Az-Ok 'subnet snet-app (primary)' | Out-Null
az network vnet subnet create -g $d --vnet-name $N.vnetSea -n snet-app --address-prefixes 10.61.2.0/24 --delegations Microsoft.Web/serverFarms -o none; Az-Ok 'subnet snet-app (second region)' | Out-Null

$idcId = az network vnet show -g $p -n $N.vnetProd --query id -o tsv
$seaId = az network vnet show -g $d -n $N.vnetSea --query id -o tsv
az network vnet peering create -g $p --vnet-name $N.vnetProd -n idc-to-sea --remote-vnet $seaId --allow-vnet-access -o none; Az-Ok 'peering primary -> second region' | Out-Null
az network vnet peering create -g $d --vnet-name $N.vnetSea -n sea-to-idc --remote-vnet $idcId --allow-vnet-access -o none; Az-Ok 'peering second region -> primary' | Out-Null

$zone = 'privatelink.blob.core.windows.net'
az network private-dns zone create -g $p -n $zone --tags @Tags -o none; Az-Ok 'private DNS zone for Blob storage' | Out-Null
az network private-dns link vnet create -g $p -z $zone -n link-idc -v $idcId -e false --tags @Tags -o none; Az-Ok 'DNS link: primary network' | Out-Null
az network private-dns link vnet create -g $p -z $zone -n link-sea -v $seaId -e false --tags @Tags -o none; Az-Ok 'DNS link: second-region network' | Out-Null
$zoneId = az network private-dns zone show -g $p -n $zone --query id -o tsv
$peSubnet = az network vnet subnet show -g $p --vnet-name $N.vnetProd -n snet-pe --query id -o tsv

foreach ($x in @(@($p, $N.stFiles, "pe-$P-files"), @($a, $N.stArchive, "pe-$P-archive"))) {
    $sid = az storage account show -g $x[0] -n $x[1] --query id -o tsv
    az network private-endpoint create -g $x[0] -n $x[2] -l $Loc --subnet $peSubnet `
        --private-connection-resource-id $sid --group-id blob --connection-name "$($x[2])-conn" --tags @Tags -o none 2>&1 | Select-Object -Last 2
    Az-Ok "private endpoint $($x[2])" | Out-Null
    az network private-endpoint dns-zone-group create -g $x[0] --endpoint-name $x[2] -n default --private-dns-zone $zoneId --zone-name blob -o none
    Az-Ok "DNS record for $($x[2])" | Out-Null
}
az webapp vnet-integration add -g $p -n $N.webIdc --vnet $idcId --subnet snet-app -o none 2>&1 | Select-Object -Last 2; Az-Ok 'VNet integration (primary web app)' | Out-Null
az webapp vnet-integration add -g $d -n $N.webSea --vnet $seaId --subnet snet-app -o none 2>&1 | Select-Object -Last 2; Az-Ok 'VNet integration (standby web app)' | Out-Null
Log 'step 10 done'
