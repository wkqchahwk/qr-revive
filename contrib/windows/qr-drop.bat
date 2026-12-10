@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion
pushd "%~dp0..\.."
if "%~1"=="" (
  echo.
  echo  Drag a QR photo onto this file to recover it and open the link.
  echo.
  pause
  popd
  exit /b 1
)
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
if defined ALLOW (
  python -m qr_revive --open --allow-domain "!ALLOW!" "%~1"
) else (
  python -m qr_revive --open "%~1"
)
if errorlevel 1 pause
popd
