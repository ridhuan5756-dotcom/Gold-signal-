# Record both BBMA profiles side by side on live candles. Record only: no signal messages, no orders.
# Uses its own database, so it can run next to the normal scanner. Stop with Ctrl-C.
#   .\scripts\record_profiles.ps1
#   .\scripts\record_profiles.ps1 -DataDir C:\path\to\data -EnvFile C:\path\to\.env
param(
    [string]$DataDir = "data\forward_oa",
    [string]$EnvFile = ".env"   # only GBI_MT5_PATH is read from it
)

Set-Location (Split-Path -Parent $PSScriptRoot)
if (Test-Path $EnvFile) {
    $line = Get-Content $EnvFile | Where-Object { $_ -match '^\s*GBI_MT5_PATH\s*=' } | Select-Object -First 1
    if ($line) { $env:GBI_MT5_PATH = ($line -split '=', 2)[1].Trim().Trim('"') }
}
New-Item -ItemType Directory -Force $DataDir | Out-Null
$env:GBI_DB_PATH = Join-Path $DataDir "gbi.db"
python -u main.py scan --loop --paper --interval 60 --models A_BBMA_OA --record A_BBMA,A_BBMA_OA,H_DONCHIAN,I_LDN_NY,J_MOMENTUM,K_PYRAMID
