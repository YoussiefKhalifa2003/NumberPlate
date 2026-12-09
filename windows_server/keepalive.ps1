# Keeps the plates desk, PlateWatch and Ollama running, all the time.
#
# Started at logon by the scheduled task "Plates servers" (see install.ps1). Every minute it checks each one and
# starts whatever is not answering. A server that holds its port but stops answering for 3 checks in a row is
# restarted. Everything it does goes to keepalive.log next to this file.
#
#   Desk        http://<this PC>:8766   (0.0.0.0, so the network link works; Plate AI on the plate-ai model)
#   PlateWatch  http://127.0.0.1:8790   (the marketplace agents; the desk reads it on this PC)
#   Ollama      http://127.0.0.1:11434  (the model behind Plate AI)

$ErrorActionPreference = 'Continue'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Log = Join-Path $Root 'keepalive.log'
$Py = 'C:\Users\y.khalifa\AppData\Local\Programs\Python\Python312\python.exe'
$DeskDir = Join-Path $Root 'desk-live'   # the live copy; deploy.ps1 refreshes it from Desktop\NumberPlate
$PwDir = 'C:\Users\y.khalifa\Desktop\PlateWatch'
$PwPy = Join-Path $PwDir '.venv\Scripts\python.exe'
$OllamaApp = 'C:\Users\y.khalifa\AppData\Local\Programs\Ollama\ollama app.exe'

function Write-Log([string]$msg) {
    $line = "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')  $msg"
    Add-Content -Path $Log -Value $line -Encoding UTF8
    # keep the log small: the last 2,000 lines
    if ((Get-Item $Log).Length -gt 400KB) { (Get-Content $Log -Tail 2000) | Set-Content $Log -Encoding UTF8 }
}

# Up = answers HTTP at all (a 401 sign-in answer counts: the server is alive).
function Test-Up([string]$url) {
    try {
        $r = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 10
        return ($r.StatusCode -lt 500)
    } catch {
        $resp = $_.Exception.Response
        if ($resp -and [int]$resp.StatusCode -lt 500) { return $true }
        return $false
    }
}

function Get-Listener([int]$port) {
    $c = Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($c) { return $c.OwningProcess } else { return $null }
}

$Services = @(
    @{
        Name  = 'Ollama'; Port = 11434; Url = 'http://127.0.0.1:11434/api/tags'
        Start = { Start-Process -FilePath $OllamaApp -WindowStyle Hidden -PassThru }
    },
    @{
        Name  = 'PlateWatch'; Port = 8790; Url = 'http://127.0.0.1:8790/api/health'
        Start = {
            Start-Process -FilePath $PwPy -ArgumentList '-m', 'platewatch', '--port', '8790', '--no-browser' `
                -WorkingDirectory $PwDir -WindowStyle Hidden -PassThru `
                -RedirectStandardOutput (Join-Path $Root 'platewatch.out.log') -RedirectStandardError (Join-Path $Root 'platewatch.err.log')
        }
    },
    @{
        Name  = 'Desk'; Port = 8766; Url = 'http://127.0.0.1:8766/signin'
        Start = {
            $env:ASSISTANT_LLM = 'ollama'
            $env:ASSISTANT_MODEL = 'plate-ai'
            $env:PYTHONIOENCODING = 'utf-8'
            Start-Process -FilePath $Py -ArgumentList '-m', 'uvicorn', 'app:app', '--host', '0.0.0.0', '--port', '8766' `
                -WorkingDirectory $DeskDir -WindowStyle Hidden -PassThru `
                -RedirectStandardOutput (Join-Path $Root 'desk.out.log') -RedirectStandardError (Join-Path $Root 'desk.err.log')
        }
    }
)

$Fails = @{}
$Starting = @{}   # when we last started it, and the process: while that process lives, give it 3 minutes to come up
$Proc = @{}
Write-Log 'keepalive started'

while ($true) {
    foreach ($s in $Services) {
        $name = $s.Name
        if (Test-Up $s.Url) {
            if ($Fails[$name]) { Write-Log "$name answering again" }
            $Fails[$name] = 0
            continue
        }
        $p = $Proc[$name]
        if ($p -and -not $p.HasExited -and $Starting[$name] -and ((Get-Date) - $Starting[$name]).TotalMinutes -lt 3) { continue }
        if ($p -and $p.HasExited) { Write-Log "$name stopped (exit $($p.ExitCode))"; $Proc[$name] = $null }
        $pid0 = Get-Listener $s.Port
        if ($pid0) {
            # holds the port but does not answer: give it 3 checks, then restart it
            $Fails[$name] = [int]$Fails[$name] + 1
            Write-Log "$name holds port $($s.Port) (pid $pid0) but is not answering ($($Fails[$name])/3)"
            if ($Fails[$name] -lt 3) { continue }
            Write-Log "$name restarting: stopping pid $pid0"
            Stop-Process -Id $pid0 -Force -ErrorAction SilentlyContinue
            Start-Sleep -Seconds 3
        }
        try {
            $Proc[$name] = & $s.Start
            $Starting[$name] = Get-Date
            $Fails[$name] = 0
            Write-Log "$name started"
        } catch {
            Write-Log "$name could not start: $($_.Exception.Message)"
        }
    }
    Start-Sleep -Seconds 60
}
