@echo off
rem Copies the bass shaker plugin into SimHub. Close SimHub first.
set "ME=%~f0"
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process -Verb RunAs -FilePath $env:ME" & exit /b)
set "SIMHUB="
for /f "usebackq delims=" %%i in (`powershell -NoProfile -Command "$p=@(Get-ItemProperty 'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*','HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*' -ErrorAction SilentlyContinue | Where-Object InstallLocation | ForEach-Object InstallLocation) + ${env:ProgramFiles(x86)}+'\SimHub'; $p | Where-Object { Test-Path (Join-Path $_ 'SimHubWPF.exe') } | Select-Object -First 1"`) do set "SIMHUB=%%i"
if not defined SIMHUB (echo SimHub was not found on this PC. & pause & exit /b 1)
tasklist /fi "imagename eq SimHubWPF.exe" | find /i "SimHubWPF" >nul && (echo SimHub is running. Close it and start this again. & pause & exit /b 1)
copy /y "%~dp0plugin\ShipsMindHaptics.dll" "%SIMHUB%" && echo Installed in %SIMHUB%. Start SimHub and say yes to "Ship's Mind Haptics".
pause
