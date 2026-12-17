# Step 01: resource groups. Each group plays one role, so rights can be given per role (for example, the attacker
# identity in the drill gets rights on production and the vault, but never on the Resource Guard or the clean room).
. "$PSScriptRoot\00-config.ps1"
az config set extension.use_dynamic_install=yes_without_prompt 2>$null | Out-Null
# New subscriptions must "register" each Azure service once before using it (safe to repeat).
foreach ($ns in 'Microsoft.Web', 'Microsoft.DBforMySQL', 'Microsoft.RecoveryServices', 'Microsoft.DataProtection', 'Microsoft.Cdn',
                'Microsoft.Network', 'Microsoft.Storage', 'Microsoft.Compute') {
    az provider register --namespace $ns -o none 2>$null
}
Log 'resource providers registered (registration can take a few minutes in the background)'
foreach ($k in $RG.Keys) {
    $g = $RG[$k]
    az group create -n $g.name -l $g.loc --tags @Tags -o none
    Az-Ok "resource group $($g.name) ($($g.loc))" | Out-Null
}
Log 'step 01 done'
