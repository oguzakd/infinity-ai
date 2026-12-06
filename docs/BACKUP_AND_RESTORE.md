# Backup and restore

## Paths

Configure absolute `DATABASE_URL` and `REPORT_STORAGE_PATH` paths. Keep both outside the Flutter Web static directory and limit their ACLs to the application identity and administrators. Protect backups separately. The database runs in SQLite WAL mode; never copy only the main `.db` file while writes are active.

On Ubuntu, the Phase 06C script uses SQLite's online backup API, records checksums and migration revision, copies private reports, and retains local backup directories for 30 days. The timer is not installed until explicitly enabled. See [Linux deployment](DEPLOYMENT_LINUX.md) for backup installation and restore commands. Same-host backup does not replace encrypted off-host storage.

## Backup

On the Windows host, pass actual paths explicitly. The script creates a new destination only, invokes Python's `sqlite3.Connection.backup()` API, validates `PRAGMA integrity_check`, records `alembic_version`, and copies reports into a private subdirectory. A destination collision aborts rather than overwrites.

```powershell
.\deployment\windows\backup.ps1 `
  -DatabasePath 'C:\InfinityAI\data\infinity.db' `
  -ReportsPath 'C:\InfinityAI\reports' `
  -Destination 'D:\InfinityAI-backups\infinity-<timestamp>'
```

Secure the backup volume and apply an operator-approved retention policy. Store at least one protected copy separate from the VPS. The script does not encrypt a backup; use an approved encrypted storage volume or encryption process.

## Restore rehearsal

Restore is limited to new target paths. First verify the backup directory and manifest; then run with a unique empty destination. `-WhatIf` previews the final file write after all preconditions, but does not replace a restore rehearsal. Keep the live DB unchanged.

```powershell
.\deployment\windows\restore.ps1 `
  -BackupDirectory 'D:\InfinityAI-backups\infinity-<timestamp>' `
  -TargetDatabase 'C:\InfinityAI\restore-check\infinity.db' `
  -TargetReports 'C:\InfinityAI\restore-check\reports' `
  -ConfirmRestore
```

Verify the copied database integrity, `alembic current`, representative fictional records, report files/metadata, and authenticated download in an isolated test environment. Do not point production settings at restored data until operator review. Preserve current production files. The script never replaces an existing database or report path.

## Migration

For an existing database, stop the app, make and verify a backup, record current revision, apply reviewed Alembic migrations, run `alembic check`, check SQLite integrity, and re-verify data counts and report references. Never run the demo reset or seed command automatically. Fresh seeded demo databases must use a confirmed empty path.
