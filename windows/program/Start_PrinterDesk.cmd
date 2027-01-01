@echo off
setlocal
chcp 65001 >nul
title PrinterDesk v1.1
cd /d "%~dp0"
where py >nul 2>nul
if not errorlevel 1 (
    py -3 -c "import sys,sqlite3; assert sys.version_info >= (3,9)" >nul 2>nul
    if not errorlevel 1 (
        py -3 "%~dp0app.py"
        if errorlevel 1 pause
        exit /b
    )
)
where python >nul 2>nul
if not errorlevel 1 (
    python -c "import sys,sqlite3; assert sys.version_info >= (3,9)" >nul 2>nul
    if not errorlevel 1 (
        python "%~dp0app.py"
        if errorlevel 1 pause
        exit /b
    )
)
echo.
echo 需要 Python 3.9 或以上版本。无需安装其他库。
echo Python 下载安装到电脑后，再打开 PrinterDesk。
choice /C YN /N /M "打开 Python 官方下载页面？ [Y/N] "
if errorlevel 2 exit /b 1
start "" "https://www.python.org/downloads/windows/"
exit /b 1
