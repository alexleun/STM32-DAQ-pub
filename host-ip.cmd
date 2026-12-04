@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\host-ip.ps1" %*
