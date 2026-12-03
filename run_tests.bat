@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" -m pip install -r backend\requirements-dev.txt --quiet --disable-pip-version-check
cd backend
"..\.venv\Scripts\python.exe" -m pytest -q
pause
