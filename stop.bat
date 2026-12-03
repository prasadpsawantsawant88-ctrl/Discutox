@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" scripts\stop.py
) else (
  taskkill /FI "WINDOWTITLE eq DISCUTOX server*" /T /F >nul 2>nul
)
where docker >nul 2>nul && docker compose stop searxng >nul 2>nul
echo Done.
timeout /t 2 >nul
