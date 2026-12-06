[CmdletBinding()]
param(
  [string]$InstallRoot = '',
  [ValidateSet('py','python')][string]$PythonCommand = 'py'
)
$ErrorActionPreference = 'Stop'
$sourceRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
if ([string]::IsNullOrWhiteSpace($InstallRoot)) { $InstallRoot = $sourceRoot }
$project = Join-Path $sourceRoot 'backend\pyproject.toml'
if (-not (Test-Path $project)) { throw "Backend project not found under release root: $sourceRoot" }
$resolvedInstall = (Resolve-Path $InstallRoot -ErrorAction Stop).Path
if ($resolvedInstall -ne $sourceRoot) {
  throw 'Extract this release into InstallRoot first. This script installs dependencies in that release and does not copy or replace source files.'
}
$py = Get-Command $PythonCommand -ErrorAction Stop
if ($PythonCommand -eq 'py') {
  $pythonMinor = $null
  foreach ($candidate in @('3.14','3.12','3.11')) {
    $version = & $py.Source "-$candidate" --version 2>&1
    if ($LASTEXITCODE -eq 0) { $pythonMinor = $candidate; break }
  }
  if (-not $pythonMinor) { throw 'Install a supported Python 3.14, 3.12, or 3.11 runtime side by side; Python 3.15 is not yet verified for this release.' }
}
else { $version = & $py.Source --version 2>&1 }
if ($version -notmatch 'Python 3\.(11|12|14)\.') { throw "Python 3.14, 3.12, or 3.11 required; found: $version. Python 3.15 is not yet verified for this release." }
$backend = Join-Path $sourceRoot 'backend'
$venv = Join-Path $backend '.venv'
if (-not (Test-Path $venv)) {
  if ($PythonCommand -eq 'py') { & $py.Source "-$pythonMinor" -m venv $venv }
  else { & $py.Source -m venv $venv }
  if ($LASTEXITCODE -ne 0) { throw 'Virtual environment creation failed.' }
}
$venvPython = Join-Path $venv 'Scripts\python.exe'
if (-not (Test-Path $venvPython)) { throw 'The backend virtual environment is incomplete.' }
& $venvPython -m pip install --disable-pip-version-check -e $backend
if ($LASTEXITCODE -ne 0) { throw 'Backend dependency installation failed.' }
Write-Output "Backend dependencies installed in $venv. Database migrations and seed were not run."
