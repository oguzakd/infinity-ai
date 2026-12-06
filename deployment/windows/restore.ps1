[CmdletBinding(SupportsShouldProcess=$true, ConfirmImpact='High')]
param(
  [Parameter(Mandatory=$true)][string]$BackupDirectory,
  [Parameter(Mandatory=$true)][string]$TargetDatabase,
  [Parameter(Mandatory=$true)][string]$TargetReports,
  [switch]$ConfirmRestore
)
$ErrorActionPreference = 'Stop'
if (-not $ConfirmRestore) { throw 'Restore requires -ConfirmRestore and writes only to new, empty target paths.' }
$db = Join-Path $BackupDirectory 'infinity.sqlite3'
$reports = Join-Path $BackupDirectory 'reports'
$manifest = Join-Path $BackupDirectory 'backup-manifest.json'
if (-not (Test-Path $db) -or -not (Test-Path $manifest)) { throw 'Backup database or manifest is missing.' }
if ((Test-Path $TargetDatabase) -or (Test-Path $TargetReports)) { throw 'Restore target already exists; refusing to overwrite existing data.' }
$python = Get-Command py -ErrorAction SilentlyContinue
$pythonArgs = if ($python) { @('-3','-c') } else { @('-c') }
if (-not $python) { $python = Get-Command python -ErrorAction Stop }
$code = 'import sqlite3,sys; c=sqlite3.connect("file:"+sys.argv[1]+"?mode=ro", uri=True); v=c.execute("PRAGMA integrity_check").fetchone()[0]; print(v); sys.exit(0 if v=="ok" else 3);'
& $python.Source @pythonArgs $code $db
if ($LASTEXITCODE -ne 0) { throw 'Backup database integrity check failed.' }
if ($PSCmdlet.ShouldProcess($TargetDatabase, 'Restore verified database into a new path')) {
  New-Item -ItemType Directory -Path (Split-Path -Parent $TargetDatabase) -Force | Out-Null
  Copy-Item $db $TargetDatabase
  if (Test-Path $reports) {
    New-Item -ItemType Directory -Path $TargetReports -Force | Out-Null
    Get-ChildItem -Path $reports -Force | ForEach-Object { Copy-Item -Path $_.FullName -Destination $TargetReports -Recurse }
  }
  Write-Output 'Restored into new paths. Update the private environment file only after verifying paths and revision.'
}
