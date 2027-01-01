@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
echo 本脚本使用本机 Python 构建独立 Windows EXE。
echo 将联网从 Python 包源安装 PyInstaller 到 .build-venv，不需要管理员。
echo 构建产物架构与本机 Python 一致。需要 Python 3.9+。
choice /C YN /N /M "开始安装打包依赖并构建？ [Y/N] "
if errorlevel 2 exit /b 0
where py >nul 2>nul
if not errorlevel 1 (
    py -3 -m venv ".build-venv"
) else (
    python -m venv ".build-venv"
)
if errorlevel 1 goto FAIL
".build-venv\Scripts\python.exe" -m pip install --upgrade "pyinstaller>=6.0,<7"
if errorlevel 1 goto FAIL
cd program
"..\.build-venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onefile --name PrinterDesk --add-data "%CD%\web:web" --distpath "..\dist" --workpath "..\build" --specpath "..\spec" "%CD%\app.py"
if errorlevel 1 goto FAIL
echo 构建完成：dist\PrinterDesk.exe
pause
exit /b 0
:FAIL
echo 构建失败。请检查 Python 版本、网络和终端输出。
pause
exit /b 1
