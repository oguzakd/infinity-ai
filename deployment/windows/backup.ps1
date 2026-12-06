[CmdletBinding()]
param(
  [Parameter(Mandatory=$true)][string]$DatabasePath,
  [Parameter(Mandatory=$true)][string]$ReportsPath,
  [Parameter(Mandatory=$true)][string]$Destination
)
$ErrorActionPreference = 'Stop'
$db = (Resolve-Path $DatabasePath).Path
$reports = (Resolve-Path $ReportsPath).Path
if (Test-Path $Destination) { throw "Backup destination already exists; refusing to overwrite: $Destination" }
New-Item -ItemType Directory -Path $Destination -Force | Out-Null
$dbOut = Join-Path $Destination 'infinity.sqlite3'
$reportOut = Join-Path $Destination 'reports'
try {
  $python = Get-Command py -ErrorAction SilentlyContinue
  $pythonArgs = if ($python) { @('-3','-c') } else { @('-c') }
  if (-not $python) { $python = Get-Command python -ErrorAction Stop }
  $code = 'import sqlite3,sys; src=sqlite3.connect(sys.argv[1], timeout=30); dst=sqlite3.connect(sys.argv[2]); src.backup(dst); dst.commit(); check=dst.execute("PRAGMA integrity_check").fetchone()[0]; print(check); sys.exit(0 if check=="ok" else 3);'
  & $python.Source @pythonArgs $code $db $dbOut
  if ($LASTEXITCODE -ne 0) { throw 'SQLite online backup or integrity check failed.' }
  New-Item -ItemType Directory -Path $reportOut -Force | Out-Null
  Get-ChildItem -Path $reports -Force | ForEach-Object { Copy-Item -Path $_.FullName -Destination $reportOut -Recurse -Force }
  $revision = 'unknown'
  $probe = 'import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); r=c.execute("SELECT version_num FROM alembic_version").fetchone(); print(r[0] if r else "unknown")'
  $revision = (& $python.Source @pythonArgs $probe $db).Trim()
  [pscustomobject]@{CreatedUtc=[DateTime]::UtcNow.ToString('o'); Database='infinity.sqlite3'; DatabaseRevision=$revision; DatabaseIntegrity='ok'; ReportFiles=@(Get-ChildItem $reportOut -File -Recurse | ForEach-Object { $_.FullName.Substring($Destination.Length+1) })} | ConvertTo-Json -Depth 4 | Set-Content (Join-Path $Destination 'backup-manifest.json')
  Write-Output "Verified SQLite backup and report copy created at $Destination. Protect this directory as private data."
} catch { Remove-Item $Destination -Recurse -Force -ErrorAction SilentlyContinue; throw }
