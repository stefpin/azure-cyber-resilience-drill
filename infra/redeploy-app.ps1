# (Re)deploy the ESG Portal code to both web apps and wait until both answer.
#   powershell -ExecutionPolicy Bypass -File .\infra\redeploy-app.ps1
# Run it after you change anything in the app folder. Deployments run in the background; this script waits for them.
. "$PSScriptRoot\00-config.ps1"
$zip = Join-Path $Root 'app.zip'
if (Test-Path $zip) { Remove-Item $zip }
# Python's zipfile writes forward-slash entry names. (Windows PowerShell's Compress-Archive writes backslashes, which
# Linux App Service unpacks as literal file names such as "templates\index.html", and the app can't find its pages.)
python -c "import os,sys,zipfile; src=sys.argv[1]; z=zipfile.ZipFile(sys.argv[2],'w',zipfile.ZIP_DEFLATED); [z.write(os.path.join(d,f), os.path.relpath(os.path.join(d,f), src).replace(os.sep,'/')) for d,_,fs in os.walk(src) if '__pycache__' not in d for f in fs]; z.close()" (Join-Path $Root 'app') $zip
$sites = @(
    @{ rg = $RG.prod.name; name = $N.webIdc; region = $Labels.primary },
    @{ rg = $RG.dr.name; name = $N.webSea; region = $Labels.dr }
)
foreach ($s in $sites) {
    az webapp deploy -g $s.rg -n $s.name --src-path $zip --type zip --async true --track-status false -o none 2>&1 | Out-Null
    Az-Ok "deployment started: $($s.name)" | Out-Null
}
Start-Sleep -Seconds 45
foreach ($s in $sites) {
    $ok = $false
    for ($i = 0; $i -lt 60 -and -not $ok; $i++) {
        try {
            $w = Invoke-RestMethod -Uri "https://$($s.name).azurewebsites.net/api/admin/whoami" -TimeoutSec 30
            if ($w.region -eq $s.region) { $ok = $true; Log "$($s.name) is up: $($w.region) / $($w.db_label)" }
        } catch {}
        if (-not $ok) { Start-Sleep -Seconds 15 }
    }
    if (-not $ok) { Log "FAILED: $($s.name) did not answer within 15 minutes (the B1 plan can be slow; run this script again)" }
}
