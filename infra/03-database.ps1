# Step 03: Azure Database for MySQL flexible server in the primary region, plus a read replica in the second region.
#   - General Purpose D2ds_v4, MySQL 8.0, 7 days of automatic backups (point-in-time restore to any second).
#   - Demo shortcut: public access limited by firewall rules (your IP + Azure services). Use private access in production.
#   - The read replica copies every change to the second region within seconds (it also copies an attack, which is why
#     the drill restores from backups, not from the replica). Creating the replica takes about 10-15 minutes.
. "$PSScriptRoot\00-config.ps1"
$p = $RG.prod.name
$myIp = (Invoke-RestMethod -Uri 'https://api.ipify.org?format=json' -TimeoutSec 15).ip
az mysql flexible-server create -g $p -n $N.mysql -l $Loc --tier GeneralPurpose --sku-name Standard_D2ds_v4 `
    --storage-size 20 --version 8.0.21 --admin-user $Cfg.mysqlAdmin --admin-password $Cfg.mysqlPassword `
    --public-access $myIp --backup-retention 7 --high-availability Disabled --tags @Tags --yes -o none 2>&1 | Out-String | Write-Output
Az-Ok "mysql $($N.mysql)" | Out-Null
az mysql flexible-server firewall-rule create -g $p -n $N.mysql --rule-name AllowAzureServices `
    --start-ip-address 0.0.0.0 --end-ip-address 0.0.0.0 -o none; Az-Ok 'firewall rule: Azure services' | Out-Null
az mysql flexible-server db create -g $p -s $N.mysql -d esgportal -o none; Az-Ok 'database esgportal' | Out-Null

Log "creating the read replica $($N.mysqlReplica) in $DrLoc (about 10-15 minutes)"
az mysql flexible-server replica create --replica-name $N.mysqlReplica -g $p --source-server $N.mysql --location $DrLoc -o none
Az-Ok "read replica $($N.mysqlReplica)" | Out-Null
az mysql flexible-server update -g $p -n $N.mysqlReplica --tags @Tags -o none; Az-Ok 'replica tags' | Out-Null
az mysql flexible-server firewall-rule create -g $p -n $N.mysqlReplica --rule-name AllowAzureServices `
    --start-ip-address 0.0.0.0 --end-ip-address 0.0.0.0 -o none; Az-Ok 'replica firewall rule: Azure services' | Out-Null
Log 'step 03 done'
