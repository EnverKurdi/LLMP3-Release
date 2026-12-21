@echo off
setlocal
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\install-windows.ps1" %*
set "LLMP3_RESULT=%ERRORLEVEL%"
if not "%LLMP3_RESULT%"=="0" pause
exit /b %LLMP3_RESULT%
