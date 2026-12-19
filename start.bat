@echo off
chcp 65001 >nul
cd /d %~dp0
echo ============================================
echo   福商二课监控
echo ============================================
echo.

if not exist config.json (
  echo [错误] 找不到 config.json
  pause
  exit /b 1
)

echo 启动采集器（每分钟一次）...
start "二课采集器" cmd /k python -u monitor.py --loop

timeout /t 2 >nul

echo 启动面板 http://127.0.0.1:8765
start "二课面板" cmd /k python panel.py

timeout /t 2 >nul
start "" http://127.0.0.1:8765

echo.
echo 两个窗口都别关。关闭窗口即停止。
pause