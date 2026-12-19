@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo [1/3] Python packages installing...
py -3 -m pip install -r requirements.txt
if errorlevel 1 (echo Package installation failed.& pause & exit /b 1)
echo [2/3] Chromium browser installing...
py -3 -m playwright install chromium
if errorlevel 1 (echo Browser installation failed.& pause & exit /b 1)
echo [3/3] Starting AutoSeller...
py -3 app.py
if errorlevel 1 pause
