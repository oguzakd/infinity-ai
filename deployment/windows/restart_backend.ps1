[CmdletBinding()]
param([string]$InstallRoot = 'C:\InfinityAI\app', [int]$Port = 8000)
$ErrorActionPreference = 'Stop'
& (Join-Path $PSScriptRoot 'stop_backend.ps1') -InstallRoot $InstallRoot -Port $Port
& (Join-Path $PSScriptRoot 'start_backend.ps1') -InstallRoot $InstallRoot -Port $Port
