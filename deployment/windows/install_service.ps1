[CmdletBinding()]
param([string]$InstallRoot = 'C:\InfinityAI\app', [string]$TaskName = 'InfinityAI-Backend-AtStartup')
$ErrorActionPreference = 'Stop'
if (-not (Test-Path (Join-Path $InstallRoot 'backend\.venv\Scripts\python.exe'))) { throw 'Install backend dependencies before registering startup.' }
if (-not (Test-Path (Join-Path $InstallRoot 'backend\.env'))) { throw 'Create and protect backend\.env before registering startup.' }
$task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($task) {
  $taskArgs = ($task.Actions | Select-Object -First 1).Arguments
  if ($taskArgs -notlike "*$InstallRoot*") { throw "Task name '$TaskName' already targets a different release. Choose a unique task name; existing task was not changed." }
  Write-Output "Startup task already targets this release: $TaskName"
  return
}
$account = Read-Host 'Dedicated Windows service account (DOMAIN\user or .\user)'
if ([string]::IsNullOrWhiteSpace($account)) { throw 'A dedicated service account is required.' }
$secure = Read-Host 'Service account password (Task Scheduler stores it protected by Windows)' -AsSecureString
$bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try { $plain = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr) } finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
$script = Join-Path $PSScriptRoot 'monitor_backend.ps1'
$action = New-ScheduledTaskAction -Execute 'PowerShell.exe' -Argument "-NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File `"$script`" -InstallRoot `"$InstallRoot`""
$trigger = New-ScheduledTaskTrigger -AtStartup
$principal = New-ScheduledTaskPrincipal -UserId $account -LogonType Password -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Principal $principal -Settings $settings -User $account -Password $plain | Out-Null
$plain = $null
Start-ScheduledTask -TaskName $TaskName
Write-Output "Registered startup task $TaskName. Verify the account can read private configuration and write logs; no existing task was replaced."
