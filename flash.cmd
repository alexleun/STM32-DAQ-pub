@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\flash.ps1" %*
