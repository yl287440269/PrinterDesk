#!/bin/bash
set -e
cd "$(dirname "$0")"
SOURCE="$PWD/PrinterDesk.app"
DEST="$HOME/Applications/PrinterDesk.app"
if [[ ! -d "$SOURCE/Contents" ]]; then
  echo "安装文件不完整，请先解压整个 ZIP。"
  read -r -p "按回车退出"
  exit 1
fi
echo "PrinterDesk v1.1 · macOS 安装"
echo "应用位置：$DEST"
echo "数据位置：$HOME/Library/Application Support/PrinterDesk/data"
echo "无需管理员权限，请先退出正在运行的 PrinterDesk。"
read -r -p "安装到个人 Applications 文件夹？[y/N] " answer
case "$answer" in y|Y|yes|YES) ;; *) exit 0;; esac
mkdir -p "$HOME/Applications"
STAGE="$(mktemp -d "$HOME/Applications/.printerdesk-install.XXXXXX")"
trap '[[ -z "${STAGE:-}" ]] || rm -rf -- "$STAGE"' EXIT
/usr/bin/ditto "$SOURCE" "$STAGE/PrinterDesk.app"
chmod +x "$STAGE/PrinterDesk.app/Contents/MacOS/PrinterDesk"
if [[ -e "$DEST" ]]; then
    BACKUP="$HOME/Applications/PrinterDesk.backup.$(date +%Y%m%d-%H%M%S).app"
    mv "$DEST" "$BACKUP"
    echo "旧应用已备份：$BACKUP"
fi
if ! mv "$STAGE/PrinterDesk.app" "$DEST"; then
    if [[ -n "${BACKUP:-}" && ! -e "$DEST" ]]; then mv "$BACKUP" "$DEST" || true; fi
    echo "安装失败"
    exit 1
fi
echo "安装完成。程序数据不会被安装器覆盖。"
read -r -p "现在启动？[y/N] " answer
case "$answer" in y|Y|yes|YES) /usr/bin/open "$DEST";; esac
