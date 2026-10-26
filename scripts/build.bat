@echo off
setlocal EnableExtensions
cd /d "%~dp0.."

set "ROOT=%CD%"
set "ICON=%ROOT%\assets\muezza.ico"
set "OUT=%ROOT%\dist"
set "ENTRY=%ROOT%\src\muezza\presentation\account_manager\main.py"
set "RC=0"

echo [*] Ensuring app icon exists...
uv run python -c "from muezza.presentation.account_manager.ui.theme import ensure_app_icon_file; ensure_app_icon_file()"
if errorlevel 1 set "RC=1" & goto end

echo [*] Syncing dev dependencies...
uv sync --group dev
if errorlevel 1 set "RC=1" & goto end

echo [*] Cleaning previous build artifacts...
if exist "%ROOT%\build" rmdir /s /q "%ROOT%\build"
if exist "%OUT%\Muezza.exe" del /f /q "%OUT%\Muezza.exe"
if exist "%OUT%\MuezzaSetup.exe" del /f /q "%OUT%\MuezzaSetup.exe"
if exist "%OUT%\exe" rmdir /s /q "%OUT%\exe"
if exist "%OUT%\.Muezza-new" rmdir /s /q "%OUT%\.Muezza-new"
if exist "%OUT%\.Muezza-old" rmdir /s /q "%OUT%\.Muezza-old"

rem Build next to the current app and swap at the end: deleting dist\Muezza up
rem front leaves a running (or just started) Muezza.exe without its _internal
rem folder ("Failed to load Python DLL").
echo [*] Building app folder (onedir)...
uv run pyinstaller ^
  --noconfirm ^
  --distpath "%OUT%\.Muezza-new" ^
  --workpath "%ROOT%\build\pyi-work" ^
  "%ROOT%\muezza.spec"
if errorlevel 1 set "RC=1" & goto end

echo [*] Removing build dir...
if exist "%ROOT%\build" rmdir /s /q "%ROOT%\build"

if not exist "%OUT%\.Muezza-new\Muezza\Muezza.exe" (
  echo [!] Build failed — Muezza\Muezza.exe not found.
  set "RC=1" & goto end
)

echo [*] Replacing the previous build...
if exist "%OUT%\Muezza" (
  move "%OUT%\Muezza" "%OUT%\.Muezza-old" >nul 2>&1
  if exist "%OUT%\Muezza" (
    echo [!] dist\Muezza is in use — close Muezza and run the build again.
    echo     The new build is in dist\.Muezza-new\Muezza; the old one is untouched.
    set "RC=1" & goto end
  )
)
move "%OUT%\.Muezza-new\Muezza" "%OUT%\Muezza" >nul
rmdir "%OUT%\.Muezza-new"
if exist "%OUT%\.Muezza-old" rmdir /s /q "%OUT%\.Muezza-old"

echo [*] Locating Inno Setup compiler (ISCC)...
set "ISCC="
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not defined ISCC (
  echo [!] ISCC.exe not found. Install Inno Setup 6: winget install JRSoftware.InnoSetup
  echo [!] The onedir folder is at %OUT%\Muezza — installer not built.
  set "RC=1" & goto end
)

echo [*] Reading app version...
set "APPVER="
for /f "usebackq delims=" %%V in (`uv run python -c "from muezza import __version__; print(__version__)"`) do set "APPVER=%%V"
if not defined APPVER set "APPVER=0.0"

echo [*] Compiling installer (v%APPVER%)...
"%ISCC%" /DMyAppVersion=%APPVER% "%ROOT%\installer\muezza.iss"
if errorlevel 1 set "RC=1" & goto end

echo.
if exist "%OUT%\MuezzaSetup.exe" (
  echo Built: %OUT%\MuezzaSetup.exe  ^(installs to Program Files\Muezza^)
) else (
  echo [!] Installer compile failed — MuezzaSetup.exe not found.
  set "RC=1"
)

:end
echo.
if not defined CI pause
endlocal & exit /b %RC%
