# PrinterDesk 容器部署

在装有 Docker Engine、Compose V2、Bash、tar 和 OpenSSL 的 Linux 主机执行。首次构建需要获取官方 Python 基础镜像。部署用户应有 Docker 访问权限。

## 首次部署

在当前目录选择一种发布方式。

```sh
# 仅在服务器回环地址发布，便于通过 SSH 转发访问
bash deploy.sh

# 或者首次部署时，明确指定服务器实际拥有的内网 IP
bash deploy.sh --lan 192.168.10.20

# 也可以从管理电脑通过现有 SSH 连接远程部署到服务器的内网地址
bash deploy-remote.sh user@192.168.10.20
```

以上局域网地址仅为示例。远端脚本将代码复制到登录用户的 `~/printerdesk-docker` 目录，再运行部署脚本。使用独立目录，避免与其他项目冲突。首次可用 `--port 8766` 修改默认 8765/TCP 端口。后续部署保留 .env 和 tls 目录。安装时生成的自签名证书有效期为 365 天。

## 访问与验证

登录名为 `admin`。部署完成后，在服务器部署目录的私密终端查看初始随机密码。

```sh
sed -n 's/^PRINTERDESK_ADMIN_PASSWORD=//p' .env
```

请勿将输出粘贴到工单、聊天或日志中。浏览器须信任部署时生成的站点证书。请通过可信 SSH 渠道取得 `tls/server.crt` 并核对 SHA-256 指纹。私钥 `tls/server.key` 留在服务器。

默认回环发布模式可在管理电脑运行端口转发。

```sh
ssh -N -L 8765:127.0.0.1:8765 user@192.168.10.20
```

浏览器访问 `https://127.0.0.1:8765`。若启用 LAN 发布，使用对应的 HTTPS 局域网地址，限制管理端口的访问范围。容器主动发出 SNMP 查询，无需发布 UDP 161 端口。

## 运维

```sh
docker compose ps
docker compose logs --tail=60 printerdesk
bash backup.sh
docker compose stop printerdesk
docker compose up -d printerdesk
```

数据库保存在 `printerdesk_data` 数据卷，备份使用 SQLite 在线快照。升级前备份数据库、.env 和 tls 目录，然后更新程序并重新运行 `bash deploy.sh`。不要删除持久化数据卷。更换证书时请包含实际服务 IP 与 127.0.0.1 的 SAN，并更新客户端信任。管理端 HTTPS 与 SNMP 是两段独立连接，SNMP v1/v2c 的团体名仍通过明文传输。
