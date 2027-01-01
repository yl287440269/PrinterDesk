# PrinterDesk v1.1 · Windows 专用安装版

适用于需要在 Windows 电脑本机管理内网打印机的用户。

## 安装、启动

1. 完整解压 ZIP 到一个文件夹，不要直接在 ZIP 内运行。
2. 双击 **Install_PrinterDesk.cmd**，按提示确认安装。无需管理员权限。
3. 安装程序在桌面和开始菜单创建 **PrinterDesk** 快捷方式。
4. 双击快捷方式。如果尚未安装 Python 3.9 或更新版（推荐选择官方 Python 安装程序，与 Windows 的处理器架构匹配），程序会提示打开官方下载网页：https://www.python.org/downloads/windows/ 。安装时勾选加入 PATH 或 Python 启动器，再重新打开快捷方式。已有合适 Python 时无需额外安装库。
5. 程序会自动打开默认浏览器。若未自动打开，在命令窗口查看本地地址；默认 http://127.0.0.1:8765（端口被其他应用占用时可能尝试 8766–8770）。
6. 进入「发现打印机」，填写授权局域网网段，如 192.168.1.0/24，设置正确的 SNMP 只读团体名与协议，开始扫描。

也可不安装快捷方式，直接双击 program 文件夹中的 Start_PrinterDesk.cmd。

保持程序运行才能自动采集。退出请打开系统设置 → 退出 PrinterDesk，或终端按 Ctrl+C。重复启动会优先复用同一个本地服务。

## 数据位置

- 程序：%LOCALAPPDATA%\PrinterDesk\program
- SQLite 数据库：%LOCALAPPDATA%\PrinterDesk\data\printers.sqlite3

升级或执行 Uninstall_PrinterDesk.cmd 时，程序数据保留不删除。备份前请退出软件，然后复制 data 目录。

若已使用 v1.0 的 Python 版并有数据：退出两个版本，将原软件 data 目录备份，再复制到上述位置。不要直接覆盖已经有数据的新数据库；这种情况需要单独合并。

## 功能

指定网段并发打印机发现（SNMP v1/v2c）、批量添加、手动添加、设备型号与序列号、状态与错误告警、耗材余量、打印计数器、自动采集、历史记录、CSV 导出、数据持久化。支持标准 Printer-MIB 及 Host Resources MIB。扫描仅限私有 IPv4 或链路本地网段（单次最多 4096 个地址）。

## 可选：本机打包独立 EXE

本 ZIP 为 Windows **安装脚本版**，并非已签名的 MSI/EXE 安装器。若希望得到不需要目标电脑安装 Python 的独立 EXE，可在装有适用 Python 的 Windows 构建机运行 **Build_Windows_EXE.cmd**。它会先明确询问是否联网安装 PyInstaller，仅写入本目录的虚拟环境，然后将构建产物保存为 dist\PrinterDesk.exe。

构建脚本采用 PyInstaller 6 的原生平台打包方式；独立 EXE 架构取决于构建时的 Python，不能在 Linux 上通过此脚本生成 Windows EXE。本次没有实际 Windows 环境执行安装器或生成 EXE。

## 安全及兼容性

- 只扫描获授权且能互通的内网，打印机需启用 SNMP；默认 UDP 161。使用实际配置的只读团体名，public 仅为默认输入示例。
- SNMP v1/v2c 不加密，配置凭证存储在本地 SQLite 中且未加密。不要共享数据目录。只监听回环地址，不对外提供管理端口。
- 只读管理，不安装打印驱动或发送打印任务，不支持 SNMP SET 或 v3。
- 设备所提供的 MIB 各有差异，耗材或计数器不支持时会显示未知。无 SNMP 响应并不等同打印机关机。
- 后端以真实 UDP 回环模拟打印机通过自动化测试；当前未在 Windows 真机或用户实际打印机上验证。

## 可复现测试

在 program 目录运行：`py -3 -m unittest discover -s tests -v`。
