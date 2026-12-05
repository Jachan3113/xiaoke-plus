@echo off
rem One-step install: double-click this file. Options are passed through (-NoLines, -NoShortcut, -Check).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\install.ps1" %*
pause
