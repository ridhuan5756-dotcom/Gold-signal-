# Registers (or removes, with -Remove) the Windows task that keeps the paper-test scanner running.
# It starts at logon and is checked every 5 minutes; a second copy is never started.
# MetaTrader 5 needs a desktop, so after a VPS restart the user still has to log in once.
param([switch]$Remove, [string]$Models = 'C_SMC,D_ASIA', [string]$Styles = 'SCALPING')

$name = 'GoldSignalScanner'
if ($Remove) {
    Stop-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $name -Confirm:$false
    return
}
$root = Split-Path $PSScriptRoot -Parent
$pythonw = Join-Path (Split-Path (Get-Command python).Source) 'pythonw.exe'
$user = "$env:USERDOMAIN\$env:USERNAME"
$action = New-ScheduledTaskAction -Execute $pythonw -WorkingDirectory $root `
    -Argument "main.py scan --loop --paper --models $Models --styles $Styles"
$triggers = @(
    (New-ScheduledTaskTrigger -AtLogOn -User $user),
    (New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 5))
)
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
Register-ScheduledTask -TaskName $name -Action $action -Trigger $triggers -Principal $principal -Settings $settings `
    -Description 'Gold signal scanner (signal only, paper test)' -Force | Out-Null
Start-ScheduledTask -TaskName $name
Get-ScheduledTask -TaskName $name | Format-List TaskName, State
