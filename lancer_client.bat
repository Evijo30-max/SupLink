@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Client - SupLink (Sup'PTIC)
set SERVEUR=%1
if "%SERVEUR%"=="" set /p SERVEUR="Adresse IP du serveur (Entree = 127.0.0.1) : "
if "%SERVEUR%"=="" set SERVEUR=127.0.0.1
python client.py %SERVEUR%
pause
