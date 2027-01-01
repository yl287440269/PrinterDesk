@echo off
setlocal
chcp 65001 >nul
title PrinterDesk setup
set "DEST=%LOCALAPPDATA%\PrinterDesk"
set "PROGRAM=%DEST%\program"
if not exist "%~dp0program\app.py" (
    echo 安装文件不完整。请先解压整个 ZIP。
    pause
    exit /b 1
)
echo.
echo ========== PrinterDesk v1.1 Windows 安装 ==========
echo 安装位置: "%PROGRAM%"
echo 数据位置: "%DEST%\data"
echo 不需要管理员权限。升级不会删除设备和历史数据。
echo 如果已运行旧版本，请先在系统设置退出程序。
echo.
choice /C YN /N /M "开始安装？ [Y/N] "
if errorlevel 2 exit /b 0
if not exist "%PROGRAM%" mkdir "%PROGRAM%"
xcopy "%~dp0program\*" "%PROGRAM%" /E /I /Y /Q >nul
if errorlevel 1 (
    echo 安装文件复制失败。
    pause
    exit /b 1
)
copy /Y "%~dp0Uninstall_PrinterDesk.cmd" "%DEST%\Uninstall_PrinterDesk.cmd" >nul
powershell.exe -NoProfile -Command "$ErrorActionPreference='Stop'; $w=New-Object -ComObject WScript.Shell; $root=Join-Path $env:LOCALAPPDATA 'PrinterDesk'; $target=Join-Path $root 'program\Start_PrinterDesk.cmd'; $desktop=[Environment]::GetFolderPath('DesktopDirectory'); $programs=[Environment]::GetFolderPath('Programs'); foreach($dir in @($desktop,$programs)){ if($dir){$link=$w.CreateShortcut((Join-Path $dir 'PrinterDesk.lnk')); $link.TargetPath=$target; $link.WorkingDirectory=(Join-Path $root 'program'); $link.Description='PrinterDesk SNMP printer management'; $link.Save()}}; if($programs){$link=$w.CreateShortcut((Join-Path $programs 'Uninstall PrinterDesk.lnk')); $link.TargetPath=(Join-Path $root 'Uninstall_PrinterDesk.cmd'); $link.Save()}"
if errorlevel 1 (
    echo 程序已复制，但快捷方式创建失败。可打开 "%PROGRAM%\Start_PrinterDesk.cmd"。
) else (
    echo 安装完成。桌面和开始菜单已创建 PrinterDesk 快捷方式。
)
echo.
choice /C YN /N /M "现在启动？ [Y/N] "
if errorlevel 2 exit /b 0
start "" "%PROGRAM%\Start_PrinterDesk.cmd"
exit /b 0
