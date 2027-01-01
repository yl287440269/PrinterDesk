@echo off
setlocal
chcp 65001 >nul
title PrinterDesk uninstall
set "DEST=%LOCALAPPDATA%\PrinterDesk"
echo 请先在 PrinterDesk 系统设置中点击退出。
echo 卸载只删除程序及快捷方式，保留 "%DEST%\data"。
choice /C YN /N /M "确认卸载？ [Y/N] "
if errorlevel 2 exit /b 0
powershell.exe -NoProfile -Command "$dirs=@([Environment]::GetFolderPath('DesktopDirectory'),[Environment]::GetFolderPath('Programs')); foreach($d in $dirs){if($d){foreach($name in @('PrinterDesk.lnk','Uninstall PrinterDesk.lnk')){$p=Join-Path $d $name; if(Test-Path -LiteralPath $p){Remove-Item -LiteralPath $p -ErrorAction Continue}}}}"
cd /d "%LOCALAPPDATA%"
if exist "%DEST%\program" rmdir /S /Q "%DEST%\program"
if exist "%DEST%\program" (
    echo 部分程序文件仍在使用中。退出程序后重试。
    pause
    exit /b 1
)
echo 已移除程序与快捷方式；数据库已保留。
pause
exit /b 0
