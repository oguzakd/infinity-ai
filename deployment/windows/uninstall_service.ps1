[CmdletBinding(SupportsShouldProcess=$true, ConfirmImpact='High')]
param([string]$InstallRoot = 'C:\InfinityAI\app', [string]$TaskName = 'InfinityAI-Backend-AtStartup')
$ErrorActionPreference = 'Stop'
$task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if (-not $task) { Write-Output "Task not present: $TaskName"; return }
if ($PSCmdlet.ShouldProcess($TaskName, 'Remove Infinity AI startup task')) {
  & (Join-Path $PSScriptRoot 'stop_backend.ps1') -InstallRoot $InstallRoot -Confirm:$false
  Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
  Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
  Write-Output "Removed scheduled task $TaskName; application files and data were not removed."
}
