[CmdletBinding()]
param([string]$InstallRoot = 'C:\InfinityAI\app', [int]$Port = 8000, [int]$IntervalSeconds = 15)
$ErrorActionPreference = 'Continue'
$logs = Join-Path $InstallRoot 'logs'
New-Item -ItemType Directory -Path $logs -Force | Out-Null
$pidFile = Join-Path $logs 'backend.pid'
$pauseFile = Join-Path $logs 'backend.maintenance'
$monitorLog = Join-Path $logs 'monitor.log'
$startScript = Join-Path $PSScriptRoot 'start_backend.ps1'
function Write-MonitorLog([string]$Message) {
  if (Test-Path $monitorLog -PathType Leaf) {
    $log = Get-Item $monitorLog
    if ($log.Length -gt 1048576) {
      Remove-Item ($monitorLog + '.3') -Force -ErrorAction SilentlyContinue
      Move-Item ($monitorLog + '.2') ($monitorLog + '.3') -Force -ErrorAction SilentlyContinue
      Move-Item ($monitorLog + '.1') ($monitorLog + '.2') -Force -ErrorAction SilentlyContinue
      Move-Item $monitorLog ($monitorLog + '.1') -Force
    }
  }
  Add-Content -Path $monitorLog -Value "$(Get-Date -Format o) $Message"
}
while ($true) {
  if (Test-Path $pauseFile) { Start-Sleep -Seconds $IntervalSeconds; continue }
  $backendProcess = $null
  if (Test-Path $pidFile) {
    $id = 0
    if ([int]::TryParse((Get-Content $pidFile -Raw).Trim(), [ref]$id)) {
      $backendProcess = Get-CimInstance Win32_Process -Filter "ProcessId=$id" -ErrorAction SilentlyContinue
      if ($backendProcess -and $backendProcess.CommandLine -notmatch 'app\.run_backend') {
        Write-MonitorLog "PID $id no longer identifies the expected backend command; monitoring paused."
        Start-Sleep -Seconds $IntervalSeconds
        continue
      }
    }
  }
  $healthy = $false
  try { $response = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/health" -TimeoutSec 3; $healthy = $response.status -eq 'ok' } catch { }
  if ($healthy) { Start-Sleep -Seconds $IntervalSeconds; continue }
  if ($backendProcess) {
    Write-MonitorLog "Backend PID $($backendProcess.ProcessId) is present but health is unavailable; no replacement was started."
    Start-Sleep -Seconds $IntervalSeconds
    continue
  }
  if (Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue) {
    Write-MonitorLog "Port $Port is occupied without a verified backend PID; refusing to stop or replace the listener."
    Start-Sleep -Seconds $IntervalSeconds
    continue
  }
  try {
    Write-MonitorLog 'Backend process is absent; attempting configured startup.'
    & $startScript -InstallRoot $InstallRoot -Port $Port | Out-Null
    if ($LASTEXITCODE -and $LASTEXITCODE -ne 0) { throw "Start script returned $LASTEXITCODE." }
    Write-MonitorLog 'Backend startup health check passed.'
  } catch { Write-MonitorLog "Backend start failed: $($_.Exception.Message)" }
  Start-Sleep -Seconds $IntervalSeconds
}
