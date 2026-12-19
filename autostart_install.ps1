# -*- coding: utf-8 -*-
"""开机自启（启动文件夹方案，不需要管理员、不受账号映射问题影响）。

用法：
    powershell -ExecutionPolicy Bypass -File autostart_install.ps1
撤销：
    powershell -ExecutionPolicy Bypass -File autostart_uninstall.ps1
"""
$dir  = Split-Path -Parent $MyInvocation.MyCommand.Path
$vbs  = Join-Path $dir "start_silent.vbs"
$name = "福商二课监控.vbs"
$startup = [Environment]::GetFolderPath("Startup")
$target  = Join-Path $startup $name

if (-not (Test-Path $vbs)) {
    Write-Host "找不到 start_silent.vbs" -ForegroundColor Red
    exit 1
}

Copy-Item -Path $vbs -Destination $target -Force
Write-Host "已安装到启动文件夹：" -ForegroundColor Green
Write-Host "  $target"
Write-Host ""
Write-Host "下次登录 Windows 会自动静默启动（无窗口）。"
Write-Host "想立刻验证效果：双击 start_silent.vbs，然后看 http://127.0.0.1:8765"
Write-Host "撤销：运行 autostart_uninstall.ps1"