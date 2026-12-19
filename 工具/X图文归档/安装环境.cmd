@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
python -m venv .venv || goto fail
.venv\Scripts\python -m pip install -r requirements.txt || goto fail
.venv\Scripts\python -X utf8 准备模型.py || goto fail
echo 安装完成
pause
exit /b 0
:fail
echo 安装失败，请检查以上信息
pause
exit /b 1
