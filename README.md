# PrinterDesk

中文局域网打印机管理工具。通过 SNMP v1/v2c 发现打印机，批量添加设备，定期采集耗材余量、计数器、序列号和设备告警。数据存入本机 SQLite，可导出 CSV。

| 版本 | 启动方式 | 文档 |
| --- | --- | --- |
| Windows 1.1 | 在解压后的目录运行 `windows/Install_PrinterDesk.cmd` | [Windows 安装](windows/README_安装说明.md) |
| macOS 1.1 | 运行 `macos/Install_PrinterDesk.command` 或从终端启动 | [macOS 安装](macos/README_安装说明.md) |
| Docker 1.2 | Linux 主机上运行 `cd docker && bash deploy.sh` | [Docker 部署与备份](docker/README.md) |

桌面版使用 Python 3.9 或更新版本的标准库，通过默认浏览器管理，服务仅监听本机回环地址。仓库提供脚本与源代码，可用各平台附带的构建脚本在本机打包。macOS 应用未经 Apple 公证。Docker 版使用 HTTPS 和管理员认证，默认仅在服务器回环地址发布。

## 开始使用

1. 在授权的网络中确认打印机已启用只读 SNMP，并记下实际团体名和端口。
2. 在「发现打印机」输入目标 IPv4 网段，例如 `192.168.10.0/24`。可选择 v2c、v1 或自动检测。
3. 选中识别出的设备并添加。在打印机列表中查看采集结果或编辑配置。

搜索限定内网和 IPv4 链路本地地址，单次最多 4096 个地址。设备需响应系统描述和标准打印机 MIB。无响应可能与权限、网络或设备状态有关。厂商未报告的耗材与计数器不会被填入虚构值。本工具不更改设备配置，不安装打印驱动。

## 数据保护

SNMP v1/v2c 数据包及 SQLite 内的团体名未加密。请限制数据库、备份与 Docker 配置的访问范围。仅在可信的已授权网络使用。不要将业务数据、密码或私钥加入 Git。

## 开发验证

在项目根目录使用 Python 3.9+，Docker 服务测试还需 OpenSSL。

```sh
python3 -m unittest discover -s windows/program/tests -v
python3 -m unittest discover -s macos/PrinterDesk.app/Contents/Resources/tests -v
python3 -m unittest discover -s docker/tests -v
```

测试使用回环 UDP 模拟打印机，覆盖发现、添加、告警、持久化和数据导出。Docker 版还测试 HTTPS 和身份认证。真实打印机的兼容性、平台安装与容器启动需在目标环境确认。
