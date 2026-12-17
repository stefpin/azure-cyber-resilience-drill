# Step 12 (optional): make every resource inherit the resource group's tags.
# Azure creates some resources for you during a drill (restored VMs, disks, network cards, restored databases,
# snapshots). This built-in Azure Policy ("Inherit a tag from the resource group if missing") adds your tags to them.
# Needs the Owner or User Access Administrator role (the policy's managed identity gets the Contributor role).
. "$PSScriptRoot\00-config.ps1"
$defId = '/providers/Microsoft.Authorization/policyDefinitions/ea3f2387-9b95-492a-a190-fcdc54f7b070'
$tagNames = $Tags | ForEach-Object { ($_ -split '=', 2)[0] }
foreach ($tag in $tagNames) {
    $pf = Join-Path $SecretDir "policy-params-$($tag.ToLower()).json"
    ('{"tagName":{"value":"' + $tag + '"}}') | Set-Content -Path $pf -Encoding ascii
}
foreach ($k in $RG.Keys) {
    $g = $RG[$k]; $scope = az group show -n $g.name --query id -o tsv
    foreach ($tag in $tagNames) {
        $an = ('{0}-inherit-{1}-{2}' -f $P, $tag.ToLower(), $k)
        if (az policy assignment show --name $an --scope $scope --query name -o tsv 2>$null) { Log "policy $an exists"; continue }
        $pf = Join-Path $SecretDir "policy-params-$($tag.ToLower()).json"
        az policy assignment create --name $an --display-name "Inherit tag $tag ($($g.name))" --policy $defId --scope $scope `
            --params "@$pf" --mi-system-assigned --location $g.loc --role Contributor --identity-scope $scope -o none 2>&1 | Out-Null
        Az-Ok "policy $an" | Out-Null
    }
}
Log 'step 12 done'
