@echo off
setlocal
cd /d "%~dp0.."

set "EXE=%CD%\dist\Muezza\Muezza.exe"
if not exist "%EXE%" (
  echo [!] Muezza.exe not found — run scripts\build.bat first.
  echo.
  pause
  exit /b 1
)

start "" "%EXE%"
endlocal
