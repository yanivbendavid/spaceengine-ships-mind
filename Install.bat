@echo off
rem Ship's Mind - installer and updater. Safe to run again: finished steps are skipped.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
echo.
pause
