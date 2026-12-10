@echo off
chcp 65001 >nul
title RunnersJeju dev server
rem Double-click: start local DB + API in Docker (local_docker_start.ps1 up).
rem Docker Desktop must be running first.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0local_docker_start.ps1" up
echo.
pause
