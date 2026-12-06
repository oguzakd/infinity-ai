[CmdletBinding()]
param([string]$BaseUrl = 'http://127.0.0.1:8000', [switch]$ExternalHttps)
$ErrorActionPreference = 'Stop'
$uri = [uri]$BaseUrl
if ($ExternalHttps -and $uri.Scheme -ne 'https') { throw 'External health checks require HTTPS.' }
if (-not $ExternalHttps -and $uri.Host -notin @('127.0.0.1','localhost','::1')) { throw 'Local health check must use loopback.' }
$response = Invoke-RestMethod -Uri ($BaseUrl.TrimEnd('/') + '/health') -TimeoutSec 10
if ($response.status -ne 'ok') { throw 'Health endpoint returned an unexpected status.' }
Write-Output "Health check passed: $($uri.Scheme)://$($uri.Host)$($uri.AbsolutePath)"
