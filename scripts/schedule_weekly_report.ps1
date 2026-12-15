# Registers (or removes, with -Remove) the Windows task that sends the forward report every Sunday 18:00 Malaysia time.
#
# Run it from a copy of the repo that stays put (not one you switch branches in). The task reads the recorder database
# read-only and takes the Telegram token from -EnvFile when it runs; nothing is copied.
#   .\scripts\schedule_weekly_report.ps1 -Database C:\path\to\data\forward_oa\gbi.db -EnvFile C:\path\to\main\.env
param(
    [switch]$Remove,
    [string]$Database = "",
    [string]$EnvFile = ""
)
$ErrorActionPreference = "Stop"

$name = 'GoldSignalWeeklyReport'
if ($Remove) {
    Unregister-ScheduledTask -TaskName $name -Confirm:$false
    return
}
if (-not (Test-Path -LiteralPath $Database)) { throw "-Database not found: $Database" }
if (-not (Test-Path -LiteralPath $EnvFile)) { throw "-EnvFile not found: $EnvFile" }
$Database = (Resolve-Path -LiteralPath $Database).Path
$EnvFile = (Resolve-Path -LiteralPath $EnvFile).Path
$root = Split-Path $PSScriptRoot -Parent

# Sunday 18:00 in Malaysia, expressed in this machine's clock
$malaysia = [TimeZoneInfo]::FindSystemTimeZoneById('Singapore Standard Time')
$today = [TimeZoneInfo]::ConvertTime([DateTime]::UtcNow, [TimeZoneInfo]::Utc, $malaysia).Date
$sunday = $today.AddDays((7 - [int]$today.DayOfWeek) % 7).AddHours(18)
$local = [TimeZoneInfo]::ConvertTime([DateTime]::SpecifyKind($sunday, 'Unspecified'), $malaysia, [TimeZoneInfo]::Local)

$pythonw = Join-Path (Split-Path (Get-Command python).Source) 'pythonw.exe'
$user = "$env:USERDOMAIN\$env:USERNAME"
$action = New-ScheduledTaskAction -Execute $pythonw -WorkingDirectory $root `
    -Argument "main.py forward-report --db `"$Database`" --env-file `"$EnvFile`" --send"
$trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek $local.DayOfWeek -At $local
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 10) `
    -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 15)
Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Principal $principal -Settings $settings `
    -Description 'Gold signal weekly forward report (paper test, read-only, Sunday 18:00 Malaysia)' -Force | Out-Null
Get-ScheduledTask -TaskName $name | Format-List TaskName, State
Get-ScheduledTaskInfo -TaskName $name | Format-List NextRunTime
