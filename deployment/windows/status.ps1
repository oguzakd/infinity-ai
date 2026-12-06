[CmdletBinding()]
param([string]$InstallRoot = 'C:\InfinityAI\app', [int]$Port = 8000)
$ErrorActionPreference = 'Stop'
$pidFile = Join-Path $InstallRoot 'logs\backend.pid'
$id = if (Test-Path $pidFile) { [int](Get-Content $pidFile -Raw) } else { $null }
$proc = if ($id) { Get-CimInstance Win32_Process -Filter "ProcessId=$id" -ErrorAction SilentlyContinue } else { $null }
$health = $null
try { $health = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/health" -TimeoutSec 3 } catch { }
[pscustomobject]@{ ProcessId = $id; ProcessCommand = if ($proc) { 'running' } else { 'stopped or unknown' }; MonitorTask = @(Get-ScheduledTask | Where-Object { $_.TaskName -like 'InfinityAI-Backend-*' } | Select-Object TaskName,State); MaintenancePaused = Test-Path (Join-Path $InstallRoot 'logs\backend.maintenance'); LocalHealth = if ($health) { $health.status } else { 'unavailable' }; PortListeners = @(Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue | Select-Object LocalAddress,LocalPort,OwningProcess) } | ConvertTo-Json -Depth 4
if (-not $health) { throw 'Backend health check failed.' }
