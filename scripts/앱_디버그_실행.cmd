@echo off
chcp 65001 >nul
title RunnersJeju flutter run
rem Double-click: adb reverse + flutter run on the USB-connected Android phone (flutter_run.ps1).
rem Start the dev server first. Keep this window open: r = hot reload, R = hot restart, q = quit.
rem -P options: this PC (AMD CPU) must build arm64 explicitly. Passed via -Rest so PowerShell
rem does not read -P as the script's -Port.
powershell -NoProfile -ExecutionPolicy Bypass -Command "& '%~dp0flutter_run.ps1' -Rest '-P','target-platform=android-arm64','-P','disable-abi-filtering=true'"
echo.
pause
