# Registers (or removes, with -Remove) the Windows task that keeps the two-profile forward recorder running.
# Like autostart.ps1: starts at logon, checked every 5 minutes, never a second copy.
#
# Run it from a copy of the repo that is used for recording only: it writes that copy's .env with the MT5 path and
# the database folder, and NO Telegram token, so the recorder cannot send anything.
# News: it reads the main scanner's calendar (data\calendar.csv beside -EnvFile) and never writes it, so keep the
# main scanner running. -Calendar overrides the path.
#   .\scripts\autostart_recorder.ps1 -DataDir C:\path\to\data -EnvFile C:\path\to\main\.env
param(
    [switch]$Remove,
    [string]$DataDir = "data\forward_oa",
    [string]$EnvFile = "",  # only GBI_MT5_PATH is read from it
    [string]$Calendar = ""  # news calendar downloaded by the main scanner
)
$ErrorActionPreference = "Stop"

$name = 'GoldSignalRecorder'
if ($Remove) {
    Stop-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $name -Confirm:$false
    return
}
$root = Split-Path $PSScriptRoot -Parent
$own = Join-Path $root ".env"
if ((Test-Path $own) -and (Get-Content $own | Where-Object { $_ -match '^\s*TELEGRAM_BOT_TOKEN\s*=\s*\S' })) {
    throw "$own has a Telegram token. Run the recorder from its own copy of the repo."
}
$mt5 = ""
if ($EnvFile -and (Test-Path $EnvFile)) {
    $line = Get-Content $EnvFile | Where-Object { $_ -match '^\s*GBI_MT5_PATH\s*=' } | Select-Object -First 1
    if ($line) { $mt5 = ($line -split '=', 2)[1].Trim().Trim('"') }
}
if (-not [IO.Path]::IsPathRooted($DataDir)) { $DataDir = Join-Path $root $DataDir }
New-Item -ItemType Directory -Force $DataDir | Out-Null
$db = Join-Path $DataDir "gbi.db"
if (-not $Calendar -and $EnvFile -and (Test-Path $EnvFile)) {
    $Calendar = Join-Path (Split-Path (Resolve-Path $EnvFile).Path -Parent) "data\calendar.csv"
}
$settingsLines = @("GBI_MT5_PATH=$mt5", "GBI_DB_PATH=$db")
if ($Calendar) { $settingsLines += "GBI_SHARED_CALENDAR=$Calendar" }
# written without a byte-order mark, which the .env reader would treat as part of the first name
[IO.File]::WriteAllLines($own, [string[]]$settingsLines)

$pythonw = Join-Path (Split-Path (Get-Command python).Source) 'pythonw.exe'
$user = "$env:USERDOMAIN\$env:USERNAME"
$action = New-ScheduledTaskAction -Execute $pythonw -WorkingDirectory $root `
    -Argument "main.py scan --loop --paper --interval 60 --models A_BBMA_OA --record A_BBMA,A_BBMA_OA,H_DONCHIAN,I_LDN_NY,J_MOMENTUM,K_PYRAMID"
$triggers = @(
    (New-ScheduledTaskTrigger -AtLogOn -User $user),
    (New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 5))
)
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
Register-ScheduledTask -TaskName $name -Action $action -Trigger $triggers -Principal $principal -Settings $settings `
    -Description 'Gold signal BBMA forward recorder (record only, no Telegram, no orders)' -Force | Out-Null
Start-ScheduledTask -TaskName $name
Get-ScheduledTask -TaskName $name | Format-List TaskName, State
