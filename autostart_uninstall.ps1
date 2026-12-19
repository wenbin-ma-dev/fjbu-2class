# -*- coding: utf-8 -*-
"""撤销开机自启。"""
$name    = "福商二课监控.vbs"
$startup = [Environment]::GetFolderPath("Startup")
$target  = Join-Path $startup $name

if (Test-Path $target) {
    Remove-Item $target -Force
    Write-Host "已移除：$target" -ForegroundColor Green
} else {
    Write-Host "启动文件夹里没有该文件" -ForegroundColor Yellow
}

# 顺手清掉可能残留的计划任务
$t = Get-ScheduledTask -TaskName "福商二课监控" -ErrorAction SilentlyContinue
if ($t) {
    Unregister-ScheduledTask -TaskName "福商二课监控" -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "已删除计划任务"
}