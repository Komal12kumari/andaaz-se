@echo off
rem Starts Andaaz Se on this computer: backend first, then the website, then your browser.
setlocal
cd /d "%~dp0"

where npm >nul 2>nul || (echo Node.js is not installed. Get it from https://nodejs.org and run this again. & pause & exit /b 1)

if not exist "backend\.venv\Scripts\python.exe" (
  echo First run: setting up the backend. This takes a few minutes.
  python -m venv backend\.venv || (echo Python 3.12 is not installed. Get it from https://python.org and run this again. & pause & exit /b 1)
  backend\.venv\Scripts\python -m pip install -r backend\requirements-dev.txt || (echo Could not install the backend packages. & pause & exit /b 1)
)
if not exist "frontend\node_modules" (
  echo First run: setting up the website. This takes a few minutes.
  pushd frontend
  call npm install || (echo Could not install the website packages. & popd & pause & exit /b 1)
  popd
)

echo 1. Starting the backend...
start "Andaaz Se - backend" /d "%~dp0backend" cmd /k ".venv\Scripts\python -m uvicorn app.main:app --reload --port 8000"

set tries=0
:wait_backend
curl -sf http://localhost:8000/api/v1/health >nul 2>nul && goto backend_ready
set /a tries+=1
if %tries% geq 60 (echo The backend did not start. Look at the "Andaaz Se - backend" window for the error. & pause & exit /b 1)
ping -n 2 127.0.0.1 >nul
goto wait_backend

:backend_ready
echo 2. Backend is ready. Starting the website...
start "Andaaz Se - website" /d "%~dp0frontend" cmd /k "npm run dev"

set tries=0
:wait_web
curl -sf http://localhost:3000 >nul 2>nul && goto web_ready
set /a tries+=1
if %tries% geq 120 (echo The website did not start. Look at the "Andaaz Se - website" window for the error. & pause & exit /b 1)
ping -n 2 127.0.0.1 >nul
goto wait_web

:web_ready
echo 3. Ready. Opening http://localhost:3000
if not defined NO_BROWSER start "" http://localhost:3000
echo.
echo To stop the app, close the two "Andaaz Se" windows.
