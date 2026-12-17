# Step 08: the ESG Portal web app in both regions.
#   - Primary region: App Service plan P1v3 with 3 instances spread across availability zones (zone-redundant).
#   - Second region: a small B1 plan as warm standby.
#   - Each web app gets a managed identity with data rights on the two storage accounts (no keys in the code).
#   - App settings, then the code is deployed by redeploy-app.ps1.
# Demo note: the database password is an app setting on purpose - in the drill, the attacker steals it from there.
# In production, use Key Vault references or a passwordless (Microsoft Entra) database login.
. "$PSScriptRoot\00-config.ps1"
$p = $RG.prod.name; $d = $RG.dr.name
az appservice plan create -g $p -n $N.planIdc -l $Loc --sku P1v3 --is-linux --zone-redundant --number-of-workers 3 --tags @Tags -o none 2>&1 | Out-String | Write-Output
if (-not (Az-Ok "plan $($N.planIdc) (P1v3 x3, zone-redundant)")) {
    az appservice plan create -g $p -n $N.planIdc -l $Loc --sku P1v3 --is-linux --number-of-workers 3 --tags @Tags -o none
    Az-Ok "plan $($N.planIdc) (P1v3 x3, without zone redundancy)" | Out-Null
}
az appservice plan create -g $d -n $N.planSea -l $DrLoc --sku B1 --is-linux --tags @Tags -o none; Az-Ok "plan $($N.planSea) (B1)" | Out-Null

$filesId = az storage account show -g $p -n $N.stFiles --query id -o tsv
$archId = az storage account show -g $RG.archive.name -n $N.stArchive --query id -o tsv
$sites = @(
    @{ rg = $p; plan = $N.planIdc; name = $N.webIdc; host = "$($N.mysql).mysql.database.azure.com"; region = $Labels.primary;
       role = 'primary'; label = $Labels.primaryDb; writer = 'true' },
    @{ rg = $d; plan = $N.planSea; name = $N.webSea; host = "$($N.mysqlReplica).mysql.database.azure.com"; region = $Labels.dr;
       role = 'standby'; label = $Labels.drDb; writer = 'false' }
)
foreach ($s in $sites) {
    az webapp create -g $s.rg -p $s.plan -n $s.name --runtime 'PYTHON:3.12' --tags @Tags -o none; Az-Ok "web app $($s.name)" | Out-Null
    az webapp update -g $s.rg -n $s.name --https-only true -o none
    az webapp config set -g $s.rg -n $s.name --always-on true --ftps-state Disabled --http20-enabled true `
        --startup-file 'gunicorn --bind=0.0.0.0:8000 --workers 2 --threads 4 --timeout 120 app:app' -o none
    Az-Ok "web app settings $($s.name)" | Out-Null
    $mi = az webapp identity assign -g $s.rg -n $s.name --query principalId -o tsv
    Az-Ok "managed identity $($s.name)" | Out-Null
    foreach ($sc in $filesId, $archId) {
        az role assignment create --assignee-object-id $mi --assignee-principal-type ServicePrincipal --role 'Storage Blob Data Contributor' --scope $sc -o none 2>&1 | Out-Null
        Az-Ok "$($s.name): Storage Blob Data Contributor on $($sc.Split('/')[-1])" | Out-Null
    }
    $settings = @(
        "MYSQL_HOST=$($s.host)", "MYSQL_USER=$($Cfg.mysqlAdmin)", "MYSQL_PASSWORD=$($Cfg.mysqlPassword)", 'MYSQL_DB=esgportal',
        "FILES_ACCOUNT=$($N.stFiles)", 'FILES_CONTAINER=evidence-files', "ARCHIVE_ACCOUNT=$($N.stArchive)", 'ARCHIVE_CONTAINER=report-archive',
        "REGION_LABEL=$($s.region)", "SITE_ROLE=$($s.role)", "DB_LABEL=$($s.label)", "DB_LABEL_PROMOTED=$($Labels.drPromoted)", "WRITER_ENABLED=$($s.writer)",
        "APP_KEY=$($Cfg.appKey)", 'SCM_DO_BUILD_DURING_DEPLOYMENT=true', 'WEBSITES_CONTAINER_START_TIME_LIMIT=600'
    )
    az webapp config appsettings set -g $s.rg -n $s.name --settings @settings -o none
    Az-Ok "app settings $($s.name)" | Out-Null
}
& "$PSScriptRoot\redeploy-app.ps1"
Log 'step 08 done'
