@echo off
chcp 65001 >nul
cd /d %~dp0
python push_text.py
echo.
echo ============================================
echo 已复制到剪贴板，去微信群里 Ctrl+V 粘贴即可
echo ============================================
pause