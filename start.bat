@echo off
chcp 65001 >nul
title 番茄钟 Web 版
cd /d "%~dp0"

echo ================================
echo   番茄钟 Web 版 启动
echo ================================
echo.

:: 检查依赖
python -c "import flask" 2>nul
if errorlevel 1 (
    echo [提示] 未检测到 Flask，正在安装...
    pip install flask
    if errorlevel 1 (
        echo [错误] Flask 安装失败，请检查 pip 或网络
        pause
        exit /b 1
    )
    echo [信息] Flask 安装完成
) else (
    echo [信息] Flask 已安装
)

echo [信息] 服务器启动中...
echo.
python pomodoro_web\app.py
pause
