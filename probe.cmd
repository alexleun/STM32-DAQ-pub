@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\probe.ps1" %*
