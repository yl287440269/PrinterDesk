#!/bin/bash
cd "$(dirname "$0")" || exit 1
APP="$PWD/PrinterDesk.app/Contents/Resources/app.py"
if [[ ! -f "$APP" ]]; then echo "请完整解压应用包"; exit 1; fi
for PYTHON in "/Library/Frameworks/Python.framework/Versions/Current/bin/python3" "/opt/homebrew/bin/python3" "/usr/local/bin/python3" "/usr/bin/python3"; do
    if [[ "$PYTHON" == "/usr/bin/python3" ]]; then /usr/bin/xcode-select -p >/dev/null 2>&1 || continue; fi
    if [[ -x "$PYTHON" ]] && "$PYTHON" -c 'import sys,sqlite3; assert sys.version_info >= (3,9)' >/dev/null 2>&1; then
        "$PYTHON" "$APP"
        exit $?
    fi
done
echo "请先安装 Python 3.9 或更新版本：https://www.python.org/downloads/macos/"
read -r -p "按回车退出"
exit 1
