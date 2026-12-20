<#
.SYNOPSIS
    Restore a PostgreSQL custom-format backup (.dump) using pg_restore.
.DESCRIPTION
    Requires explicit confirmation before restoring into any target database.
#>
param(
    [Parameter(Mandatory = $true)]
    [string]$BackupFile,
    [Parameter(Mandatory = $true)]
    [string]$TargetDatabaseUrl,
    [string]$PgRestorePath = "C:\Program Files\PostgreSQL\18\bin\pg_restore.exe",
    [switch]$ConfirmRestore
)

$ErrorActionPreference = "Stop"
if (-not (Test-Path $BackupFile)) {
    throw "Backup file not found: $BackupFile"
}
if (-not (Test-Path $PgRestorePath)) {
    throw "pg_restore.exe not found at $PgRestorePath"
}
if (-not $ConfirmRestore) {
    throw "Refusing to restore without explicit -ConfirmRestore flag."
}

$LibpqUrl = $TargetDatabaseUrl -replace '^postgresql\+psycopg://', 'postgresql://'
& $PgRestorePath --dbname="$LibpqUrl" --no-owner --no-acl --exit-on-error "$BackupFile"
if ($LASTEXITCODE -ne 0) {
    throw "pg_restore exited with code $LASTEXITCODE"
}
Write-Host "Restore completed from: $BackupFile"
