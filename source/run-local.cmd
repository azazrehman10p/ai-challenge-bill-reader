@echo off
setlocal
cd /d "%~dp0"

set "PY="
for %%v in (3.12 3.13 3.14) do if not defined PY (py -%%v -c "" >nul 2>nul && set "PY=py -%%v")
if not defined PY (python -c "import sys; sys.exit(not (3, 12) <= sys.version_info[:2] <= (3, 14))" >nul 2>nul && set "PY=python")
if not defined PY (
  echo Python 3.12, 3.13 or 3.14 is required. Install it with:
  echo     winget install Python.Python.3.12
  echo then open a new terminal and run this file again.
  goto :fail
)
where npm >nul 2>nul || (echo Node.js is required: winget install OpenJS.NodeJS.LTS & goto :fail)
echo Using %PY%

if not exist .env copy .env.example .env >nul

cd backend
if not exist .venv\Scripts\python.exe (%PY% -m venv .venv || goto :fail)
echo Installing Python packages. The first run downloads several hundred MB and can take a while...
.venv\Scripts\python -m pip install --disable-pip-version-check --progress-bar on -r requirements.txt || goto :fail

cd ..\frontend
if not exist node_modules (echo Installing frontend packages... & call npm ci || goto :fail)

start "Bill Reader API" /d "%~dp0backend" cmd /k .venv\Scripts\python -m uvicorn billreader.api:app --port 8000
start "Bill Reader UI" /d "%~dp0frontend" cmd /k npm run dev

echo.
echo Bill Reader is starting in two new windows. Open http://localhost:3000 when both are ready.
echo Add your API key to source\.env, or pick Claude Code in Settings.
exit /b 0

:fail
echo.
echo Setup failed. Fix the error above and run this file again.
pause
exit /b 1
