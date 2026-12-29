@echo off
rem Ship's Mind - start this before or after SpaceEngine.
rem Options: --text (type instead of talking), --feel (only bass shakers), --list-mics
title Ship's Mind
cd /d "%~dp0"
set "SHIPSMIND_PYTHON=%~dp0python\python.exe"
if exist "%~dp0local.bat" call "%~dp0local.bat"
if not exist "%SHIPSMIND_PYTHON%" (echo Ship's Mind isn't set up yet. Run Install.bat first. & pause & exit /b 1)
"%SHIPSMIND_PYTHON%" -W ignore app\shipsmind.py %*
if errorlevel 1 pause
