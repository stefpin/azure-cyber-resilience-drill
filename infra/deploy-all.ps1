# Deploy the whole demo environment: runs steps 01 to 11 in order (about 60-90 minutes in total).
#   powershell -ExecutionPolicy Bypass -File .\infra\deploy-all.ps1
# Every step writes progress lines to the screen and to logs\build.log. Lines that start with "FAILED" need a look
# (see docs/06-troubleshooting.md). You can safely run a single step again.
$ErrorActionPreference = 'Continue'
if (-not (az account show --query id -o tsv 2>$null)) { Write-Host 'You are not signed in to Azure. Run:  az login   then run this script again.' -ForegroundColor Yellow; return }
$steps = '01-resource-groups', '02-network', '03-database', '04-vm', '05-storage', '06-vault-and-guard', '07-backup',
         '08-web-apps', '09-attacker', '10-private-access', '11-front-door'
$t0 = Get-Date
$log = Join-Path (Split-Path -Parent $PSScriptRoot) 'logs\build.log'
$before = if (Test-Path $log) { @(Get-Content $log).Count } else { 0 }
foreach ($s in $steps) {
    Write-Host ''
    Write-Host ("==== {0}  ({1:hh\:mm\:ss} elapsed)" -f $s, ((Get-Date) - $t0)) -ForegroundColor Cyan
    & "$PSScriptRoot\$s.ps1"
}
$failed = @(Get-Content $log | Select-Object -Skip $before | Where-Object { $_ -match 'FAILED' } | ForEach-Object { [pscustomobject]@{ Line = $_ } })
Write-Host ''
Write-Host ("Finished in {0:hh\:mm\:ss}. Lines marked FAILED: {1}" -f ((Get-Date) - $t0), $failed.Count) -ForegroundColor Cyan
$failed | ForEach-Object { Write-Host ('  ' + $_.Line) -ForegroundColor Yellow }
Write-Host 'Next: start the war room (start-warroom.ps1), click the gear, then "Reset drill". See docs/03-setup.md, part 6.'
