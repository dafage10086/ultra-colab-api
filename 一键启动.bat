@echo off
chcp 65001 >nul
title Ultra Colab API - 官方算力一键转接口
cd /d "%~dp0"

echo ============================================================
echo   Ultra Colab API (仅限 Google AI Ultra 官方订阅用户)
echo   正在准备本地运行环境并启动控制台...
echo ============================================================

if exist "UltraColabAPI.exe" (
    start "" "UltraColabAPI.exe"
    exit /b 0
)

where python >nul 2>nul
if errorlevel 1 (
    echo [提示] 未检测到 Python 3.10+。请先从 https://www.python.org/downloads/ 安装 Python（勾选 Add to PATH），
    echo        或者直接到 GitHub Releases 下载免安装绿色版 UltraColabAPI.exe！
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/2] 首次运行：正在创建独立虚拟环境并安装依赖（约 30 秒）...
    python -m venv .venv
    ".venv\Scripts\python.exe" -m pip install -q -r requirements.txt
)

echo [2/2] 正在启动 Ultra Colab API 控制台...
".venv\Scripts\python.exe" -m app.main
pause
