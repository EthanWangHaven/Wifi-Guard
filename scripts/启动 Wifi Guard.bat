@echo off
cd /d "%~dp0.."
rem ============================================================
rem  双击启动 Wifi Guard 图形界面（不会弹出黑色命令行窗口）
rem  如果没有桌面图标，可右键本文件，发送到桌面快捷方式
rem ============================================================
where pyw >nul 2>nul
if %errorlevel%==0 (
    start "" pyw "src\wifi_auto_reconnect_gui.py"
    goto :eof
)
if exist "%LOCALAPPDATA%\Programs\Python\Python314\pythonw.exe" (
    start "" "%LOCALAPPDATA%\Programs\Python\Python314\pythonw.exe" "src\wifi_auto_reconnect_gui.py"
    goto :eof
)
start "" pythonw "src\wifi_auto_reconnect_gui.py"