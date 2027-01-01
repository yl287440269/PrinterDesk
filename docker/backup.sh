#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
unset PRINTERDESK_ADMIN_PASSWORD PRINTERDESK_PUBLISH_IP PRINTERDESK_PORT
mkdir -p backups
target="backups/printerdesk-$(date +%Y%m%d-%H%M%S).sqlite3"
temp="$(mktemp backups/.printerdesk.XXXXXX)"
trap 'rm -f -- "$temp"' EXIT
# SQLite's online backup API provides a consistent snapshot even when polling.
docker compose exec -T printerdesk python -c 'import pathlib,sqlite3,sys,tempfile
with tempfile.TemporaryDirectory(dir="/data") as d:
    snapshot=pathlib.Path(d)/"snapshot.sqlite3"
    with sqlite3.connect("/data/printers.sqlite3") as src,sqlite3.connect(snapshot) as dst:
        src.backup(dst)
    conn=sqlite3.connect(snapshot)
    assert conn.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    conn.close()
    sys.stdout.buffer.write(snapshot.read_bytes())
' > "$temp"
[[ -s "$temp" ]] || { echo "备份为空";exit 1; }
[[ ! -e "$target" ]] || { echo "同名备份已存在，请稍后重试";exit 1; }
mv "$temp" "$target"
trap - EXIT
echo "备份已保存：$target（含打印机联络凭证，请勿公开分享）"
