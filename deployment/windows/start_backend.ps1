[CmdletBinding()]
param([string]$InstallRoot = 'C:\InfinityAI\app', [int]$Port = 8000)
$ErrorActionPreference = 'Stop'
$backend = Join-Path $InstallRoot 'backend'
$python = Join-Path $backend '.venv\Scripts\python.exe'
$envFile = Join-Path $backend '.env'
if (-not (Test-Path $python)) { throw 'Backend environment is missing. Run install_backend.ps1 first.' }
if (-not (Test-Path $envFile)) { throw "Private backend configuration is missing: $envFile" }
$settings = @{}
Get-Content $envFile | ForEach-Object {
  if ($_ -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$' -and $Matches[1] -notmatch '^#') { $settings[$Matches[1]] = $Matches[2].Trim().Trim('"').Trim("'") }
}
foreach ($name in @('JWT_SECRET_KEY','DEMO_USER_PASSWORD','LOCAL_DIAGNOSTICS_TOKEN','LOCAL_SHUTDOWN_TOKEN','DATABASE_URL','REPORT_STORAGE_PATH','CORS_ORIGINS','PUBLIC_FRONTEND_ORIGIN','PUBLIC_API_BASE_URL','TRUSTED_HOSTS','TRUSTED_PROXY_CIDRS','AI_PROVIDER','APP_ENV','DEMO_MODE','ZERO_COST_MODE','ALLOW_PAID_MODELS','TRACKERS_ENABLED')) {
  if (-not $settings.ContainsKey($name) -or [string]::IsNullOrWhiteSpace($settings[$name])) { throw "Required setting is missing: $name" }
}
if ($settings.JWT_SECRET_KEY.Length -lt 32 -or $settings.JWT_SECRET_KEY -match 'replace|change-me|example|development|placeholder') { throw 'JWT_SECRET_KEY must be a unique random secret of at least 32 characters.' }
if ($settings.DEMO_USER_PASSWORD.Length -lt 16 -or $settings.DEMO_USER_PASSWORD -match 'InfinityDemo2026|change-this|password|replace|placeholder') { throw 'DEMO_USER_PASSWORD must be a unique, non-default password of at least 16 characters.' }
if ($settings.LOCAL_DIAGNOSTICS_TOKEN.Length -lt 32 -or $settings.LOCAL_DIAGNOSTICS_TOKEN -match 'replace|change-me|example|development|placeholder') { throw 'LOCAL_DIAGNOSTICS_TOKEN must be a unique random secret of at least 32 characters.' }
$shutdownToken = $settings.LOCAL_SHUTDOWN_TOKEN
if ($shutdownToken.Length -lt 32 -or $shutdownToken -match 'replace|change-me|example|development|placeholder') { throw 'LOCAL_SHUTDOWN_TOKEN must be a unique random secret of at least 32 characters.' }
if ($settings.APP_ENV -ne 'production' -or $settings.DEMO_MODE -ne 'true' -or $settings.ZERO_COST_MODE -ne 'true' -or $settings.ALLOW_PAID_MODELS -ne 'false') { throw 'Use APP_ENV=production, DEMO_MODE=true, ZERO_COST_MODE=true, ALLOW_PAID_MODELS=false.' }
if ($settings.TRACKERS_ENABLED -notin @('true','false')) { throw 'TRACKERS_ENABLED must be explicitly true or false.' }
if ($settings.AI_PROVIDER -eq 'groq' -and [string]::IsNullOrWhiteSpace($settings.GROQ_API_KEY)) { throw 'The selected Groq provider requires its backend-only API key.' }
if ($settings.CORS_ORIGINS -match '(?i)localhost|127\.0\.0\.1|\.invalid|example') { throw 'Replace CORS_ORIGINS placeholders with the approved HTTPS frontend origin.' }
if ($settings.TRUSTED_HOSTS -match '(?i)\.invalid|example|\*') { throw 'Replace TRUSTED_HOSTS placeholders with the exact public hostname.' }
if ($settings.DATABASE_URL -notmatch '^sqlite:///([A-Za-z]:/)') { throw 'DATABASE_URL must use an absolute Windows SQLite path outside the release and Web directories.' }
if (-not [IO.Path]::IsPathRooted($settings.REPORT_STORAGE_PATH)) { throw 'REPORT_STORAGE_PATH must be an absolute private path outside the Web directory.' }
$releasePrefix = [IO.Path]::GetFullPath($InstallRoot).TrimEnd('\') + '\'
$databasePath = [IO.Path]::GetFullPath($settings.DATABASE_URL.Substring('sqlite:///'.Length).Replace('/','\'))
$reportsPath = [IO.Path]::GetFullPath($settings.REPORT_STORAGE_PATH)
if ($databasePath.StartsWith($releasePrefix,[StringComparison]::OrdinalIgnoreCase) -or $reportsPath.StartsWith($releasePrefix,[StringComparison]::OrdinalIgnoreCase)) { throw 'Database and report paths must be outside the replaceable release directory.' }
Push-Location $backend
try { $preflight = & $python -m app.operator_cli validate-deployment 2>&1 }
finally { Pop-Location }
if ($LASTEXITCODE -ne 0) { throw "Production configuration preflight failed. $($preflight -join ' ')" }
if (Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue) { throw "Port $Port already has a listener; inspect it instead of stopping or replacing it." }
$logs = Join-Path $InstallRoot 'logs'
New-Item -ItemType Directory -Path $logs -Force | Out-Null
$logConfig = Join-Path $PSScriptRoot 'logging.ini'
if (-not (Test-Path $logConfig)) { throw 'Bounded log configuration is missing from the release package.' }
$pidFile = Join-Path $logs 'backend.pid'
if (Test-Path $pidFile) {
  $oldPid = [int](Get-Content $pidFile -Raw)
  $old = Get-Process -Id $oldPid -ErrorAction SilentlyContinue
  if ($old) { throw "Recorded backend process $oldPid is already running." }
  Remove-Item $pidFile -Force
}
$proc = Start-Process -FilePath $python -ArgumentList @('-m','app.run_backend','--port',"$Port",'--log-config',$logConfig) -WorkingDirectory $backend -RedirectStandardOutput (Join-Path $logs 'launcher.stdout.log') -RedirectStandardError (Join-Path $logs 'launcher.stderr.log') -PassThru -WindowStyle Hidden
$proc.Id | Set-Content -Path $pidFile -NoNewline
$healthy = $false
for ($i=0; $i -lt 20; $i++) {
  Start-Sleep -Seconds 1
  try { $response = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/health" -TimeoutSec 2; if ($response.status -eq 'ok') { $healthy = $true; break } } catch { }
  if (-not (Get-Process -Id $proc.Id -ErrorAction SilentlyContinue)) { break }
}
if (-not $healthy) { throw "Backend failed its local health check. Process ID is $($proc.Id); inspect bounded logs in $logs." }
Remove-Item (Join-Path $logs 'backend.maintenance') -Force -ErrorAction SilentlyContinue
Write-Output "Infinity AI backend healthy on loopback port $Port (PID $($proc.Id)); one worker, reload disabled, production preflight passed."
