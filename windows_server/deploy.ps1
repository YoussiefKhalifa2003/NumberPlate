# Puts the current code from the NumberPlate folder on the live desk (http://<this PC>:8766).
#
# The live desk runs from desk-live\ next to this file, so work in progress in the NumberPlate folder never reaches
# users until this runs. Code (app.py, src\, static\) is copied; data\, models\ and translated_files\ are junctions
# to the NumberPlate folder, so accounts, ownership requests, sales and models are always the same real files.
#
#   powershell -ExecutionPolicy Bypass -File deploy.ps1

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Repo = 'C:\Users\y.khalifa\Desktop\NumberPlate'
$Live = Join-Path $Root 'desk-live'
$Log = Join-Path $Root 'keepalive.log'

Copy-Item "$Repo\app.py", "$Repo\requirements.txt" $Live -Force
foreach ($d in 'src', 'static') {
    robocopy "$Repo\$d" "$Live\$d" /MIR /XD __pycache__ /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "copying $d failed (robocopy $LASTEXITCODE)" }
}
$commit = (git -C $Repo log -1 --format='%h %s' 2>$null)
Add-Content -Path $Log -Value "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')  deploy: $commit (+ working tree)" -Encoding UTF8

# Restart the desk; the keepalive task starts it again from desk-live within a minute.
$c = Get-NetTCPConnection -State Listen -LocalPort 8766 -ErrorAction SilentlyContinue | Select-Object -First 1
if ($c) { Stop-Process -Id $c.OwningProcess -Force }
$t0 = Get-Date
do {
    Start-Sleep -Seconds 3
    try { $ok = (Invoke-WebRequest http://127.0.0.1:8766/signin -UseBasicParsing -TimeoutSec 5).StatusCode -eq 200 } catch { $ok = $false }
} until ($ok -or ((Get-Date) - $t0).TotalSeconds -gt 150)
if ($ok) { Write-Output "deployed; desk answering after $([int]((Get-Date) - $t0).TotalSeconds)s" } else { Write-Output 'deployed, but the desk is not answering yet: see keepalive.log and desk.err.log' }
