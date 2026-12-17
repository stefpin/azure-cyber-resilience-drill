# Step 11: Azure Front Door Standard - one address for users in front of both regions.
#   Health probe GET /healthz every 15 seconds. Primary region = priority 1, second region = priority 2: if the primary
#   region stops answering, Front Door sends users to the second region automatically.
. "$PSScriptRoot\00-config.ps1"
$e = $RG.edge.name
az afd profile create -g $e --profile-name $N.afd --sku Standard_AzureFrontDoor --tags @Tags -o none; Az-Ok "Front Door profile $($N.afd)" | Out-Null
az afd endpoint create -g $e --profile-name $N.afd --endpoint-name $N.afdEndpoint --enabled-state Enabled --tags @Tags -o none; Az-Ok 'Front Door endpoint' | Out-Null
az afd origin-group create -g $e --profile-name $N.afd --origin-group-name og-esgportal --probe-request-type GET --probe-protocol Https `
    --probe-interval-in-seconds 15 --probe-path /healthz --sample-size 4 --successful-samples-required 2 --additional-latency-in-milliseconds 0 -o none
Az-Ok 'origin group (health probe /healthz every 15 s)' | Out-Null
foreach ($x in @(@('primary', "$($N.webIdc).azurewebsites.net", 1), @('secondary', "$($N.webSea).azurewebsites.net", 2))) {
    az afd origin create -g $e --profile-name $N.afd --origin-group-name og-esgportal --origin-name $x[0] --host-name $x[1] `
        --origin-host-header $x[1] --priority $x[2] --weight 1000 --enabled-state Enabled --http-port 80 --https-port 443 -o none
    Az-Ok "origin $($x[0]) (priority $($x[2]))" | Out-Null
}
az afd route create -g $e --profile-name $N.afd --endpoint-name $N.afdEndpoint --route-name rt-default --origin-group og-esgportal `
    --supported-protocols Https Http --https-redirect Enabled --forwarding-protocol HttpsOnly --link-to-default-domain Enabled `
    --patterns-to-match '/*' -o none
Az-Ok 'route' | Out-Null
$hostName = az afd endpoint show -g $e --profile-name $N.afd --endpoint-name $N.afdEndpoint --query hostName -o tsv
$c = Get-Content $CfgFile -Raw | ConvertFrom-Json
$c | Add-Member -NotePropertyName afdHost -NotePropertyValue $hostName -Force
$c | ConvertTo-Json -Depth 5 | Set-Content -Path $CfgFile -Encoding utf8
Log "your ESG Portal address: https://$hostName (Front Door needs 5-15 minutes to go live everywhere)"
Log 'step 11 done'
