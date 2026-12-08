@echo off
chcp 65001 > nul
cd /d "%~dp0"
echo ==========================================
echo   通知公告工作台
echo ==========================================
where python > nul 2> nul
if errorlevel 1 (
    echo [错误] 没有找到 python，请先安装 Python 3 并勾选 Add to PATH。
    pause
    exit /b 1
)
start "" http://127.0.0.1:8000
python app.py %*
pause
