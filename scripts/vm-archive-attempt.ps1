param([string]$Token, [string]$Archive)
# The attacker tries to destroy the immutable report archive with the stolen identity (data plane, private endpoint).
$h = @{ Authorization = "Bearer $Token"; 'x-ms-version' = '2023-11-03' }
$base = "https://$Archive.blob.core.windows.net/report-archive"
$list = Invoke-WebRequest -UseBasicParsing -Headers $h -Uri "$($base)?restype=container&comp=list&maxresults=5" -Method Get
[xml]$x = $list.Content.Substring($list.Content.IndexOf('<'))
$name = @($x.EnumerationResults.Blobs.Blob | ForEach-Object { $_.Name })[0]
$u = "$base/" + [Uri]::EscapeDataString($name).Replace('%2F', '/')
$out = @()
foreach ($op in 'DELETE', 'OVERWRITE') {
    try {
        if ($op -eq 'DELETE') { Invoke-WebRequest -UseBasicParsing -Headers $h -Uri $u -Method Delete | Out-Null }
        else { $ph = $h.Clone(); $ph['x-ms-blob-type'] = 'BlockBlob'; Invoke-WebRequest -UseBasicParsing -Headers $ph -Uri $u -Method Put -Body 'encrypted' -ContentType 'text/plain' | Out-Null }
        $out += "$op|SUCCEEDED|$name"
    } catch {
        $code = ''
        try { $code = $_.Exception.Response.Headers['x-ms-error-code'] } catch {}
        if (-not $code) { $code = $_.Exception.Message }
        $out += "$op|BLOCKED|$code"
    }
}
$out -join ';'
