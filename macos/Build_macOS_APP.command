#!/bin/bash
set -e
cd "$(dirname "$0")"
echo "此脚本通过本机 Python 构建包含运行时的独立 macOS .app。"
echo "将联网从 Python 包源安装 PyInstaller 到 .build-venv；无需管理员权限。"
echo "产物架构与本机 Python 一致。"
read -r -p "确认开始安装打包依赖？[y/N] " answer
case "$answer" in y|Y|yes|YES) ;; *) exit 0;; esac
python3 -c 'import sys; assert sys.version_info >= (3,9)'
python3 -m venv .build-venv
"$PWD/.build-venv/bin/python" -m pip install --upgrade 'pyinstaller>=6.0,<7'
ROOT="$PWD"
cd "PrinterDesk.app/Contents/Resources"
"$ROOT/.build-venv/bin/python" -m PyInstaller --noconfirm --clean --windowed --onedir --name PrinterDesk --osx-bundle-identifier local.printerdesk.manager --add-data "$PWD/web:web" --distpath "$ROOT/dist" --workpath "$ROOT/build" --specpath "$ROOT/spec" "$PWD/app.py"
# Add the local-network purpose statement used by the launcher bundle, then sign
# ad hoc on this Mac. This is not Apple Developer ID signing or notarization.
PLIST="$ROOT/dist/PrinterDesk.app/Contents/Info.plist"
/usr/libexec/PlistBuddy -c "Add :NSLocalNetworkUsageDescription string PrinterDesk 访问局域网打印机并读取 SNMP 状态。" "$PLIST" || true
/usr/bin/codesign --force --deep --sign - "$ROOT/dist/PrinterDesk.app"
echo "已生成 $ROOT/dist/PrinterDesk.app（本地临时签名，未公证）。"
