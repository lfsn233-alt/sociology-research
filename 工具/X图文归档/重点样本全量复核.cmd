@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set "X_FULL_REVIEW=1"
if not exist ".venv\Scripts\python.exe" (echo 请先运行安装环境.cmd & pause & exit /b 1)
.venv\Scripts\python.exe -u -X utf8 "本地归档窗口.py" %* >> "本地归档.log" 2>&1
if errorlevel 1 pause
