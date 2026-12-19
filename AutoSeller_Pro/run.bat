@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo [1/2] Python packages installing...
py -3 -m pip install -r requirements.txt
if errorlevel 1 (echo Package installation failed.& pause & exit /b 1)
echo [2/2] Starting AutoSeller...
py -3 app.py
if errorlevel 1 pause
