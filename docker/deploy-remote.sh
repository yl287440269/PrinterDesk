#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
source ./lan.sh
if [[ $# -ne 1 ]]; then
    echo "用法：bash deploy-remote.sh 用户名@服务器内网IPv4地址"; exit 2
fi
target="$1"
address="${target#*@}"
if [[ ! "$target" =~ ^[[:alnum:]_][[:alnum:]_.-]*@ ]] || ! printerdesk_lan_ip "$address"; then
    echo "请指定用户名和目标内网 IPv4 地址"; exit 2
fi
echo "将程序同步到 $target 的 ~/printerdesk-docker 目录，保留远程 .env、TLS 证书和数据卷。"
COPYFILE_DISABLE=1 tar -cf - Dockerfile compose.yaml .dockerignore .gitignore app.py snmp.py healthcheck.py web tests deploy.sh backup.sh lan.sh README.md \
   | ssh -T "$target" 'set -eu; umask 077; mkdir -p "$HOME/printerdesk-docker"; tar -xf - -C "$HOME/printerdesk-docker"; cd "$HOME/printerdesk-docker"; bash deploy.sh --lan '"$address"
