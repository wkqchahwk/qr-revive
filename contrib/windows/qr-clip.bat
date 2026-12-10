@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion
pushd "%~dp0..\.."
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
echo  Recovering the image on the clipboard...
if defined ALLOW (
  python -m qr_revive --clipboard --open --allow-domain "!ALLOW!"
) else (
  python -m qr_revive --clipboard --open
)
pause
popd
