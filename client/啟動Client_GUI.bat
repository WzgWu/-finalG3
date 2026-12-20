@echo off
chcp 65001 >nul
cd /d "%~dp0"
python client_gui.py
pause
