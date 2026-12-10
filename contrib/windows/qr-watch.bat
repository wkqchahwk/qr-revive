@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion
pushd "%~dp0..\.."
if "%~1"=="" (
  set "WATCHDIR=%USERPROFILE%\qr_inbox"
) else (
  set "WATCHDIR=%~1"
)
if not exist "%WATCHDIR%" mkdir "%WATCHDIR%"
python -c "import qr_revive" >nul 2>&1
if errorlevel 1 (
  echo  qr_revive is not installed. Run: python -m pip install -e .
  pause
  popd
  exit /b 1
)
set "ALLOW="
if exist "%~dp0allowlist.txt" (
  for /f "usebackq delims=" %%A in ("%~dp0allowlist.txt") do (
    set "ALLOW=%%A"
    goto :allow_ready
  )
)
:allow_ready
echo  Watching: %WATCHDIR%
echo  Start this first, then drop or save QR images into that folder.
echo  Recovered links open automatically.
if defined ALLOW (
  python -m qr_revive --watch "%WATCHDIR%" --open --allow-domain "!ALLOW!"
) else (
  python -m qr_revive --watch "%WATCHDIR%" --open
)
pause
popd
