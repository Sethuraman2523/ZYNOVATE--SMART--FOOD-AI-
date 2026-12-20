<#
.SYNOPSIS
    Safe, interactive PostgreSQL 18 setup script for Zynovate FoodWise AI backend.
.DESCRIPTION
    - Prompts securely for your existing PostgreSQL password (never hardcoded or logged).
    - Generates backend/.env from .env.example (only if .env does not exist, unless -OverwriteEnv is passed).
    - Creates zynovate_foodwise and zynovate_foodwise_test ONLY if they do not already exist (never drops DBs).
    - Runs Alembic upgrade head, seeds RBAC roles, and executes PostgreSQL-backed Pytest suite.
#>
param(
    [string]$PgUser = "postgres",
    [string]$PgHost = "localhost",
    [int]$PgPort = 5432,
    [string]$PsqlPath = "C:\Program Files\PostgreSQL\18\bin\psql.exe",
    [switch]$OverwriteEnv
)

$ErrorActionPreference = "Stop"
$BackendDir = Split-Path -Parent $PSScriptRoot
Set-Location $BackendDir

$PythonExe = Join-Path $BackendDir ".venv\Scripts\python.exe"
$AlembicExe = Join-Path $BackendDir ".venv\Scripts\alembic.exe"
$PytestExe = Join-Path $BackendDir ".venv\Scripts\pytest.exe"

if (-not (Test-Path $PsqlPath)) {
    throw "psql.exe not found at $PsqlPath. Pass -PsqlPath explicitly."
}

$SecurePwd = Read-Host -Prompt "Enter password for PostgreSQL user '$PgUser'" -AsSecureString
$Bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($SecurePwd)
try {
    $PlainPwd = [Runtime.InteropServices.Marshal]::PtrToStringAuto($Bstr)
    $env:PGPASSWORD = $PlainPwd

    Write-Host "1/6 Testing PostgreSQL connectivity..."
    & $PsqlPath -h $PgHost -p $PgPort -U $PgUser -d postgres -c "SELECT version();" -v ON_ERROR_STOP=1 | Out-Host

    Write-Host "2/6 Ensuring databases exist (non-destructive)..."
    foreach ($DbName in @("zynovate_foodwise", "zynovate_foodwise_test")) {
        $Exists = & $PsqlPath -h $PgHost -p $PgPort -U $PgUser -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='$DbName';"
        if ($Exists.Trim() -ne "1") {
            & $PsqlPath -h $PgHost -p $PgPort -U $PgUser -d postgres -c "CREATE DATABASE $DbName;" -v ON_ERROR_STOP=1 | Out-Host
            Write-Host "    Created database: $DbName"
        } else {
            Write-Host "    Database already exists: $DbName"
        }
    }

    $EnvPath = Join-Path $BackendDir ".env"
    if (-not (Test-Path $EnvPath) -or $OverwriteEnv) {
        Write-Host "3/6 Writing backend/.env from .env.example..."
        $EncodedPwd = $PlainPwd | & $PythonExe -c "import sys, urllib.parse; print(urllib.parse.quote(sys.stdin.read().rstrip('\r\n'), safe=''))"
        $JwtSecret = & $PythonExe -c "import secrets; print(secrets.token_urlsafe(48))"
        $Content = Get-Content (Join-Path $BackendDir ".env.example") -Raw
        $Content = $Content -replace 'postgresql\+psycopg://postgres:CHANGE_ME@localhost:5432/zynovate_foodwise_test', "postgresql+psycopg://${PgUser}:${EncodedPwd}@${PgHost}:${PgPort}/zynovate_foodwise_test"
        $Content = $Content -replace 'postgresql\+psycopg://postgres:CHANGE_ME@localhost:5432/zynovate_foodwise', "postgresql+psycopg://${PgUser}:${EncodedPwd}@${PgHost}:${PgPort}/zynovate_foodwise"
        $Content = $Content -replace 'CHANGE_ME_TO_A_LONG_RANDOM_SECRET_KEY_AT_LEAST_32_CHARS', $JwtSecret
        Set-Content -Path $EnvPath -Value $Content -Encoding UTF8 -NoNewline
        Write-Host "    Wrote backend/.env (excluded from Git via .gitignore)."
    } else {
        Write-Host "3/6 backend/.env already exists; leaving untouched (use -OverwriteEnv to regenerate)."
    }

    Write-Host "4/6 Running Alembic migrations (upgrade head)..."
    & $AlembicExe upgrade head | Out-Host

    Write-Host "5/6 Seeding RBAC roles..."
    & $PythonExe "scripts\seed_roles.py" | Out-Host

    Write-Host "6/6 Running PostgreSQL-backed Pytest suite..."
    Remove-Item Env:USE_SQLITE_FOR_UNIT_TESTS -ErrorAction SilentlyContinue
    & $PytestExe -v | Out-Host

    Write-Host "`nPostgreSQL 18 integration completed successfully."
} finally {
    Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($Bstr)
    $PlainPwd = $null
}
