@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Tests reseau
set SERVEUR=%1
if "%SERVEUR%"=="" set SERVEUR=127.0.0.1
echo Le serveur doit deja etre lance (lancer_serveur.bat).
python test_clients.py %SERVEUR% 10
pause
