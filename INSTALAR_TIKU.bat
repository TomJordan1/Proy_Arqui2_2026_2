@echo off
setlocal
set "PSModulePath=%SystemRoot%\System32\WindowsPowerShell\v1.0\Modules"
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\tiku.ps1" -Accion preparar
set "tikuExit=%errorlevel%"
if not "%tikuExit%"=="0" echo No se completo el proceso. Consulta el mensaje y el registro indicados arriba.
echo.
pause
exit /b %tikuExit%
