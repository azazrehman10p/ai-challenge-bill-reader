@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>nul || (echo Python 3.12 is required: winget install Python.Python.3.12 & goto :fail)
where npm >nul 2>nul || (echo Node.js is required: winget install OpenJS.NodeJS.LTS & goto :fail)

if not exist .env copy .env.example .env >nul

cd backend
if not exist .venv (py -3.12 -m venv .venv || goto :fail)
.venv\Scripts\python -m pip install --disable-pip-version-check -q -r requirements.txt || goto :fail

cd ..\frontend
if not exist node_modules (call npm ci || goto :fail)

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
