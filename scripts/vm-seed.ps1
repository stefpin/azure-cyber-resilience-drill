$root = 'C:\EvidenceData'
New-Item -ItemType Directory -Force -Path "$root\Evidence\HW", "$root\Evidence\NHW", "$root\Evidence\ESG", "$root\Gateway" | Out-Null
Get-ChildItem $root -Recurse -File | Remove-Item -Force
$areas = 'Process Plant', 'Mine Operations', 'Laboratory', 'Workshop', 'Camp and Office', 'Water Treatment'
for ($i = 1; $i -le 40; $i++) {
    $a = $areas[$i % $areas.Count]
    $d = (Get-Date '2026-11-01').AddDays($i % 30).ToString('yyyy-MM-dd')
    $no = 'HW-2026-{0:D4}' -f (1000 + $i)
    "DEMO DATA - synthetic record for the Contoso recovery demo`r`nManifest: $no`r`nDate: $d`r`nArea: $a`r`nStatus: Verified" |
        Set-Content -Path "$root\Evidence\HW\Manifest-$no.txt"
    "DEMO DATA - synthetic record`r`nNHW log $i`r`nArea: $a`r`nDate: $d" | Set-Content -Path ("$root\Evidence\NHW\Log-NHW-{0:D4}.txt" -f $i)
}
for ($m = 1; $m -le 12; $m++) { "DEMO DATA - ESG monthly evidence pack $m" | Set-Content -Path ("$root\Evidence\ESG\ESG-Pack-2026-{0:D2}.txt" -f $m) }
'Gateway configuration (demo data gateway host)' | Set-Content -Path "$root\Gateway\gateway-config.txt"
Get-ChildItem $root -Recurse -Filter '*.locked' | Remove-Item -Force -ErrorAction SilentlyContinue
Remove-Item "$root\README-RESTORE-FILES.txt" -ErrorAction SilentlyContinue
$n = (Get-ChildItem $root -Recurse -File).Count
"seeded $n files in $root"
