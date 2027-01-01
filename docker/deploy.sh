#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
# Keep Compose interpolation anchored to this deployment directory.
unset PRINTERDESK_ADMIN_PASSWORD PRINTERDESK_PUBLISH_IP PRINTERDESK_PORT
source ./lan.sh
TARGET=""
MODE=""
PORT_ARG=""
while (( $# )); do
  case "$1" in
    --lan)
      [[ $# -ge 2 ]] || { echo "请提供 Docker 主机的局域网 IPv4 地址"; exit 1; }
      MODE=lan; TARGET="$2"; shift 2 ;;
    --tunnel) MODE=tunnel; shift ;;
    --port) [[ $# -ge 2 ]] || { echo "缺少端口"; exit 1; }; PORT_ARG=$2; shift 2 ;;
    *) echo "用法: bash deploy.sh [--lan HOST_IPV4 | --tunnel] [--port 8765]"; exit 1 ;;
  esac
done
command -v docker >/dev/null || { echo "请在目标 Linux 服务器安装 Docker"; exit 1; }
command -v openssl >/dev/null || { echo "目标机需要 openssl 生成 HTTPS 证书"; exit 1; }
docker compose version >/dev/null
docker info >/dev/null || { echo "当前用户没有 Docker 访问权限，或 Docker 未启动"; exit 1; }
if [[ "$MODE" == lan ]] && ! printerdesk_lan_ip "$TARGET"; then
  echo "请填写主机拥有的 RFC1918 私有 IPv4 地址"; exit 1
fi
if [[ ! -e .env ]]; then
  PUBLISH_IP="${TARGET:-127.0.0.1}"
  PORT="${PORT_ARG:-8765}"
  if [[ ! "$PORT" =~ ^[0-9]+$ ]] || (( 10#$PORT < 1024 || 10#$PORT > 65535 )); then
    echo "端口须为 1024–65535"; exit 1
  fi
  # Require explicit server ownership of the LAN address before publishing.
  if [[ "$PUBLISH_IP" != 127.0.0.1 ]] && command -v ip >/dev/null; then
    ip -4 addr show | grep -F "inet $PUBLISH_IP/" >/dev/null || { echo "当前服务器未配置 $PUBLISH_IP；请在目标机执行，或使用 --tunnel"; exit 1; }
  fi
  password="$(openssl rand -hex 24)"
  ( set -o noclobber; printf 'PRINTERDESK_ADMIN_PASSWORD=%s\nPRINTERDESK_PUBLISH_IP=%s\nPRINTERDESK_PORT=%s\n' "$password" "$PUBLISH_IP" "$PORT" > .env )
  unset password
else
  # Read only expected keys, never execute the .env as shell code.
  PUBLISH_IP="$(sed -n 's/^PRINTERDESK_PUBLISH_IP=//p' .env)"
  PORT="$(sed -n 's/^PRINTERDESK_PORT=//p' .env)"
  if [[ "$PUBLISH_IP" != 127.0.0.1 ]] && ! printerdesk_lan_ip "$PUBLISH_IP"; then
    echo "已存在 .env，但发布地址不匹配。请检查现有部署配置。"; exit 1
  fi
  if [[ ! "$PORT" =~ ^[0-9]+$ ]] || (( 10#$PORT < 1024 || 10#$PORT > 65535 )); then
    echo ".env 中端口无效"; exit 1
  fi
  if [[ -n "$PORT_ARG" && "$PORT_ARG" != "$PORT" ]] || [[ "$MODE" == tunnel && "$PUBLISH_IP" != 127.0.0.1 ]] || [[ "$MODE" == lan && "$PUBLISH_IP" != "$TARGET" ]]; then
    echo "已有持久配置，未覆盖 .env。请先备份并手动迁移配置、证书；再运行部署脚本。"; exit 1
  fi
fi
TARGET="$PUBLISH_IP"
SAN="IP:127.0.0.1,DNS:localhost"
if [[ "$TARGET" != "127.0.0.1" ]]; then SAN="IP:$TARGET,$SAN"; fi
chmod 600 .env
mkdir -p tls
chmod 700 tls
if [[ ! -f tls/server.crt && ! -f tls/server.key ]]; then
  echo "生成服务器自签名 HTTPS 证书（有效期 365 天）"
  TEMP_TLS="$(mktemp -d tls/.new.XXXXXX)"
  trap 'rm -rf -- "$TEMP_TLS"' EXIT
  openssl req -x509 -newkey rsa:3072 -sha256 -days 365 -nodes \
    -keyout "$TEMP_TLS/server.key" -out "$TEMP_TLS/server.crt" \
    -subj "/CN=$TARGET" \
    -addext "subjectAltName=$SAN" \
    -addext "basicConstraints=critical,CA:FALSE" \
    -addext "keyUsage=critical,digitalSignature,keyEncipherment" \
    -addext "extendedKeyUsage=serverAuth"
  mv "$TEMP_TLS/server.key" tls/server.key
  mv "$TEMP_TLS/server.crt" tls/server.crt
  rmdir "$TEMP_TLS";trap - EXIT
elif [[ ! -f tls/server.crt || ! -f tls/server.key ]]; then
  echo "证书或私钥缺失。请恢复 tls 目录，不会自动替换证书。"; exit 1
fi
chmod 600 tls/server.key tls/server.crt
openssl x509 -in tls/server.crt -checkend 86400 -noout >/dev/null || { echo "证书将在一天内过期，请先更新";exit 1; }
openssl verify -CAfile tls/server.crt -verify_ip "$TARGET" tls/server.crt >/dev/null || { echo "证书不匹配管理地址"; exit 1; }
openssl verify -CAfile tls/server.crt -verify_ip 127.0.0.1 tls/server.crt >/dev/null
# Verify the cert's public key is the one in the private key.
CERT_KEY="$(openssl x509 -in tls/server.crt -pubkey -noout)"
PRIVATE_KEY_PUB="$(openssl pkey -in tls/server.key -pubout)"
[[ "$CERT_KEY" == "$PRIVATE_KEY_PUB" ]] || { echo "证书与私钥不匹配";exit 1; }

docker compose config --quiet
echo "构建镜像（首次需要从 Docker Hub 获取 Python 基础镜像）"
docker compose build printerdesk
# Initialize the named data volume with the host certificate as the non-root
# service user. No exposed ports, no private key in an image layer.
docker compose run --no-deps --rm -T --entrypoint python printerdesk -c 'import os,pathlib,sys,tarfile
root=pathlib.Path("/data/tls")
root.mkdir(mode=0o700,parents=True,exist_ok=True)
os.chmod(root,0o700)
with tarfile.open(fileobj=sys.stdin.buffer,mode="r|") as archive:
    for member in archive:
        if member.name not in ("server.crt","server.key") or not member.isfile(): continue
        content=archive.extractfile(member).read()
        tmp=root/(member.name+".tmp")
        fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
        with os.fdopen(fd,"wb") as file:file.write(content)
        os.chmod(tmp,0o600)
        os.replace(tmp,root/member.name)
for file in ("server.crt","server.key"):
    assert (root/file).is_file()
' < <(tar -C tls -cf - server.crt server.key)
echo "启动 PrinterDesk 容器"
docker compose up -d --force-recreate printerdesk

# Confirm service is alive from inside the exact running container.
healthy=0
for _ in {1..24}; do
  if docker compose exec -T printerdesk python /app/healthcheck.py >/dev/null 2>&1; then healthy=1;break;fi
  sleep 2
done
docker compose ps
if [[ "$healthy" != 1 ]]; then
  echo "未通过 HTTPS 健康检查。请查看 docker compose logs --tail=80 printerdesk"
  exit 1
fi
echo "HTTPS 服务健康检查成功。"
echo "用户名 admin；随机密码在本机 .env 文件，请妥善保管。"
echo "URL: https://$PUBLISH_IP:$PORT"
echo "证书 SHA-256 指纹（应通过可信渠道核对后在客户端信任证书）："
openssl x509 -in tls/server.crt -noout -fingerprint -sha256
echo "用于客户端核验/信任的公钥证书：$(pwd)/tls/server.crt（不要复制 server.key）"
if [[ "$PUBLISH_IP" == 127.0.0.1 ]]; then
  echo "当前仅回环发布。通过已有 SSH 连接转发本地端口，然后访问 https://127.0.0.1:$PORT"
fi
