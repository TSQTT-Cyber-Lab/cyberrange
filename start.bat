@echo off
setlocal
title CyberRange Docker Server
cd /d "%~dp0"

echo ================================================
echo   CyberRange - Docker launcher
echo ================================================
echo.
echo This launcher runs the full Linux lab environment in Docker.
echo Web UI: http://localhost:8000
echo.

docker --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Docker was not found.
    echo Install and start Docker Desktop, then run this file again.
    pause
    exit /b 1
)

docker compose version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Docker Compose plugin was not found.
    echo Update Docker Desktop, then run this file again.
    pause
    exit /b 1
)

echo [1/4] Checking Docker Desktop engine...
docker info >nul 2>&1
if errorlevel 1 (
    echo Docker engine is not ready. Trying to start Docker Desktop...
    if exist "C:\Program Files\Docker\Docker\Docker Desktop.exe" (
        start "" "C:\Program Files\Docker\Docker\Docker Desktop.exe"
    )

    for /L %%i in (1,1,45) do (
        docker info >nul 2>&1
        if not errorlevel 1 goto docker_ready
        timeout /t 2 /nobreak >nul
    )

    echo.
    echo [ERROR] Docker Desktop did not become ready.
    echo Open Docker Desktop manually and wait until it says "Engine running".
    echo If it still fails, enable WSL/Virtual Machine Platform and restart Windows:
    echo   wsl --status
    echo   wsl --update
    echo   optionalfeatures.exe
    echo.
    pause
    exit /b 1
)

:docker_ready
echo [2/4] Building and starting CyberRange container...
docker compose up -d --build
if errorlevel 1 (
    echo.
    echo [ERROR] Docker failed to start CyberRange.
    echo Common causes:
    echo   - Docker Desktop engine is still not running.
    echo   - Port 8000 is already used by a local Python server.
    echo   - WSL/Virtual Machine Platform is disabled.
    echo Stop the old server or run: docker compose logs cyberrange
    pause
    exit /b 1
)

echo [3/4] Waiting for service health...
set READY=0
for /L %%i in (1,1,30) do (
    powershell -NoProfile -Command "try { $r = Invoke-WebRequest -UseBasicParsing 'http://localhost:8000/' -TimeoutSec 2; if ($r.StatusCode -eq 200) { exit 0 } else { exit 1 } } catch { exit 1 }" >nul 2>&1
    if not errorlevel 1 (
        set READY=1
        goto ready
    )
    timeout /t 2 /nobreak >nul
)

:ready
if "%READY%"=="0" (
    echo [WARN] Container started, but HTTP health check is not ready yet.
    echo Check logs with: docker compose logs -f cyberrange
) else (
    echo [4/4] CyberRange is ready.
)

echo.
echo Accounts:
echo   Instructor: admin / admin123
echo   Student   : sv001 / sv123
echo   Demo      : demo / demo
echo.
echo Open: http://localhost:8000
echo.
echo Useful commands:
echo   docker compose logs -f cyberrange
echo   docker compose down
echo.
pause
