@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Serveur - SupLink (Sup'PTIC)
echo Demarrage du serveur (Ctrl+C pour arreter)...
python serveur.py
pause
