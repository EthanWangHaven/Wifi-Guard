# Wifi Guard

> Windows 10 / 11 的 WiFi 自动重连控制中心：图形界面、真联网探测、自动重连、计划任务与后台守护。

当前安装位置：`D:\wangcefiles\Wifi Guard`。仅使用 Python 标准库，无需 `pip install`。

![Wifi Guard 浅色界面](docs/images/interface-light.png)

## 功能

- **真联网探测**：对多个公网 TCP 目标做握手，不依赖 ping/ICMP；只要一个目标可达就判定为有网。
- **自动重连**：WiFi 掉线时，按首选顺序与信号强度选择已保存的网络并重连。
- **识别假连接**：WiFi 显示已连接但外网不可达时，连续失败达到阈值后自动断开重连。
- **白名单 / 黑名单**：指定优先连接的网络，以及永不自动连接的网络。
- **灵活计划**：立即开始或定时开始；永不结束或定时结束；支持跨午夜与每天重复。
- **后台守护**：可关闭界面后继续运行，也可设置开机自启。
- **实时状态**：当前 SSID、信号、外网延迟、最近事件、运行日志一目了然。
- **浅色 / 深色主题**：支持跟随 Windows 系统主题。
- **镂空应用图标**：透明底、黑色线稿盾牌 + WiFi，外缘带细白色光晕；16–256 共 9 个尺寸。

![Wifi Guard 深色界面](docs/images/interface-dark.png)

## 快速开始

1. 确认电脑已安装 **Python 3.10 或更高版本**，并包含 `tkinter`（Windows 官方安装包默认包含）。
2. 双击桌面上的 **Wifi Guard** 快捷方式，或双击项目根目录的 `Wifi Guard.lnk`。
3. 也可以运行 `scripts\启动 Wifi Guard.bat`。
4. 在界面中选择首选 WiFi、检查频率等规则，然后点右上角 **开始守护**。

Windows 11 上如果 `netsh wlan` 读取不到网络，请打开：

`设置 → 隐私和安全性 → 位置 → 位置服务`

首次使用某个 WiFi 前，需要先在系统托盘中手动连接一次，让 Windows 保存它的配置和密码。

## 目录结构

```text
Wifi Guard/
├─ README.md
├─ Wifi Guard.lnk                 # 项目内启动快捷方式
├─ assets/
│  └─ wifi_guard.ico              # 16–256 多尺寸图标
├─ docs/
│  ├─ 使用说明.md                  # 详细使用说明
│  └─ images/                      # 界面预览
├─ runtime/                        # 源码运行时的设置、心跳与日志
│  ├─ wifi_guard_config.json
│  ├─ wifi_guard_state.json
│  ├─ wifi_watchdog.log
│  └─ wifi_guard_error.log
├─ packaging/                      # Windows 安装包构建配置
│  ├─ build_release.ps1
│  ├─ wifi_guard.iss
│  ├─ version_info.txt
│  └─ requirements-build.txt
├─ scripts/
│  ├─ 启动 Wifi Guard.bat
│  └─ 停止 Wifi Guard.bat
└─ src/
   ├─ wifi_guard_launcher.py       # 源码 / 打包后的统一入口
   ├─ wifi_auto_reconnect_gui.py   # 图形界面
   ├─ wifi_auto_reconnect.py       # 守护进程 / 命令行工具
   ├─ app_icon.py                  # 镂空图标生成器
   ├─ image_tools.py               # PNG 编码工具
   ├─ project_paths.py             # 源码 / 安装版路径适配
   └─ make_icon.py                 # 重新生成 assets/wifi_guard.ico
```

源码运行时，设置和日志保存在项目 `runtime/` 目录。安装版运行时，可写数据保存在：

```text
%LOCALAPPDATA%\Wifi Guard\runtime
```

安装版程序文件默认位于 `%LOCALAPPDATA%\Programs\Wifi Guard`，配置修改后会立即保存；正在守护时修改规则，守护进程会自动按新设置重启。

## 判断与重连逻辑

```text
每 N 秒探测一次外网（默认 20 秒）
├─ 通          → 保持现状
├─ 不通，WiFi 已断开
│               → 扫描并按规则连接已保存的 WiFi
├─ 不通，但 WiFi 显示已连接（假连接）
│               → 连续失败达到阈值后，断开并重连
└─ 重连失败    → 指数退避 10s → 20s → 40s … 直到上限
```

