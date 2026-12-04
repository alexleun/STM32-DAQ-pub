@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\clean.ps1" %*
