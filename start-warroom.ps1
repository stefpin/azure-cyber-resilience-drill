# Start the Cyber Recovery War Room on this computer and open it in your web browser.
#   powershell -ExecutionPolicy Bypass -File .\start-warroom.ps1
# With a deployed demo environment (.secrets\env.json exists) the war room runs LIVE drills against Azure.
# Without one, it starts in REPLAY mode: it plays back a real drill, so you can try everything without Azure.
param([int]$Port = 8099)
$root = $PSScriptRoot
$env:WARROOM_PORT = "$Port"
$cfgFile = Join-Path $root '.secrets\env.json'
if (Test-Path $cfgFile) {
    $cfg = Get-Content $cfgFile -Raw | ConvertFrom-Json
    $acct = az account show --query id -o tsv 2>$null
    if ($acct -ne $cfg.subscription) {
        Write-Host 'Signing you in to Azure (a browser window or account picker opens)...'
        az login | Out-Null
        az account set --subscription $cfg.subscription
    }
} else {
    Write-Host 'No demo environment found (.secrets\env.json is missing): the war room starts in REPLAY mode.' -ForegroundColor Yellow
}
$up = $false
try { Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:$Port/api/state" -TimeoutSec 3 | Out-Null; $up = $true } catch {}
if (-not $up) {
    Start-Process -FilePath python -ArgumentList "`"$root\warroom\server.py`"" -WorkingDirectory "$root\warroom" -WindowStyle Minimized
    Start-Sleep -Seconds 4
}
Start-Process "http://127.0.0.1:$Port"
Write-Host "War room running at http://127.0.0.1:$Port  (press F11 in the browser for full screen; gear button = presenter tools)"
