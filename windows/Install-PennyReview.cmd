@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Install-PennyReview.ps1"
if errorlevel 1 pause
