# =====================================================================================================================
#  00-config.ps1  -  Shared settings for every setup script. You normally change ONLY the "YOUR SETTINGS" block.
#
#  Every other script starts with:   . "$PSScriptRoot\00-config.ps1"
#  The first time it runs, it creates the private file  .secrets\env.json  with random passwords and a random
#  5-character suffix (Azure needs globally unique names for web apps, storage accounts and databases).
#  The .secrets folder is listed in .gitignore: it never goes to GitHub.
# =====================================================================================================================
$ErrorActionPreference = 'Continue'

# ----------------------------------------------------------------------------------------------------- YOUR SETTINGS
$Prefix  = 'crdemo'                 # short lowercase name used in every resource name (letters and digits only)
$Loc     = 'indonesiacentral'       # primary region (production)
$DrLoc   = 'southeastasia'          # disaster-recovery region (warm standby + read replica)
$Tags    = @('Project=CyberRecoveryDemo')   # add any tags your organisation requires, e.g. 'Owner=you@example.com'
$BackupTimeZone = 'SE Asia Standard Time'   # Windows time-zone name for the daily VM backup
$BackupHour     = 21                         # daily VM backup at 21:00 in that time zone
# Names shown on screen for the two regions (display text only - change them if you choose other regions)
$PrimaryName = 'Indonesia Central'; $PrimaryCity = 'Jakarta'
$DrName      = 'Southeast Asia';    $DrCity      = 'Singapore'
# ---------------------------------------------------------------------------------------------------------------------

$Root = Split-Path -Parent $PSScriptRoot
$SecretDir = Join-Path $Root '.secrets'
New-Item -ItemType Directory -Force -Path $SecretDir | Out-Null
$CfgFile = Join-Path $SecretDir 'env.json'

function New-DemoSecret([int]$len = 24) {
    # Random password with upper case, lower case, digits and a symbol (MySQL and Windows complexity rules).
    # No "%" or quotes: values pass through cmd.exe (az.cmd), which would treat them as special characters.
    $sets = @('ABCDEFGHJKLMNPQRSTUVWXYZ', 'abcdefghijkmnopqrstuvwxyz', '23456789', '#+=')
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $bytes = New-Object byte[] ($len)
    $rng.GetBytes($bytes)
    $all = ($sets -join '')
    $chars = [char[]](0..($len - 1) | ForEach-Object { $all[$bytes[$_] % $all.Length] })
    for ($k = 0; $k -lt 4; $k++) { $chars[$k * 3] = $sets[$k][$bytes[$k] % $sets[$k].Length] }
    -join $chars
}

if (-not (Test-Path $CfgFile)) {
    $sub = az account show --query id -o tsv 2>$null
    if (-not $sub) { throw 'You are not signed in to Azure. Run:  az login   and then run this script again.' }
    $sfx = -join ((48..57) + (97..122) | Get-Random -Count 5 | ForEach-Object { [char]$_ })
    $cfg = [ordered]@{
        prefix        = $Prefix
        suffix        = $sfx
        subscription  = $sub
        location      = $Loc
        drLocation    = $DrLoc
        tags          = $Tags
        mysqlAdmin    = 'demoadmin'
        mysqlPassword = (New-DemoSecret 24)
        vmAdmin       = 'demoadmin'
        vmPassword    = (New-DemoSecret 24)
        appKey        = (New-DemoSecret 32)
        replicaName   = "$Prefix-mysql-sea-$sfx"
    }
    $cfg | ConvertTo-Json | Set-Content -Path $CfgFile -Encoding utf8
}
$Cfg = Get-Content $CfgFile -Raw | ConvertFrom-Json
$P = $Cfg.prefix
$S = $Cfg.suffix
$Tags = @($Cfg.tags)

# On-screen labels. They are kept in .secrets\env.json too, so the drill engine (scripts\demo.py) uses the same text.
$Labels = [pscustomobject][ordered]@{
    primary = "$PrimaryName - $PrimaryCity"; primaryDb = "Production database - $PrimaryCity"; primaryCity = $PrimaryCity
    dr = "$DrName - $DrCity (DR)"; drDb = "Read replica - $DrCity"; drPromoted = "Promoted replica - $DrCity"; drCity = $DrCity
}
if (-not $Cfg.labels -or (($Cfg.labels | ConvertTo-Json -Compress) -ne ($Labels | ConvertTo-Json -Compress))) {
    $Cfg | Add-Member -NotePropertyName labels -NotePropertyValue $Labels -Force
    $Cfg | ConvertTo-Json -Depth 5 | Set-Content -Path $CfgFile -Encoding utf8
}

$RG = [ordered]@{
    prod      = @{ name = "rg-$P-prod";      loc = $Loc }    # production: web app, database, files, gateway server
    dr        = @{ name = "rg-$P-dr";        loc = $DrLoc }  # disaster-recovery web app in the second region
    backup    = @{ name = "rg-$P-backup";    loc = $Loc }    # Recovery Services vault
    irp       = @{ name = "rg-$P-irp1";      loc = $Loc }    # instant-restore snapshots (created by Azure Backup)
    guard     = @{ name = "rg-$P-guard";     loc = $Loc }    # Resource Guard (owned by the security team)
    archive   = @{ name = "rg-$P-archive";   loc = $Loc }    # immutable (WORM) report archive
    cleanroom = @{ name = "rg-$P-cleanroom"; loc = $Loc }    # isolated clean room for restores
    edge      = @{ name = "rg-$P-edge";      loc = $Loc }    # Azure Front Door
}

$N = [ordered]@{
    vnetProd     = "vnet-$P-idc"
    vnetClean    = "vnet-$P-cleanroom"
    vnetSea      = "vnet-$P-sea"
    vm           = 'vm-gw01'
    mysql        = "$P-mysql-idc-$S"
    mysqlReplica = $Cfg.replicaName
    stFiles      = "$($P)files$S"
    stArchive    = "$($P)arch$S"
    stStaging    = "$($P)stg$S"
    planIdc      = "asp-$P-idc"
    planSea      = "asp-$P-sea"
    webIdc       = "$P-portal-idc-$S"
    webSea       = "$P-portal-sea-$S"
    vault        = "rsv-$P-idc"
    guard        = "rguard-$P-idc"
    policy       = "pol-$P-vm-daily"
    afd          = "afd-$P-$S"
    afdEndpoint  = "esgportal-$S"
    sp           = "sp-$P-itops"
}

$LogDir = Join-Path $Root 'logs'
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
function Log([string]$msg) {
    $line = '{0:HH:mm:ss} {1}' -f (Get-Date), $msg
    Add-Content -Path (Join-Path $LogDir 'build.log') -Value $line
    Write-Output $line
}
function Az-Ok([string]$what) {
    if ($LASTEXITCODE -ne 0) { Log "FAILED: $what (exit $LASTEXITCODE)"; return $false }
    Log "ok: $what"; return $true
}
az account set --subscription $Cfg.subscription | Out-Null
