@echo off
rem 结束所有后台的 wifi_auto_reconnect 守护进程（界面窗口不受影响）
powershell -NoProfile -Command "$n=0; Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*' -and $_.CommandLine -like '*wifi_auto_reconnect.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; Write-Host ('已结束守护进程 PID=' + $_.ProcessId); $n++ }; if ($n -eq 0) { Write-Host '当前没有正在运行的守护进程' }"
timeout /t 2 >nul