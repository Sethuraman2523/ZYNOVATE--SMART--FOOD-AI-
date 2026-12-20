<#
.SYNOPSIS
    Create a compressed PostgreSQL custom-format backup (.dump) using pg_dump.
.DESCRIPTION
    Reads database connection settings from backend/.env (never prints credentials).
#>
param(
    [string]$OutputDir = "backups",
    [string]$PgDumpPath = "C:\Program Files\PostgreSQL\18\bin\pg_dump.exe"
)

$ErrorActionPreference = "Stop"
$BackendDir = Split-Path -Parent $PSScriptRoot
Set-Location $BackendDir

if (-not (Test-Path $PgDumpPath)) {
    throw "pg_dump.exe not found at $PgDumpPath"
}

New-Item -ItemType Directory -Force -Path $OutputDir | Out-Null
$Timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
$BackupFile = Join-Path $OutputDir "zynovate_foodwise_$Timestamp.dump"

$PythonExe = Join-Path $BackendDir ".venv\Scripts\python.exe"
$DbUrl = & $PythonExe -c "from app.core.config import settings; print(settings.DATABASE_URL.replace('postgresql+psycopg://', 'postgresql://', 1))"

try {
    & $PgDumpPath --dbname="$DbUrl" --format=custom --no-owner --no-acl --file="$BackupFile"
    if ($LASTEXITCODE -ne 0) {
        throw "pg_dump exited with code $LASTEXITCODE"
    }
    Write-Host "Backup created successfully: $BackupFile"
} finally {
    $DbUrl = $null
}