默认 TCP 探测目标：

- `223.5.5.5:443`
- `1.1.1.1:443`
- `114.114.114.114:53`
- `8.8.8.8:53`

黑名单优先于白名单。若设置了“失败后重启 WLAN 服务”，程序需要管理员权限，界面会提示提权。

## 命令行

在项目根目录打开 PowerShell：

```powershell
# 只读查看当前状态
py src\wifi_auto_reconnect.py --status

# 前台守护指定 WiFi
py src\wifi_auto_reconnect.py --ssid MyWiFi -v

# 只检查并修复一次
py src\wifi_auto_reconnect.py --ssid MyWiFi --once

# 按白/黑名单立即切换
py src\wifi_auto_reconnect.py --ssid A --ssid B --switch
```

常用参数说明：

| 参数 | 默认 | 作用 |
| --- | --- | --- |
| `--ssid 名称` | 自动 | 首选 WiFi，可重复指定优先级 |
| `--exclude 名称` | 空 | 永不自动连接的网络 |
| `--interval 秒` | 20 | 正常巡检间隔 |
| `--fail-threshold N` | 3 | 连续失败多少次后判定假连接 |
| `--connect-wait 秒` | 15 | 单次连接等待上限 |
| `--internet-wait 秒` | 20 | 连上后等待外网恢复上限 |
| `--backoff-base / --backoff-max` | 10 / 300 | 重试退避基数与上限 |
| `--restart-wlan-service N` | 0 | 连续失败 N 次后重启 WlanSvc（需管理员） |
| `--once` / `--switch` / `--status` / `--dry-run` / `--elevate` / `-v` | — | 单次检查 / 立即切换 / 只读状态 / 演练 / 提权 / 调试日志 |

## 图标

应用图标是真正的透明镂空图标，不是“实心盾牌 + 白色图案”：

- 盾牌与 WiFi 都只有黑色线条，内部透明、无底板；
- WiFi 线条比盾牌细，弧线之间保留空隙；
- 16–24px 使用简化加粗线稿，避免小尺寸糊在一起；
- 每条线外侧带约 1px 白色光晕，深色壁纸和任务栏上也能看清；
- 已包含 16、20、24、32、40、48、64、128、256 共 9 个尺寸。

重新生成图标：

```powershell
py src\make_icon.py
```

如果 Windows 仍显示旧图标，先在桌面按 `F5`；任务栏旧图标需要关闭旧窗口后重新启动。必要时可刷新图标缓存：

```powershell
ie4uinit.exe -show
```

## 构建 Windows 安装包

构建环境需要：

- Python 3.10+
- PyInstaller（由 `packaging/requirements-build.txt` 安装）
- Inno Setup 6

```powershell
cd "D:\wangcefiles\Wifi Guard"
py -m pip install -r packaging\requirements-build.txt
powershell -ExecutionPolicy Bypass -File packaging\build_release.ps1
```

构建完成后会得到：

```text
dist\WifiGuard-Setup-2.0.0.exe
```

脚本还会输出安装包的 SHA256，可直接填写到 GitHub Release 说明中。

## 验证与开发

```powershell
# 语法检查
py -m compileall -q -f src

# UI 自测：渲染各页面后自动退出
py src\wifi_guard_launcher.py --selftest

# 只读检查当前网络
py src\wifi_auto_reconnect.py --status
```

自测截图默认写入 `runtime/_devshots/`，可通过环境变量 `WIFIGUARD_SHOT_DIR` 指定其它目录。

## 常见问题

**必须管理员权限吗？**  
大多数功能不需要。只有“重启 WLAN 服务”需要管理员权限。

**为什么某个 WiFi 提示“需先连接一次”？**  
`netsh` 只能连接 Windows 已保存密码的网络。先手动连接一次，之后即可自动连接。

**关掉界面后守护还在运行吗？**  
需要在“计划任务”中打开“关闭窗口后继续守护”。否则关闭窗口时会询问是否同时停止守护。

**如何彻底停止？**  
在界面右上角点“停止守护”，或运行 `scripts\停止 Wifi Guard.bat`。

**移动项目文件夹后快捷方式失效？**  
在界面“设置”里重新创建桌面快捷方式，或重新生成 `Wifi Guard.lnk`。

更完整的界面说明见 [docs/使用说明.md](docs/使用说明.md)。
