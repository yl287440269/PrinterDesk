# PrinterDesk v1.1 · macOS 专用应用版

支持使用与系统架构匹配的 Python 3.9+；同一个脚本型应用包可在 Apple 芯片（M 系列）或 Intel Mac 上使用。无需自行选择 ARM/Intel 压缩包。

## 安装与启动

1. 完整解压 ZIP。
2. 可以将 **PrinterDesk.app** 拖到「应用程序」文件夹，或通过 Install_PrinterDesk.command 安装到个人的 ~/Applications 文件夹（无需管理员）。
3. 双击 PrinterDesk.app。若 Mac 尚未安装 Python 3.9+，应用会提示打开 Python 官方下载页：https://www.python.org/downloads/macos/ 。选择适合本机的 Python 安装程序，安装后重新打开应用。运行不需要其他 Python 依赖。
4. 应用自动启动本地管理服务并打开浏览器。默认 http://127.0.0.1:8765；若端口被占用可能改用 8766–8770。
5. 如系统弹出局域网访问权限提示，请根据自己的授权决定是否允许（扫描内网需要网络访问）。
6. 在「发现打印机」填写目标 CIDR 网段和 SNMP 团体名，点击开始扫描，批量添加设备。

此应用包为本地脚本启动版，**没有 Apple Developer ID 签名或公证**。若系统阻止应用打开，不必关闭 Gatekeeper 或降低安全设置；可在终端使用下方替代方式运行已检查的源文件：

```sh
cd "解压后的 PrinterDesk_macOS 文件夹"
python3 "PrinterDesk.app/Contents/Resources/app.py"
```

也可以在终端运行 `bash Start_in_Terminal.command`。该脚本会寻找官方 Python 安装或 Homebrew Python，不需要修改系统安全设置。

## 运行 / 退出

管理工作台在浏览器显示，后台服务在本机运行，关闭浏览器不会停止采集。进入「系统设置 → 退出 PrinterDesk」可停止服务；重新打开应用即可再次启动。重复启动优先复用已有服务。

应用包后台启动日志：`~/Library/Application Support/PrinterDesk/logs/launcher.log`。

## 数据与卸载

设备及历史：`~/Library/Application Support/PrinterDesk/data/printers.sqlite3`。删除 PrinterDesk.app 只移除应用，不删除数据；升级也不会覆盖此目录。备份时请先退出程序，再复制整个 data 目录。

若已使用 v1.0 Python 版：退出两个版本，备份原 data 目录，再迁移到上述位置。不要覆盖已有设备的新数据库。

## 功能

指定网段并发打印机发现（SNMP v1/v2c）、批量与手动添加、设备型号和序列号、状态及故障告警、墨粉和维护件余量、计数器、后台自动采集、历史记录、CSV 导出、本机 SQLite。使用标准 Printer-MIB 与 Host Resources MIB，扫描限定私有 IPv4 或链路本地网段（单次最多 4096 个地址）。

## 可选：在 Mac 上构建包含 Python 运行时的独立 .app

已有 Python 3.9+ 时，可在终端运行 `bash Build_macOS_APP.command`。确认后脚本会在本目录的虚拟环境中联网安装 PyInstaller，并输出 dist/PrinterDesk.app。生成架构取决于构建用 Python；如需保证两个架构兼容，请分别在 Apple 芯片与 Intel Mac 上构建验证，或使用符合要求的 universal2 工具链。脚本会进行本地临时签名，不包含 Apple Developer ID 签名与公证。

本次未在 macOS 真机上执行该构建，未提供带运行时的已编译应用，不应将脚本应用包误认为公证后的安装包。

## 安全与兼容性

只扫描获授权网络；打印机需启用 SNMP v1/v2c，默认 UDP 161。使用实际配置的只读团体名。SNMP v1/v2c 的团体名及本地数据库凭证未加密；不要共享数据目录。仅本地回环地址，监控为只读，不支持 SNMPv3 或打印任务管理。设备实际数据取决于型号、固件和开放的 MIB。

本次通过真实 UDP 模拟打印机后端测试，但未在 Apple 芯片、Intel Mac 或实际打印机硬件上执行现场验证。

## 可复现测试

在解压后目录运行：`python3 -m unittest discover -s "PrinterDesk.app/Contents/Resources/tests" -v`。
