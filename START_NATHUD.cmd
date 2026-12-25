@echo off
setlocal DisableDelayedExpansion
set "ROOT=%~dp0"
if not exist "%ROOT%NatHUD.exe" (
    echo NatHUD.exe not found next to this launcher.
    echo Build with: python -m PyInstaller --noconfirm NatHUD.spec
    exit /b 1
)
if not defined APPDATA (
    echo APPDATA is unavailable.
    exit /b 1
)
set "PROFILE=%APPDATA%\NatHUD\config.json"
if not exist "%PROFILE%" if exist "%ROOT%config.json" set "PROFILE=%ROOT%config.json"
start "NatHUD" "%ROOT%NatHUD.exe" --profile-config "%PROFILE%"
endlocal
