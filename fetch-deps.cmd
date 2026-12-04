@echo off
rem Copy HAL/CMSIS/BSP/LwIP from the locally installed STM32CubeF7 package.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\fetch-deps.ps1" %*
if errorlevel 1 exit /b 1
