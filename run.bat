@echo off
chcp 65001 >nul
title 面试模拟助手

echo 正在检查并安装依赖...
pip install -r "%~dp0requirements.txt" -q --disable-pip-version-check

echo 启动中...
python "%~dp0app.py"

pause
