@echo off
setlocal EnableExtensions EnableDelayedExpansion
title DISCUTOX setup
cd /d "%~dp0"
echo.
echo  ==========================================
echo    DISCUTOX setup  (safe to run again)
echo  ==========================================
echo.

rem ---------- 1. Python 3.11+ ----------
set "PY="
where py >nul 2>nul && (
  for %%V in (3.13 3.12 3.11) do (
    if not defined PY ( py -%%V -c "import sys" >nul 2>nul && set "PY=py -%%V" )
  )
)
if not defined PY (
  where python >nul 2>nul && (
    python -c "import sys; sys.exit(0 if sys.version_info >= (3,11) else 1)" >nul 2>nul && set "PY=python"
  )
)
if not defined PY (
  echo [!!] Python 3.11 or newer was not found.
  echo      Install it from https://www.python.org/downloads/  ^(tick "Add python.exe to PATH"^)
  echo      or run:  winget install Python.Python.3.12
  echo      Then run setup.bat again.
  pause
  exit /b 1
)
for /f "delims=" %%v in ('%PY% -c "import sys; print(sys.version.split()[0])"') do echo [ok] Python %%v

rem ---------- 2. Virtual environment ----------
if not exist ".venv\Scripts\python.exe" (
  echo [..] Creating virtual environment in .venv
  %PY% -m venv .venv || ( echo [!!] Could not create the virtual environment. & pause & exit /b 1 )
)
set "VPY=.venv\Scripts\python.exe"
echo [..] Installing Python packages (first run takes a few minutes)
"%VPY%" -m pip install --upgrade pip --quiet --disable-pip-version-check
"%VPY%" -m pip install -r backend\requirements.txt --quiet --disable-pip-version-check
if errorlevel 1 (
  echo [!!] Package installation failed. Check your internet connection and run setup.bat again.
  pause
  exit /b 1
)
echo [ok] Python packages installed

rem ---------- 3. Frontend ----------
if exist "frontend\out\index.html" (
  echo [ok] Frontend is pre-built ^(Node.js not required^)
) else (
  where npm >nul 2>nul
  if errorlevel 1 (
    echo [!!] The frontend build is missing and Node.js is not installed.
    echo      Install Node.js 18+ from https://nodejs.org and run setup.bat again.
  ) else (
    echo [..] Building the frontend
    pushd frontend
    call npm ci --no-audit --no-fund && call npm run build
    popd
  )
)

rem ---------- 4. Configuration ----------
if not exist ".env" (
  copy /y ".env.example" ".env" >nul
  echo [ok] Created .env from .env.example
)
echo.
"%VPY%" scripts\configure_key.py
echo.

rem ---------- 5. Database, prompt and model registries ----------
"%VPY%" scripts\init_check.py
if errorlevel 1 ( echo [!!] Configuration check failed - see messages above. & pause & exit /b 1 )

rem ---------- 6. Optional SearXNG ----------
echo.
where docker >nul 2>nul
if errorlevel 1 (
  echo [i] Docker not found. DISCUTOX will use the built-in DDGS search provider.
  echo     Optional: install Docker Desktop and run "docker compose up -d searxng" for self-hosted search.
) else (
  set /p START_SX="Start the optional self-hosted SearXNG search engine with Docker now? [y/N] "
  if /i "!START_SX!"=="y" (
    if not exist "infrastructure\searxng\.secret" (
      "%VPY%" -c "import secrets;open('infrastructure/searxng/.secret','w').write(secrets.token_hex(24))"
    )
    set /p SEARXNG_SECRET=<infrastructure\searxng\.secret
    docker compose up -d searxng && echo [ok] SearXNG running at http://127.0.0.1:8888
  )
)

echo.
echo  Setup complete. Run start.bat to launch DISCUTOX.
echo.
pause
