@echo off
setlocal enabledelayedexpansion
title ZYNOVATE - FreshPulse AI Demo Launcher

echo ================================================================
echo   ZYNOVATE - FreshPulse AI
echo   Real-Time Dynamic Food Pricing ^& Surplus Clearance Engine
echo ================================================================
echo.

set "REPO_DIR=%~dp0"
cd /d "%REPO_DIR%"

set "PYTHON_EXE=%REPO_DIR%venv\Scripts\python.exe"
if not exist "%PYTHON_EXE%" (
    if exist "C:\Users\yuvas\zynovate-venv\Scripts\python.exe" (
        set "PYTHON_EXE=C:\Users\yuvas\zynovate-venv\Scripts\python.exe"
    ) else (
        where python >nul 2>nul
        if errorlevel 1 (
            echo [ERROR] Python was not found. Please install Python 3.11+ or create a virtual environment.
            pause
            exit /b 1
        )
        set "PYTHON_EXE=python"
    )
)

where npm >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Node.js / npm was not found. Please install Node.js 18+ to run the React frontend.
    pause
    exit /b 1
)

if not exist "node_modules" (
    echo [INFO] Installing frontend dependencies (npm ci)...
    call npm ci
    if errorlevel 1 (
        echo [ERROR] npm ci failed.
        pause
        exit /b 1
    )
)

echo [INFO] Using Python: %PYTHON_EXE%
echo [INFO] Starting ML ^& Dynamic Pricing Microservice on http://127.0.0.1:8001 ...
start "FreshPulse ML & Pricing (8001)" cmd /k ""%PYTHON_EXE%" -m uvicorn service_bridge:app --host 127.0.0.1 --port 8001"

timeout /t 3 /nobreak >nul

echo [INFO] Starting Shared FastAPI Backend (SQLite Local Demo Mode) on http://127.0.0.1:8000 ...
start "FreshPulse Backend (8000)" cmd /k ""%PYTHON_EXE%" backend\local_demo.py"

timeout /t 3 /nobreak >nul

echo [INFO] Starting React Frontend on http://127.0.0.1:5173 ...
start "FreshPulse Frontend (5173)" cmd /k "npm run dev -- --host 127.0.0.1 --port 5173"

echo.
echo ================================================================
echo   All services are launching:
echo   - Frontend Dashboard : http://127.0.0.1:5173
echo   - Backend API        : http://127.0.0.1:8000
echo   - Backend Swagger    : http://127.0.0.1:8000/docs
echo   - ML/Pricing Swagger : http://127.0.0.1:8001/docs
echo ================================================================
echo.
pause
