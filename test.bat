@echo off
rem Runs every check, in order, and stops at the first one that fails. Takes about 10 minutes.
rem Close the app first if start.bat is running.
setlocal
cd /d "%~dp0"

rem Temporary files stay on the same drive as the project, so a full C: drive doesn't break the tests.
rem Tests always run in demo mode, whatever .env says, so they never use a real API key.
set "APP_MODE=demo"
set "TEMP=%~dp0.test-tmp"
set "TMP=%~dp0.test-tmp"
if not exist "%TEMP%" mkdir "%TEMP%"

echo.
echo [1/5] Backend tests
pushd backend
.venv\Scripts\python -m pytest -q || goto failed
popd

pushd frontend
echo.
echo [2/5] Code style
call npm run lint || goto failed
echo.
echo [3/5] Types
call npm run typecheck || goto failed
echo.
echo [4/5] Browser tests
call npm run test:e2e -- --workers=2 --reporter=line || goto failed
echo.
rem Last on purpose: the browser tests build the site against a test server, and this puts the normal build back.
echo [5/5] Production build
call npm run build || goto failed
popd

rmdir /s /q "%~dp0.test-tmp" 2>nul
echo.
echo ALL CHECKS PASSED
if not defined NO_PAUSE pause
exit /b 0

:failed
echo.
echo A CHECK FAILED. The error is above.
if not defined NO_PAUSE pause
exit /b 1
