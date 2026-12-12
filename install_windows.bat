@echo off
rem Shop automation - Windows installer (runs install_windows.ps1)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install_windows.ps1"
