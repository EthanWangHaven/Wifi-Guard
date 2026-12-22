# Wifi Guard v2.0.0

首个 Windows 安装包版本。

## 主要功能

- 真实联网检测，不依赖 ping / ICMP
- WiFi 掉线自动重连
- 识别“已连接但无法上网”的假连接
- 首选 WiFi 与永不连接名单
- 定时开始 / 结束与每天重复
- 后台守护、关闭界面后继续运行
- 浅色 / 深色主题
- 透明底黑线镂空盾牌 + WiFi 图标

## 安装

下载 `WifiGuard-Setup-2.0.0.exe`，双击安装即可。默认安装到当前用户目录，无需管理员权限。

- 程序目录：`%LOCALAPPDATA%\Programs\Wifi Guard`
- 配置与日志：`%LOCALAPPDATA%\Wifi Guard\runtime`

Windows 11 如果读取不到无线网络，请确认系统“位置服务”已开启：

`设置 → 隐私和安全性 → 位置 → 位置服务`

## 安装包校验

SHA256：`7CD53D5F1EEECD363B5C090FD3A44B6A6E0113E257E4A8DBB7693D5E2AB6361B`
