[CmdletBinding(SupportsShouldProcess=$true, ConfirmImpact='Medium')]
param([string]$InstallRoot = 'C:\InfinityAI\app', [int]$Port = 8000)
$ErrorActionPreference = 'Stop'
$logs = Join-Path $InstallRoot 'logs'
New-Item -ItemType Directory -Path $logs -Force | Out-Null
$pauseFile = Join-Path $logs 'backend.maintenance'
if (-not $PSCmdlet.ShouldProcess($InstallRoot, 'Pause monitor and gracefully stop verified backend')) { return }
Set-Content -Path $pauseFile -Value 'Maintenance stop requested.'
$pidFile = Join-Path $logs 'backend.pid'
if (-not (Test-Path $pidFile)) { Write-Output 'No backend PID file; monitor is paused and nothing needed stopping.'; return }
$id = [int](Get-Content $pidFile -Raw)
$proc = Get-CimInstance Win32_Process -Filter "ProcessId=$id" -ErrorAction SilentlyContinue
if (-not $proc) { Remove-Item $pidFile -Force; Write-Output 'Recorded backend process was already stopped.'; return }
if ($proc.CommandLine -notmatch 'app\.run_backend') { throw "PID $id no longer identifies the Infinity AI runner; refusing to stop it." }

$envFile = Join-Path $InstallRoot 'backend\.env'
if (-not (Test-Path $envFile)) { throw "Private backend configuration is missing: $envFile" }
$token = $null
Get-Content $envFile | ForEach-Object {
  if ($_ -match '^\s*LOCAL_SHUTDOWN_TOKEN\s*=(.*)$') { $token = $Matches[1].Trim().Trim('"').Trim("'") }
}
if ([string]::IsNullOrWhiteSpace($token) -or $token.Length -lt 32) { throw 'A private LOCAL_SHUTDOWN_TOKEN is required for graceful shutdown.' }

$gracefulAccepted = $false
try {
  $response = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:$Port/internal/maintenance/shutdown" `
    -Headers @{ 'X-Local-Shutdown-Token' = $token } -TimeoutSec 5
  $gracefulAccepted = $response.status -eq 'shutdown_requested'
} catch {
  if ($_.Exception.Response) { throw 'The backend rejected its local graceful shutdown request; process was left running.' }
  # A connection can close after Uvicorn accepts the request. Verify the same PID below.
}
if (-not $gracefulAccepted) {
  try { Wait-Process -Id $id -Timeout 23 -ErrorAction Stop } catch { }
}
$stillRunning = Get-CimInstance Win32_Process -Filter "ProcessId=$id" -ErrorAction SilentlyContinue
if ($stillRunning) {
  if ($stillRunning.CommandLine -notmatch 'app\.run_backend') { throw "PID $id changed identity during shutdown; refusing to terminate it." }
  if (-not $gracefulAccepted) { throw 'Graceful shutdown could not be confirmed; verified backend was left running for operator review.' }
  try { Wait-Process -Id $id -Timeout 23 -ErrorAction Stop }
  catch {
    $stillRunning = Get-CimInstance Win32_Process -Filter "ProcessId=$id" -ErrorAction SilentlyContinue
    if ($stillRunning -and $stillRunning.CommandLine -match 'app\.run_backend') {
      Stop-Process -Id $id -Force -ErrorAction Stop
      Write-Output 'Graceful shutdown timed out; the verified backend runner was force-stopped after the bounded drain.'
    }
  }
}
Remove-Item $pidFile -Force -ErrorAction SilentlyContinue
Write-Output 'Infinity AI backend stopped; monitor remains paused.'
