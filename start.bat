@echo off
setlocal EnableExtensions
title DISCUTOX
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo DISCUTOX is not installed yet. Run setup.bat first.
  pause
  exit /b 1
)
if exist "data\discutox.pid" (
  ".venv\Scripts\python.exe" scripts\wait_health.py 2 >nul 2>nul
  if not errorlevel 1 (
    echo DISCUTOX is already running.
    goto open
  )
  del /q "data\discutox.pid" >nul 2>nul
)
rem Start SearXNG too if it was set up with Docker (ignored when Docker is absent)
where docker >nul 2>nul && if exist "infrastructure\searxng\.secret" (
  set /p SEARXNG_SECRET=<infrastructure\searxng\.secret
  docker compose up -d searxng >nul 2>nul
)
echo Starting DISCUTOX...
start "DISCUTOX server" /min ".venv\Scripts\python.exe" scripts\run.py
".venv\Scripts\python.exe" scripts\wait_health.py 45
if errorlevel 1 (
  echo.
  echo Troubleshooting:
  echo  - Is another program using port 8765? Set DISCUTOX_PORT in .env
  echo  - Look at the minimised "DISCUTOX server" window and data\discutox.log
  pause
  exit /b 1
)
:open
for /f "tokens=2 delims==" %%p in ('findstr /b "DISCUTOX_PORT=" .env 2^>nul') do set "DXPORT=%%p"
if not defined DXPORT set "DXPORT=8765"
start "" "http://127.0.0.1:%DXPORT%"
echo DISCUTOX is open in your browser. Close it any time with stop.bat
timeout /t 4 >nul
