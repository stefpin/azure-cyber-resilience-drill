$root = 'C:\EvidenceData'
$f = @(Get-ChildItem $root -Recurse -File -ErrorAction SilentlyContinue)
$locked = @($f | Where-Object { $_.Extension -eq '.locked' }).Count
$note = Test-Path "$root\README-RESTORE-FILES.txt"
"{0} files, {1} encrypted, ransom note: {2}" -f $f.Count, $locked, $(if ($note) { 'yes' } else { 'no' })
