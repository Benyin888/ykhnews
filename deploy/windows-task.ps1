﻿# Windows Server / 常开 Windows 机器的定时构建任务
#
#   以管理员身份运行 PowerShell：
#     .\windows-task.ps1
#     .\windows-task.ps1 -Time 07:10 -Interval daily
#
# 建完之后：
#   查看任务    Get-ScheduledTask -TaskName SortwaterBuild
#   立刻跑一次  Start-ScheduledTask -TaskName SortwaterBuild
#   删除任务    Unregister-ScheduledTask -TaskName SortwaterBuild -Confirm:$false
#
# 构建产物默认写到 .\site，用 IIS 或 nginx for Windows 指过去就行。

param(
    [string]$Time = "07:10",
    [ValidateSet("daily", "every6h")] [string]$Interval = "daily",
    [string]$OutDir = ""
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
if (-not $OutDir) { $OutDir = Join-Path $root "site" }

$python = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $python) {
    $python = Join-Path $env:USERPROFILE ".dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
}
if (-not (Test-Path $python)) {
    throw "找不到 Python，请先安装 Python 3.8+ 或修改本脚本里的 `$python 路径"
}

$build = Join-Path $root "build_static.py"
$action = New-ScheduledTaskAction -Execute $python `
    -Argument "`"$build`" --out `"$OutDir`" --min-sources 3" `
    -WorkingDirectory $root

if ($Interval -eq "every6h") {
    $trigger = New-ScheduledTaskTrigger -Daily -At $Time `
        -DaysInterval 1
    $trigger.Repetition = (New-ScheduledTaskTrigger -Once -At $Time `
        -RepetitionInterval (New-TimeSpan -Hours 6) -RepetitionDuration (New-TimeSpan -Days 1)).Repetition
} else {
    $trigger = New-ScheduledTaskTrigger -Daily -At $Time
}

$settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -DontStopOnIdleEnd `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 20) `
    -MultipleInstances IgnoreNew

$principal = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Highest

Register-ScheduledTask -TaskName "SortwaterBuild" `
    -Action $action -Trigger $trigger -Settings $settings -Principal $principal `
    -Description "定时抓取美国新闻源并重建 SORTWATER 静态站" -Force | Out-Null

Write-Host "已注册计划任务 SortwaterBuild" -ForegroundColor Green
Write-Host "  时间:   $Time ($Interval)"
Write-Host "  输出:   $OutDir"
Write-Host "  立即跑: Start-ScheduledTask -TaskName SortwaterBuild"
