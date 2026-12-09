# Registers the "Plates servers" task: runs keepalive.ps1 at logon, hidden, for as long as you are logged in,
# and restarts it if it ever stops. Run once:  powershell -ExecutionPolicy Bypass -File install.ps1
# Remove it with:                               Unregister-ScheduledTask -TaskName 'Plates servers' -Confirm:$false

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Script = Join-Path $Root 'keepalive.ps1'
$User = "$env:USERDOMAIN\$env:USERNAME"

$action = New-ScheduledTaskAction -Execute 'powershell.exe' `
    -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$Script`"" -WorkingDirectory $Root
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $User
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 `
    -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries -StartWhenAvailable -DontStopOnIdleEnd
$principal = New-ScheduledTaskPrincipal -UserId $User -LogonType Interactive -RunLevel Limited

Register-ScheduledTask -TaskName 'Plates servers' -Action $action -Trigger $trigger -Settings $settings `
    -Principal $principal -Description 'Keeps the plates desk (8766), PlateWatch (8790) and Ollama running.' -Force | Out-Null
Write-Output "registered 'Plates servers' for $User"
