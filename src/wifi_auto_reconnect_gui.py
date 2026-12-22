#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""WiFi 守护 · 控制中心

双击即用，无需终端。可以：
  * 实时查看当前 WiFi、信号、外网连通与延迟
  * 指定"只连这些 / 永不连这些" WiFi（可从附近网络里直接点选）
  * 设置巡检频率、假连接判定阈值、重试退避、失败兜底重启 WLAN 服务
  * 设置开始时间 / 结束时间 / 永不结束，支持每天重复与到点自动开始
  * 一键开始守护，事件时间线与运行日志一目了然

依赖：仅 Python 标准库（tkinter）与本目录下的伴生模块
"""

from __future__ import annotations

import base64
import ctypes
import datetime as dt
import json
import math
import os
import queue
import re
import struct
import subprocess
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import messagebox

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

import project_paths as paths
from app_icon import app_icon_png, make_ico_file
from image_tools import clamp, png_bytes, png_rgba

try:
    import wifi_auto_reconnect as wd  # type: ignore
except Exception as exc:  # pragma: no cover
    wd = None
    WD_IMPORT_ERROR = str(exc)

BASE_DIR = str(paths.APP_ROOT)
CFG_PATH = str(paths.CONFIG_PATH)
STATE_PATH = str(paths.STATE_PATH)
STOP_PATH = str(paths.STOP_PATH)
LOG_PATH = str(paths.LOG_PATH)
WATCHDOG = str(paths.WATCHDOG_PATH)
HELP_PATH = str(paths.HELP_PATH)
ICON_PATH = str(paths.ICON_PATH)
APP_NAME = "Wifi Guard"
APP_VER = "2.0.0"
CREATE_NO_WINDOW = 0x08000000

UI = "Microsoft YaHei UI"
MONO = "Consolas"

# 浅色 / 深色两套语义色板。所有界面元素只引用 C_* 变量，切换主题时整体换掉。
LIGHT = {
    # Codex 浅色：纯白主界面 + 浅灰侧栏，中性不偏蓝
    "bg_top": "#FFFFFF", "bg_bot": "#F6F6F6", "caption": "#FFFFFF", "panel": "#FFFFFF",
    "blobs": [],
    "sidebar": "#F8F8F8", "sidebar_rgba": (0, 0, 0, 7), "sidebar_line": "#EBEBEB",
    "glass_top": 0.94, "glass_bot": 0.86, "rim_top": 0.95, "rim_side": 0.45, "rim_bottom": 0.35,
    "glass_rgba": (255, 255, 255, 236), "side_rgba": (0, 0, 0, 7),
    "shadow_rgb": (0x9A, 0x9A, 0x9A), "shadow_strength": 0.55,
    "btn_top": (0x33, 0x33, 0x33), "btn_bot": (0x11, 0x11, 0x11), "btn_hover_top": (0x44, 0x44, 0x44),
    "btn_hover_bot": (0x22, 0x22, 0x22), "btn_glow": (0x00, 0x00, 0x00), "btn_glow_a": 0.22,
    "btn_fg": "#FFFFFF", "toggle_on": "#2DA44E",
    "text": "#1B1B1B", "text2": "#5C5C5C", "text3": "#8A8A8A", "text4": "#B2B2B2",
    "field": "#F3F3F3", "track": "#EFEFEF", "track_off": "#D9D9D9", "hairline": "#E4E4E4",
    "card_line": "#FFFFFF", "line": "#E5E5E5", "line_soft": "#EFEFEF",
    "accent": "#1B1B1B", "accent_d": "#000000", "accent_hi": "#3A3A3A", "accent_soft": "#ECECEC",
    "indigo": "#5A5FE0",
    "green": "#1BA36B", "green_d": "#12855A", "green_soft": "#E3F4EC",
    "orange": "#D98A0B", "orange_d": "#A96800", "orange_soft": "#FBF0DC",
    "red": "#E5484D", "red_d": "#C0362C", "red_soft": "#FBEAEA",
    "soft": "#F2F2F2", "row": "#F7F7F7", "soft2": "#EEEEEE", "disabled": "#ECECEC",
    "nav_icon": "#7D7D7D", "nav_hover": "#EFEFEF", "nav_line": "#FFFFFF",
    "bar_fill": "#C2C2C2", "bar_soft": "#ECECEC", "bar_off": "#E0E0E0", "seg_on": "#FFFFFF",
    "dot_muted": "#B5B5B5",
    "toast_bg": "#1B1B1B", "toast_fg": "#FFFFFF",
    "scrim": ("#000000", "gray50"), "pop_shadow": "#BDBDBD", "chip_line": "#D8D8D8",
    "log_bg": "#F7F7F7", "log_fg": "#3A3A3A", "log_dim": "#9A9A9A", "log_warn": "#A96800",
    "log_err": "#C0362C", "log_sel": "#D6E4FB",
    "btn2_fill": "#FFFFFF", "btn2_hover": "#F2F2F2", "btn2_line": "#DEDEDE",
    "hover_dark": "#E6E6E6", "hover_soft": "#E2E2E2", "hover_softred": "#F7D9D9",
    "dis_fill": "#EDEDED", "knob": "#FFFFFF", "knob_sh": (0x3C, 0x3C, 0x3C),
}

DARK = {
    # Codex 深色：近黑主界面 + 深灰侧栏，中性不偏蓝
    "bg_top": "#1A1A1A", "bg_bot": "#141414", "caption": "#1A1A1A", "panel": "#1F1F1F",
    "blobs": [],
    "sidebar": "#1C1C1C", "sidebar_rgba": (255, 255, 255, 7), "sidebar_line": "#262626",
    "glass_top": 0.055, "glass_bot": 0.025, "rim_top": 0.12, "rim_side": 0.055, "rim_bottom": 0.03,
    "glass_rgba": (255, 255, 255, 14), "side_rgba": (255, 255, 255, 7),
    "shadow_rgb": (0x00, 0x00, 0x00), "shadow_strength": 0.95,
    "btn_top": (0xF2, 0xF2, 0xF2), "btn_bot": (0xD2, 0xD2, 0xD2), "btn_hover_top": (0xFF, 0xFF, 0xFF),
    "btn_hover_bot": (0xE2, 0xE2, 0xE2), "btn_glow": (0x00, 0x00, 0x00), "btn_glow_a": 0.55,
    "btn_fg": "#141414", "toggle_on": "#3FCE8F",
    "text": "#ECECEC", "text2": "#A8A8A8", "text3": "#7C7C7C", "text4": "#5A5A5A",
    "field": "#222222", "track": "#242424", "track_off": "#343434", "hairline": "#2E2E2E",
    "card_line": "#FFFFFF", "line": "#2A2A2A", "line_soft": "#242424",
    "accent": "#F0F0F0", "accent_d": "#D0D0D0", "accent_hi": "#FFFFFF", "accent_soft": "#2C2C2C",
    "indigo": "#7C82F2",
    "green": "#3FCE8F", "green_d": "#2FB57C", "green_soft": "#16301F",
    "orange": "#E0A23A", "orange_d": "#C98F2E", "orange_soft": "#32260F",
    "red": "#F0655B", "red_d": "#D9534A", "red_soft": "#35201F",
    "soft": "#1F1F1F", "row": "#212121", "soft2": "#252525", "disabled": "#272727",
    "nav_icon": "#8A8A8A", "nav_hover": "#232323", "nav_line": "#FFFFFF",
    "bar_fill": "#5C5C5C", "bar_soft": "#262626", "bar_off": "#303030", "seg_on": "#3A3A3A",
    "dot_muted": "#5A5A5A",
    "toast_bg": "#0D0D0D", "toast_fg": "#FFFFFF",
    "scrim": ("#000000", "gray50"), "pop_shadow": "#000000", "chip_line": "#333333",
    "log_bg": "#141414", "log_fg": "#CFCFCF", "log_dim": "#6A6A6A", "log_warn": "#E0A23A",
    "log_err": "#F0655B", "log_sel": "#2E3B52",
    "btn2_fill": "#242424", "btn2_hover": "#2C2C2C", "btn2_line": "#333333",
    "hover_dark": "#2A2A2A", "hover_soft": "#3A3A3A", "hover_softred": "#3D2322",
    "dis_fill": "#262626", "knob": "#F2F2F2", "knob_sh": (0x00, 0x00, 0x00),
}

# 当前生效的调色板（apply_palette 会整体重写）
PAL = LIGHT
C_THEME_NAME = "light"
C_BG_TOP = C_BG_BOT = C_CAPTION = "#EAF1FB"
C_SIDEBAR = C_SIDEBAR_LINE = C_CARD = C_CARD_HI = C_LINE = C_LINE_SOFT = C_PANEL = "#FFFFFF"
C_TEXT = C_TEXT2 = C_TEXT3 = C_TEXT4 = "#000000"
C_FIELD = C_TRACK = C_TRACK_OFF = C_HAIRLINE = C_SOFT = C_ROW = C_SOFT2 = C_DISABLED = "#FFFFFF"
C_ACCENT = C_ACCENT_D = C_ACCENT_HI = C_ACCENT_SOFT = C_INDIGO = "#0A7CFF"
C_GREEN = C_GREEN_D = C_GREEN_SOFT = "#1BB87A"
C_ORANGE = C_ORANGE_D = C_ORANGE_SOFT = "#F59E0B"
C_RED = C_RED_D = C_RED_SOFT = "#F04438"
C_NAV_ICON = C_NAV_HOVER = C_NAV_LINE = C_BAR_FILL = C_BAR_SOFT = C_BAR_OFF = C_DOT_MUTED = "#A9B4C4"
C_TOAST_BG = C_TOAST_FG = C_SCRIM = C_POP_SHADOW = C_CHIP_LINE = "#000000"
C_LOG_BG = C_LOG_FG = C_LOG_DIM = C_LOG_WARN = C_LOG_ERR = C_LOG_SEL = "#000000"
C_BTN2_FILL = C_BTN2_HOVER = C_BTN2_LINE = C_HOVER_DARK = C_HOVER_SOFT = C_HOVER_SOFTRED = "#FFFFFF"
C_DIS_FILL = C_KNOB = "#FFFFFF"


def apply_palette(name: str) -> None:
    global PAL, C_THEME_NAME, C_BG_TOP, C_BG_BOT, C_CAPTION
    global C_SIDEBAR, C_SIDEBAR_LINE, C_CARD, C_CARD_HI, C_LINE, C_LINE_SOFT, C_PANEL
    global C_TEXT, C_TEXT2, C_TEXT3, C_TEXT4
    global C_FIELD, C_TRACK, C_TRACK_OFF, C_HAIRLINE, C_SOFT, C_ROW, C_SOFT2, C_DISABLED
    global C_ACCENT, C_ACCENT_D, C_ACCENT_HI, C_ACCENT_SOFT, C_INDIGO
    global C_GREEN, C_GREEN_D, C_GREEN_SOFT, C_ORANGE, C_ORANGE_D, C_ORANGE_SOFT, C_RED, C_RED_D, C_RED_SOFT
    global C_NAV_ICON, C_NAV_HOVER, C_NAV_LINE, C_BAR_FILL, C_BAR_SOFT, C_BAR_OFF, C_DOT_MUTED
    global C_TOAST_BG, C_TOAST_FG, C_SCRIM, C_POP_SHADOW, C_CHIP_LINE
    global C_LOG_BG, C_LOG_FG, C_LOG_DIM, C_LOG_WARN, C_LOG_ERR, C_LOG_SEL
    global C_BTN2_FILL, C_BTN2_HOVER, C_BTN2_LINE, C_HOVER_DARK, C_HOVER_SOFT, C_HOVER_SOFTRED
    global C_DIS_FILL, C_KNOB
    PAL = DARK if name == "dark" else LIGHT
    C_THEME_NAME = "dark" if name == "dark" else "light"
    C_BG_TOP, C_BG_BOT, C_CAPTION = PAL["bg_top"], PAL["bg_bot"], PAL["caption"]
    C_SIDEBAR = PAL["sidebar"]
    C_SIDEBAR_LINE = PAL["sidebar_line"]
    C_CARD, C_CARD_HI = PAL["field"], PAL.get("seg_on", "#FFFFFF")
    C_LINE, C_LINE_SOFT, C_PANEL = PAL["line"], PAL["line_soft"], PAL["panel"]
    C_TEXT, C_TEXT2, C_TEXT3, C_TEXT4 = PAL["text"], PAL["text2"], PAL["text3"], PAL["text4"]
    C_FIELD, C_TRACK, C_TRACK_OFF, C_HAIRLINE = PAL["field"], PAL["track"], PAL["track_off"], PAL["hairline"]
    C_SOFT, C_ROW, C_SOFT2, C_DISABLED = PAL["soft"], PAL["row"], PAL["soft2"], PAL["disabled"]
    C_ACCENT, C_ACCENT_D, C_ACCENT_HI, C_ACCENT_SOFT = PAL["accent"], PAL["accent_d"], PAL["accent_hi"], PAL["accent_soft"]
    C_INDIGO = PAL["indigo"]
    C_GREEN, C_GREEN_D, C_GREEN_SOFT = PAL["green"], PAL["green_d"], PAL["green_soft"]
    C_ORANGE, C_ORANGE_D, C_ORANGE_SOFT = PAL["orange"], PAL["orange_d"], PAL["orange_soft"]
    C_RED, C_RED_D, C_RED_SOFT = PAL["red"], PAL["red_d"], PAL["red_soft"]
    C_NAV_ICON, C_NAV_HOVER, C_NAV_LINE = PAL["nav_icon"], PAL["nav_hover"], PAL["nav_line"]
    C_BAR_FILL, C_BAR_SOFT, C_BAR_OFF, C_DOT_MUTED = PAL["bar_fill"], PAL["bar_soft"], PAL["bar_off"], PAL["dot_muted"]
    C_TOAST_BG, C_TOAST_FG = PAL["toast_bg"], PAL["toast_fg"]
    C_SCRIM, C_POP_SHADOW, C_CHIP_LINE = PAL["scrim"], PAL["pop_shadow"], PAL["chip_line"]
    C_LOG_BG, C_LOG_FG, C_LOG_DIM = PAL["log_bg"], PAL["log_fg"], PAL["log_dim"]
    C_LOG_WARN, C_LOG_ERR, C_LOG_SEL = PAL["log_warn"], PAL["log_err"], PAL["log_sel"]
    C_BTN2_FILL, C_BTN2_HOVER, C_BTN2_LINE = PAL["btn2_fill"], PAL["btn2_hover"], PAL["btn2_line"]
    C_HOVER_DARK, C_HOVER_SOFT, C_HOVER_SOFTRED = PAL["hover_dark"], PAL["hover_soft"], PAL["hover_softred"]
    C_DIS_FILL, C_KNOB = PAL["dis_fill"], PAL["knob"]


def system_is_dark() -> bool:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            v, _ = winreg.QueryValueEx(k, "AppsUseLightTheme")
            return int(v) == 0
    except Exception:
        return False


def resolve_theme(mode: str) -> str:
    if mode == "dark":
        return "dark"
    if mode == "light":
        return "light"
    return "dark" if system_is_dark() else "light"


DEFAULT_CFG = {
    "version": 2,
    "page": "overview",
    "theme": "light",
    "interface": "",
    "whitelist_enabled": False,
    "ssids": [],
    "blacklist_enabled": False,
    "excluded": [],
    "interval": 20,
    "fail_threshold": 3,
    "connect_wait": 15,
    "backoff_max": 300,
    "restart_wlan_service": 0,
    "keep_background": False,
    "autostart_login": False,
    "schedule": {
        "mode": "now",
        "start": "22:00",
        "end_mode": "never",
        "end": "07:00",
        "daily": False,
        "auto_start": False,
    },
}

PAGES = [
    ("overview", "概览", "实时状态与本次计划"),
    ("rules", "自动重连", "连接规则与巡检策略"),
    ("plan", "计划任务", "运行时段与周期"),
    ("log", "运行日志", "完整事件记录"),
    ("settings", "设置", "主题外观与后台行为"),
]


# ----------------------------------------------------------------- 小工具
# 字号阶梯：界面里只允许这几个尺寸，保证层级统一（整体按 1.18 放大，贴近 Codex 的阅读大小）
FS_SCALE = (12, 13, 14, 15, 16, 17, 18, 20, 22, 24, 26, 28)
FS_GLOBAL = 1.18


def snap_font(px: float) -> int:
    want = px * FS_GLOBAL
    return min(FS_SCALE, key=lambda v: abs(v - want))


def blend(c1: str, c2: str, t: float) -> str:
    """线性混合两个 #RRGGBB 颜色。"""
    t = max(0.0, min(1.0, t))
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02X%02X%02X" % tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


apply_palette("light")


def parse_hhmm(text):
    m = re.fullmatch(r"\s*(\d{1,2})\s*[:：]\s*(\d{1,2})\s*", str(text or ""))
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2))
    return dt.time(h, mi) if (0 <= h < 24 and 0 <= mi < 60) else None


def fmt_hhmm(t: dt.time) -> str:
    return f"{t.hour:02d}:{t.minute:02d}"


def fmt_hm(t: dt.datetime) -> str:
    return t.strftime("%H:%M")


def fmt_day(t: dt.datetime, now: dt.datetime | None = None) -> str:
    now = now or dt.datetime.now()
    d = (t.date() - now.date()).days
    if d == 0:
        return "今天"
    if d == 1:
        return "明天"
    if d == 2:
        return "后天"
    return t.strftime("%m-%d")


def fmt_clock(seconds: float) -> str:
    seconds = max(0, int(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def make_background(w: int, h: int, theme: str = "light", scale: int = 4):
    """生成雾蓝/深蓝的柔和光斑背景。顶部留出一段纯色，和系统标题栏同色无缝衔接。"""
    pal = DARK if theme == "dark" else LIGHT
    w, h = max(8, w // scale), max(8, h // scale)
    top, bot = np_hex(pal["bg_top"]), np_hex(pal["bg_bot"])
    blobs = pal["blobs"]
    img = []
    for y in range(h):
        ty = y / max(1, h - 1)
        fade = clamp((ty - 0.05) / 0.20, 0.0, 1.0)
        fade = fade * fade * (3 - 2 * fade)
        base = [top[i] + (bot[i] - top[i]) * ty for i in range(3)]
        row = bytearray()
        for x in range(w):
            r, g, b = base
            fx, fy = x / max(1, w - 1), ty
            for cx, cy, rad, col, power in blobs:
                dx, dy = (fx - cx) * (w / h if w > h else 1.0), (fy - cy)
                dist = (dx * dx + dy * dy) ** 0.5 / rad
                if dist < 1.0:
                    k = (1.0 - dist) ** 2 * power * fade
                    r += (col[0] - r) * k
                    g += (col[1] - g) * k
                    b += (col[2] - b) * k
            row += bytes((int(clamp(r, 0, 255)), int(clamp(g, 0, 255)), int(clamp(b, 0, 255))))
        img.append(bytes(row))
    out = []
    for y in range(h):
        row = bytearray()
        y0, y1 = max(0, y - 1), min(h - 1, y + 1)
        for x in range(w):
            x0, x1 = max(0, x - 1), min(w - 1, x + 1)
            acc = [0, 0, 0]
            n = 0
            for yy in (y0, y, y1):
                line = img[yy]
                for xx in (x0, x, x1):
                    p = xx * 3
                    acc[0] += line[p]; acc[1] += line[p + 1]; acc[2] += line[p + 2]
                    n += 1
            row += bytes((acc[0] // n, acc[1] // n, acc[2] // n))
        out.append(bytes(row))
    # 首行锁定为标题栏颜色，保证和系统标题栏融合
    out[0] = img[0]
    return png_bytes(w, h, out), scale


# ----------------------------------------------------------------- 配置读写
def _merge(dst: dict, src: dict) -> None:
    for k, v in src.items():
        if isinstance(v, dict) and isinstance(dst.get(k), dict):
            _merge(dst[k], v)
        elif k in dst:
            dst[k] = v


def load_cfg() -> dict:
    cfg = json.loads(json.dumps(DEFAULT_CFG))
    try:
        with open(CFG_PATH, "r", encoding="utf-8-sig") as f:
            _merge(cfg, json.load(f) or {})
    except Exception:
        pass
    for key in ("ssids", "excluded"):
        cfg[key] = [str(s).strip() for s in cfg.get(key) or [] if str(s).strip()]
    cfg["interval"] = int(clamp(int(cfg.get("interval") or 20), 3, 3600))
    cfg["fail_threshold"] = int(clamp(int(cfg.get("fail_threshold") or 3), 1, 30))
    cfg["connect_wait"] = int(clamp(int(cfg.get("connect_wait") or 15), 5, 90))
    cfg["backoff_max"] = int(clamp(int(cfg.get("backoff_max") or 300), 30, 3600))
    cfg["restart_wlan_service"] = int(clamp(int(cfg.get("restart_wlan_service") or 0), 0, 30))
    return cfg


def save_cfg(cfg: dict) -> None:
    tmp = CFG_PATH + ".tmp"
    try:
        os.makedirs(os.path.dirname(CFG_PATH), exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        os.replace(tmp, CFG_PATH)
    except Exception:
        pass


# ----------------------------------------------------------------- Win32 外观
def set_dpi_awareness() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _hwnd_of(root: tk.Tk) -> int:
    try:
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        return int(hwnd or root.winfo_id())
    except Exception:
        return 0


def style_windows(root: tk.Tk, theme: str = "light", caption_hex: str = "") -> None:
    """Win11: 圆角 + 标题栏与主界面同色 + 深色模式配套的窗口控件颜色。"""
    try:
        hwnd = _hwnd_of(root)
        dwm = ctypes.windll.dwmapi
        dark_flag = 1 if theme == "dark" else 0
        dark = ctypes.c_int(dark_flag)
        dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark), ctypes.sizeof(dark))
        corner = ctypes.c_int(2)
        dwm.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(corner), ctypes.sizeof(corner))
        c = (caption_hex or (DARK if theme == "dark" else LIGHT)["caption"]).lstrip("#")
        colorref = int(c[4:6] + c[2:4] + c[0:2], 16)
        for attr in (34, 35):          # DWMWA_BORDER_COLOR + DWMWA_CAPTION_COLOR
            v = ctypes.c_int(colorref)
            try:
                dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v), ctypes.sizeof(v))
            except Exception:
                pass
        # 标题栏文字：浅色主题深墨色，深色主题亮白
        txt = "#E7EEF7" if theme == "dark" else "#0E1B2C"
        t = txt.lstrip("#")
        tcol = ctypes.c_int(int(t[4:6] + t[2:4] + t[0:2], 16))
        try:
            dwm.DwmSetWindowAttribute(hwnd, 36, ctypes.byref(tcol), ctypes.sizeof(tcol))
        except Exception:
            pass
    except Exception:
        pass


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def pid_alive(pid: int) -> bool:
    try:
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong(0)
        k32.GetExitCodeProcess(h, ctypes.byref(code))
        k32.CloseHandle(h)
        return code.value == 259  # STILL_ACTIVE
    except Exception:
        return False


def _pill_png(w: int, h: int, pad: int, top, bot, glow, glow_a: float) -> bytes:
    """iOS 风格胶囊按钮：竖向渐变 + 顶部高光 + 柔和外发光（RGBA）。"""
    W, H = w + pad * 2, h + pad * 2
    r = h / 2.0
    cx, cy = pad + w / 2.0, pad + h / 2.0
    rows = []
    for j in range(H):
        y = j + 0.5
        row = bytearray()
        ty = clamp((y - pad) / h, 0.0, 1.0)
        for i in range(W):
            x = i + 0.5
            qx = abs(x - cx) - (w / 2.0 - r)
            qy = abs(y - cy) - (h / 2.0 - r)
            d = (max(qx, 0.0) ** 2 + max(qy, 0.0) ** 2) ** 0.5 + min(max(qx, qy), 0.0) - r
            inside = clamp(0.5 - d, 0.0, 1.0)
            cr = cg = cb = al = 0.0
            if glow_a > 0 and d > -1.0:
                ga = glow_a * max(0.0, 1.0 - max(0.0, d) / pad) ** 1.8
                cr, cg, cb, al = glow[0] / 255.0, glow[1] / 255.0, glow[2] / 255.0, ga
            if inside > 0.0:
                fr = top[0] + (bot[0] - top[0]) * ty
                fg = top[1] + (bot[1] - top[1]) * ty
                fb = top[2] + (bot[2] - top[2]) * ty
                rim = clamp(1.0 - (y - pad) / 2.2, 0.0, 1.0) * 0.32
                fr += (255 - fr) * rim; fg += (255 - fg) * rim; fb += (255 - fb) * rim
                shade = clamp((y - (pad + h - 2.6)) / 2.6, 0.0, 1.0) * 0.14
                fr *= (1 - shade); fg *= (1 - shade); fb *= (1 - shade)
                oa = inside + al * (1 - inside)
                if oa <= 0.0:
                    row += b"\x00\x00\x00\x00"
                    continue
                cr = (fr / 255.0 * inside + cr * al * (1 - inside)) / oa
                cg = (fg / 255.0 * inside + cg * al * (1 - inside)) / oa
                cb = (fb / 255.0 * inside + cb * al * (1 - inside)) / oa
                al = oa
            if al <= 0.004:
                row += b"\x00\x00\x00\x00"
            else:
                row += bytes((int(clamp(cr, 0, 1) * 255), int(clamp(cg, 0, 1) * 255),
                              int(clamp(cb, 0, 1) * 255), int(clamp(al, 0, 1) * 255)))
        rows.append(bytes(row))
    return png_rgba(W, H, rows)


def np_hex(h: str):
    return (int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16))


def pythonw_exe() -> str:
    exe = sys.executable
    cand = os.path.join(os.path.dirname(exe), "pythonw.exe")
    return cand if os.path.exists(cand) else exe


def create_shortcut(dest_dir: str, name: str = "Wifi Guard") -> str:
    """在 dest_dir 下创建指向本界面的快捷方式(.lnk)。"""
    os.makedirs(dest_dir, exist_ok=True)
    lnk = os.path.join(dest_dir, name + ".lnk")
    ico = ICON_PATH
    if not os.path.exists(ico) and not paths.IS_FROZEN:
        make_ico_file(ico)
    ico_loc = (ico + ",0") if os.path.exists(ico) else (sys.executable + ",0")
    if paths.IS_FROZEN:
        lnk_target, lnk_args, lnk_wd = sys.executable, "", str(paths.APP_ROOT)
    else:
        lnk_target = pythonw_exe()
        lnk_args = f'"{os.path.abspath(__file__)}"'
        lnk_wd = BASE_DIR
    ps = (
        "$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:LNK_PATH);"
        "$s.TargetPath=$env:LNK_TARGET;$s.Arguments=$env:LNK_ARGS;"
        "$s.WorkingDirectory=$env:LNK_WD;$s.IconLocation=$env:LNK_ICO;"
        "$s.Description='WiFi 守护 · 自动重连控制中心';$s.Save()"
    )
    env = dict(os.environ)
    env.update({
        "LNK_PATH": lnk,
        "LNK_TARGET": lnk_target,
        "LNK_ARGS": lnk_args,
        "LNK_WD": lnk_wd,
        "LNK_ICO": ico_loc,
    })
    try:
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
                       creationflags=CREATE_NO_WINDOW, timeout=30, env=env,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass
    return lnk


def startup_dir() -> str:
    return os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs\Startup")


def set_autostart(enabled: bool) -> bool:
    try:
        if enabled:
            create_shortcut(startup_dir())
        else:
            for nm in ("Wifi Guard.lnk", "WiFi 守护.lnk"):
                p = os.path.join(startup_dir(), nm)
                if os.path.exists(p):
                    os.remove(p)
        return True
    except Exception:
        return False


# ----------------------------------------------------------------- 网络探测
def probe_internet(targets=None, timeout: float = 2.0):
    """返回 (是否通, 延迟毫秒)。"""
    if wd is None:
        return None, None
    targets = targets or wd.DEFAULT_TARGETS
    for host, port in targets:
        t0 = time.perf_counter()
        try:
            with socket.create_connection((host, port), timeout=timeout):
                return True, round((time.perf_counter() - t0) * 1000, 1)
        except OSError:
            continue
    return False, None


import socket  # noqa: E402  (probe_internet 使用)


class NetProbe(threading.Thread):
    """后台轮询: 网卡状态 / 外网延迟 / 已保存配置 / 附近网络。"""

    def __init__(self, out_q: "queue.Queue", cfg_ref: dict, wake: threading.Event):
        super().__init__(daemon=True)
        self.q = out_q
        self.cfg = cfg_ref
        self.wake = wake
        self.lock = threading.Lock()
        self.want_scan = True

    def request_scan(self):
        with self.lock:
            self.want_scan = True
        self.wake.set()

    def run(self):
        i = 0
        while True:
            iface = self.cfg.get("interface", "")
            if wd is None:
                self.q.put({"state": None, "online": None, "latency": None, "import_error": WD_IMPORT_ERROR})
                time.sleep(5)
                continue
            try:
                st = wd.read_state(iface)
            except Exception as exc:
                st = wd.WlanState(error=str(exc))
            try:
                online, latency = probe_internet()
            except Exception:
                online, latency = False, None
            with self.lock:
                scan = self.want_scan or i % 6 == 0
                self.want_scan = False
            profs = nets = None
            if scan:
                try:
                    profs = wd.saved_profiles()
                except Exception:
                    profs = []
                try:
                    nets = wd.available_networks()
                except Exception:
                    nets = []
            self.q.put({"state": st, "online": online, "latency": latency,
                        "profiles": profs, "nets": nets})
            i += 1
            self.wake.wait(4.0)
            self.wake.clear()


# ----------------------------------------------------------------- 守护进程
class Daemon:
    """管理 wifi_auto_reconnect.py 子进程, 并读取它写出的 JSON 心跳。"""

    def __init__(self):
        self.proc: subprocess.Popen | None = None
        self.started_at: float | None = None
        self.external = False
        self._hb_cache = (0.0, None)

    # --- 心跳
    def heartbeat(self) -> dict | None:
        now = time.time()
        if now - self._hb_cache[0] < 0.8:
            return self._hb_cache[1]
        data = None
        try:
            if os.path.exists(STATE_PATH):
                with open(STATE_PATH, "r", encoding="utf-8-sig") as f:
                    data = json.load(f)
        except Exception:
            data = None
        self._hb_cache = (now, data)
        return data

    def fresh_hb(self, max_age: float = 25.0) -> dict | None:
        hb = self.heartbeat()
        if hb and time.time() - float(hb.get("ts") or 0) <= max_age:
            return hb
        return None

    def running(self) -> bool:
        if self.proc is not None and self.proc.poll() is None:
            return True
        hb = self.fresh_hb()
        if hb and pid_alive(int(hb.get("pid") or 0)):
            self.external = True
            return True
        self.external = False
        return False

    def start(self, args: list[str]) -> subprocess.Popen:
        try:
            os.remove(STOP_PATH)
        except OSError:
            pass
        try:
            os.remove(STATE_PATH)
        except OSError:
            pass
        self.proc = subprocess.Popen(args, cwd=BASE_DIR, creationflags=CREATE_NO_WINDOW,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.started_at = time.time()
        self.external = False
        self._hb_cache = (0.0, None)
        return self.proc

    def stop(self) -> None:
        try:
            with open(STOP_PATH, "w", encoding="utf-8") as f:
                f.write("stop")
        except Exception:
            pass
        p, self.proc = self.proc, None
        if p is not None and p.poll() is None:
            try:
                p.wait(timeout=3)
            except Exception:
                try:
                    p.terminate()
                except Exception:
                    pass
                try:
                    p.wait(timeout=2)
                except Exception:
                    pass
        hb = self.heartbeat() if self.external else None
        if self.external and hb:
            pid = int(hb.get("pid") or 0)
            # 等待它自己退出；超时则结束进程
            for _ in range(12):
                if not pid_alive(pid):
                    break
                time.sleep(0.25)
        self.started_at = None
        self.external = False
# ----------------------------------------------------------------- 主界面
class App:
    LW, LH = 1220, 815          # 逻辑尺寸(设计稿)
    SB = 248                    # 侧边栏宽
    PAD = 28
    TOP = 112                   # 正文起始 y

    def __init__(self, root: tk.Tk, selftest: bool = False):
        self.root = root
        self.selftest = selftest
        self.cfg = load_cfg()
        mode = self.cfg.get("theme")
        self.theme_mode = mode if mode in ("light", "dark", "system") else "light"
        self.theme = resolve_theme(self.theme_mode)
        apply_palette(self.theme)
        self.page = self.cfg.get("page") if self.cfg.get("page") in [p[0] for p in PAGES] else "overview"

        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        k = min(1.0, (sw - 48) / self.LW, (sh - 96) / (self.LH + 40))
        self.k = max(0.78, min(1.0, k))
        self.W, self.H = int(self.LW * self.k), int(self.LH * self.k)

        root.title(APP_NAME)
        root.geometry(f"{self.W}x{self.H}+{(sw - self.W) // 2}+{max(20, (sh - self.H) // 2 - 30)}")
        root.resizable(False, False)
        root.configure(bg=C_CAPTION)

        self.canvas = tk.Canvas(root, bg=C_BG_TOP, highlightthickness=0, bd=0,
                                width=self.W, height=self.H)
        self.canvas.pack(fill="both", expand=True)
        self.c = self.canvas

        # 运行时数据
        self.state = None
        self.online = None
        self.latency = None
        self.profiles: list[str] = []
        self.nets: list[dict] = []
        self.poll_error = ""
        self.events: list[dict] = []
        self.toast: tuple[str, str, float] | None = None
        self.picker: dict | None = None
        self.daemon = Daemon()
        self.plan = {"state": "idle", "next_start": None, "end_at": None, "started_at": None}
        self.extra_stop = False

        self._fonts: dict = {}
        self._hover: dict = {}
        self._imgs: dict = {}
        self._glass_cache: dict = {}
        self._log_pos = 0
        self._log_lines = 0
        self._last_event_ts = 0.0
        self._closing = False

        self.entries: dict = {}
        self.frames: dict = {}
        self.win: dict = {}
        self.entry_geo: dict = {}

        self.q = queue.Queue()
        self.wake = threading.Event()

        self._bg()
        self._build_widgets()
        self._bind()
        self._restore_daemon()

        NetProbe(self.q, self.cfg, self.wake).start()
        self.root.after(120, self._drain)
        self.root.after(300, self._tick)
        self.root.after(600, self._tail_log)
        self.root.after(40, self.render)
        if self.cfg["schedule"].get("auto_start"):
            self.root.after(900, self.auto_start_plan)

    # ------------------------------------------------------------ 背景与字体
    def _bg(self):
        self.c.delete("bg")
        data, _ = make_background(self.W, self.H, C_THEME_NAME, 4)
        img = tk.PhotoImage(data=base64.b64encode(data).decode("ascii"), master=self.root)
        zoom = img.zoom(4)
        self.c.create_image(0, 0, image=zoom, anchor="nw", tags=("bg",))
        self.c.tag_lower("bg")
        self._bg_img = (img, zoom)

    def f(self, px, weight="normal", family=None) -> tkfont.Font:
        px = snap_font(px)
        key = (px, weight, family)
        ft = self._fonts.get(key)
        if ft is None:
            ft = tkfont.Font(root=self.root, family=family or UI,
                             size=-max(8, int(round(px * self.k))), weight=weight)
            self._fonts[key] = ft
        return ft

    def fw(self, text, px, weight="normal", family=None) -> float:
        return self.f(px, weight, family).measure(str(text)) / self.k

    def fit(self, text, maxw, px, weight="normal") -> str:
        text = str(text or "")
        if self.fw(text, px, weight) <= maxw:
            return text
        out = text
        while out and self.fw(out + "…", px, weight) > maxw:
            out = out[:-1]
        return (out + "…") if out else "…"

    # ------------------------------------------------------------ 控件容器
    def _build_widgets(self):
        sch = self.cfg["schedule"]
        self.v_start = tk.StringVar(value=str(sch.get("start", "22:00")))
        self.v_end = tk.StringVar(value=str(sch.get("end", "07:00")))
        self.v_custom = tk.StringVar(value=str(self.cfg["interval"]))
        self.v_ssid = tk.StringVar(value="")

        for key, var, just in (("start", self.v_start, "center"),
                               ("end", self.v_end, "center"),
                               ("custom", self.v_custom, "center"),
                               ("ssid", self.v_ssid, "left")):
            fr = tk.Frame(self.c, bg=C_FIELD, bd=0, highlightthickness=0)
            en = tk.Entry(fr, textvariable=var, bd=0, relief="flat", highlightthickness=0,
                          bg=C_FIELD, fg=C_TEXT, disabledbackground=C_FIELD,
                          insertbackground=C_ACCENT,
                          font=self.f(14, "bold" if just == "center" else "normal"),
                          justify=just)
            en.pack(fill="both", expand=True, padx=9, pady=0)
            en.bind("<FocusIn>", lambda e: self.render())
            en.bind("<FocusOut>", lambda e: self._commit_entries())
            en.bind("<Return>", lambda e: (self._commit_entries(), self.root.focus_set()))
            self.frames[key] = fr
            self.entries[key] = en
            self.win[key] = self.c.create_window(0, 0, window=fr, anchor="nw", state="hidden")

        self.txt_log = tk.Text(self.c, bd=0, highlightthickness=0, wrap="none",
                               font=(MONO, -max(9, int(round(13 * self.k)))),
                               state="disabled", cursor="arrow", bg=C_LOG_BG,
                               fg=C_LOG_FG, padx=16, pady=12, spacing1=1, spacing3=2,
                               selectbackground=C_LOG_SEL, selectforeground=C_TEXT)
        self._style_log()
        self.win["log"] = self.c.create_window(0, 0, window=self.txt_log, anchor="nw", state="hidden")

    def _style_log(self):
        t = self.txt_log
        t.configure(bg=C_LOG_BG, fg=C_LOG_FG, selectbackground=C_LOG_SEL, selectforeground=C_TEXT)
        for tag, col in (("DEBUG", C_LOG_DIM), ("INFO", C_LOG_FG),
                         ("WARNING", C_LOG_WARN), ("ERROR", C_LOG_ERR)):
            t.tag_configure(tag, foreground=col)

    def _restyle_widgets(self):
        for key, fr in self.frames.items():
            fr.configure(bg=C_FIELD)
            en = self.entries[key]
            en.configure(bg=C_FIELD, fg=C_TEXT, disabledbackground=C_FIELD, insertbackground=C_ACCENT)
        self._style_log()

    def _bind(self):
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.bind("<Escape>", lambda e: self._close_picker())
        self.root.bind("<Control-r>", lambda e: self.do_check())

    # ------------------------------------------------------------ 玻璃素材
    def _photo(self, key, data: bytes):
        ph = self._imgs.get(key)
        if ph is None:
            ph = tk.PhotoImage(data=base64.b64encode(data).decode("ascii"), master=self.root)
            self._imgs[key] = ph
        return ph

    def _stretch(self, key, src, zx: int, zy: int):
        ph = self._imgs.get(key)
        if ph is None:
            ph = tk.PhotoImage(master=self.root)
            self.root.tk.call(str(ph), "copy", str(src), "-zoom", int(zx), int(zy))
            self._imgs[key] = ph
        return ph

    def _glass_corner(self, R: int, bottom: bool, hflip: bool = False):
        key = ("gc", R, bottom, hflip, C_THEME_NAME)
        hit = self._imgs.get(key)
        if hit is not None:
            return hit
        rt, rs, rb = PAL["rim_top"], PAL["rim_side"], PAL["rim_bottom"]
        gt, gb = PAL["glass_top"], PAL["glass_bot"]
        gm = (gt + gb) / 2.0
        rows = []
        for j in range(R):
            yy = j + 0.5
            t = yy / R
            fa = (gm + (gb - gm) * t) if bottom else (gt + (gm - gt) * t)
            rim_a = (rs + (rb - rs) * t) if bottom else (rt + (rs - rt) * t)
            row = bytearray()
            for i in range(R):
                xx = (R - i - 0.5) if hflip else (i + 0.5)
                d = R - math.hypot(R - xx, (0.0 if bottom else R) - yy)
                cov = clamp(d + 0.5, 0.0, 1.0)
                if cov <= 0.0:
                    row += b"\x00\x00\x00\x00"
                    continue
                ra = rim_a * clamp(1.0 - d / 1.5, 0.0, 1.0)
                a = ra + fa * (1.0 - ra)
                row += bytes((255, 255, 255, int(round(clamp(a * cov, 0.0, 1.0) * 255))))
            rows.append(bytes(row))
        return self._photo(key, png_rgba(R, R, rows))

    def _glass_strip(self, R: int, which: str):
        key = ("gs", R, which, C_THEME_NAME)
        hit = self._imgs.get(key)
        if hit is not None:
            return hit
        rt, rs, rb = PAL["rim_top"], PAL["rim_side"], PAL["rim_bottom"]
        gt, gb = PAL["glass_top"], PAL["glass_bot"]
        gm = (gt + gb) / 2.0
        if which == "center":
            a = int(round(gm * 255))
            return self._photo(key, png_rgba(1, 1, [bytes((255, 255, 255, a))]))
        rows = []
        if which in ("top", "bottom"):
            for j in range(R):
                t = j / max(1, R - 1)
                if which == "top":
                    fa = gt + (gm - gt) * t
                    ra = rt * clamp(1.0 - j / 1.5, 0.0, 1.0)
                else:
                    fa = gm + (gb - gm) * t
                    ra = rb * clamp(1.0 - (R - 1 - j) / 1.5, 0.0, 1.0)
                a = ra + fa * (1.0 - ra)
                rows.append(bytes((255, 255, 255, int(round(clamp(a, 0.0, 1.0) * 255)))))
            return self._photo(key, png_rgba(1, R, rows))
        row = bytearray()
        for i in range(R):
            k = (R - 1 - i) if which == "right" else i
            ra = rs * clamp(1.0 - k / 1.5, 0.0, 1.0)
            a = ra + gm * (1.0 - ra)
            row += bytes((255, 255, 255, int(round(clamp(a, 0.0, 1.0) * 255))))
        return self._photo(key, png_rgba(R, 1, [bytes(row)]))

    def _glass_pieces(self, W: int, H: int, R: int):
        key = ("glass", W, H, R, C_THEME_NAME)
        hit = self._glass_cache.get(key)
        if hit is not None:
            return hit
        tl, tr = self._glass_corner(R, False, False), self._glass_corner(R, False, True)
        bl, br = self._glass_corner(R, True, False), self._glass_corner(R, True, True)
        mw, mh = W - 2 * R, H - 2 * R
        out = {"tl": tl, "tr": tr, "bl": bl, "br": br, "mw": mw, "mh": mh}
        if mw > 0:
            out["top"] = self._stretch(("gz", "t", R, mw, C_THEME_NAME), self._glass_strip(R, "top"), mw, 1)
            out["bot"] = self._stretch(("gz", "b", R, mw, C_THEME_NAME), self._glass_strip(R, "bottom"), mw, 1)
        if mh > 0:
            out["left"] = self._stretch(("gz", "l", R, mh, C_THEME_NAME), self._glass_strip(R, "left"), 1, mh)
            out["right"] = self._stretch(("gz", "r", R, mh, C_THEME_NAME), self._glass_strip(R, "right"), 1, mh)
        if mw > 0 and mh > 0:
            out["mid"] = self._stretch(("gz", "c", mw, mh, C_THEME_NAME), self._glass_strip(R, "center"), mw, mh)
        self._glass_cache[key] = out
        return out

    # ------------------------------------------------------------ 绘制原语
    def S(self, v):
        return v * self.k

    def rr(self, x1, y1, x2, y2, r, fill, outline="", width=1, tags=("ui",), steps=7):
        x1, y1, x2, y2, r = self.S(x1), self.S(y1), self.S(x2), self.S(y2), self.S(r)
        r = max(0.0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
        pts = []
        for cx, cy, a0 in ((x2 - r, y1 + r, -90), (x2 - r, y2 - r, 0),
                           (x1 + r, y2 - r, 90), (x1 + r, y1 + r, 180)):
            for i in range(steps + 1):
                a = math.radians(a0 + 90 * i / steps)
                pts += [cx + r * math.cos(a), cy + r * math.sin(a)]
        return self.c.create_polygon(pts, fill=fill, outline=outline or fill,
                                     width=width if outline else 0, tags=tags)

    def alpha_rect(self, x, y, w, h, rgba, tags=("ui",)):
        """真正的半透明矩形（1x1 像素拉伸），用于侧栏、遮罩这类大面积玻璃。"""
        one = self._photo(("a1", rgba), png_rgba(1, 1, [bytes(rgba)]))
        W = max(1, int(round(self.S(w))))
        H = max(1, int(round(self.S(h))))
        ph = self._stretch(("az", rgba, W, H), one, W, H)
        return self.c.create_image(self.S(x), self.S(y), image=ph, anchor="nw", tags=tags)

    def glass_card(self, x, y, w, h, r=22, shadow=1.0, tags=("ui",)):
        if shadow:
            s_rgb = "%02X%02X%02X" % PAL["shadow_rgb"]
            k = 1.0 if shadow >= 1 else 0.6
            for i, (dy, grow, t) in enumerate(((2.0, 0.0, 0.10), (5.0, 0.0, 0.16), (8.0, -2.0, 0.10))):
                col = blend(C_BG_BOT, "#" + s_rgb, min(0.9, t * k * PAL["shadow_strength"]))
                self.rr(x + 1 - grow, y + dy, x + w - 1 + grow, y + h + dy, r, col, "", 0, tags)
        x0, y0 = self.S(x), self.S(y)
        W = max(2, int(round(self.S(w))))
        H = max(2, int(round(self.S(h))))
        R = int(max(1, min(round(self.S(r)), W // 2, H // 2)))
        p = self._glass_pieces(W, H, R)
        mw, mh = p["mw"], p["mh"]
        self.c.create_image(x0, y0, image=p["tl"], anchor="nw", tags=tags)
        self.c.create_image(x0 + W - R, y0, image=p["tr"], anchor="nw", tags=tags)
        self.c.create_image(x0, y0 + H - R, image=p["bl"], anchor="nw", tags=tags)
        self.c.create_image(x0 + W - R, y0 + H - R, image=p["br"], anchor="nw", tags=tags)
        if mw > 0:
            self.c.create_image(x0 + R, y0, image=p["top"], anchor="nw", tags=tags)
            self.c.create_image(x0 + R, y0 + H - R, image=p["bot"], anchor="nw", tags=tags)
        if mh > 0:
            self.c.create_image(x0, y0 + R, image=p["left"], anchor="nw", tags=tags)
            self.c.create_image(x0 + W - R, y0 + R, image=p["right"], anchor="nw", tags=tags)
        if mw > 0 and mh > 0:
            self.c.create_image(x0 + R, y0 + R, image=p["mid"], anchor="nw", tags=tags)

    def card(self, x, y, w, h, r=22, fill=None, shadow=1.0, border=None, tags=("ui",)):
        self.glass_card(x, y, w, h, r=r, shadow=shadow, tags=tags)
        if border is not False:
            self.rr(x, y, x + w, y + h, r, "", C_LINE if border is None else border, 1, tags)

    def text(self, x, y, s, px=13, color=None, weight="normal", anchor="nw",
             width=None, tags=("ui",), family=None, justify="left"):
        if isinstance(width, (tuple, list)):
            width, tags = None, width
        if weight in ("w", "e", "n", "s", "nw", "ne", "sw", "se", "center", "c"):
            anchor, weight = weight, "normal"
        kw = {"width": self.S(width)} if width else {}
        return self.c.create_text(self.S(x), self.S(y), text=s, fill=color or C_TEXT, anchor=anchor,
                                  font=self.f(px, weight, family), tags=tags,
                                  justify=justify, **kw)

    def line(self, x1, y1, x2, y2, color=None, w=1, tags=("ui",), dash=None):
        kw = {"dash": dash} if dash else {}
        return self.c.create_line(self.S(x1), self.S(y1), self.S(x2), self.S(y2),
                                  fill=color or C_LINE_SOFT, width=max(1, self.S(w)), tags=tags, **kw)

    def pill(self, x, y, label, fg, bg, px=11, h=22, padx=10, dot=None, tags=("ui",)):
        w = self.fw(label, px, "bold") + padx * 2 + (14 if dot else 0)
        self.rr(x, y, x + w, y + h, h / 2, bg, "", 0, tags)
        tx = x + padx + (14 if dot else 0)
        if dot:
            cy = y + h / 2
            self.c.create_oval(self.S(x + padx), self.S(cy - 3), self.S(x + padx + 6),
                               self.S(cy + 3), fill=dot, outline="", tags=tags)
        self.text(tx, y + h / 2 + 0.5, label, px, fg, "bold", "w", tags=tags)
        return w

    def _pill_photo(self, w_px: int, h_px: int, kind: str, hover: bool):
        key = ("pill", w_px, h_px, kind, hover, C_THEME_NAME)
        hit = self._imgs.get(key)
        if hit is not None:
            return hit
        pad = max(6, int(round(9 * self.k)))
        if kind == "danger":
            top = (255, 122, 112) if not hover else (255, 140, 131)
            bot = (224, 58, 48) if not hover else (238, 72, 62)
            glow, ga = (200, 40, 32), 0.30
        else:
            top = PAL["btn_hover_top"] if hover else PAL["btn_top"]
            bot = PAL["btn_hover_bot"] if hover else PAL["btn_bot"]
            glow, ga = PAL["btn_glow"], PAL["btn_glow_a"]
        ph = self._photo(key, _pill_png(w_px, h_px, pad, top, bot, glow, ga))
        self._imgs[key] = ph
        return ph

    def button(self, x, y, w, h, label, tag, cb, kind="primary", px=13, enabled=True):
        if kind in ("primary", "danger") and enabled:
            wpx, hpx = int(round(self.S(w))), int(round(self.S(h)))
            pad = max(6, int(round(9 * self.k)))
            ph = self._pill_photo(wpx, hpx, kind, False)
            img_item = self.c.create_image(self.S(x) - pad, self.S(y) - pad, image=ph,
                                           anchor="nw", tags=("ui", tag))
            shape = None
            fg = PAL["btn_fg"] if kind == "primary" else "#FFFFFF"
            lbl = self.text(x + w / 2, y + h / 2 + 0.5, label, px, fg, "bold", "center", ("ui", tag))
            hov = self._pill_photo(wpx, hpx, kind, True)
            self._hover[tag] = {"img": (img_item, ph, hov), "lbl": lbl, "hover_fg": fg}
            self.c.tag_bind(tag, "<Button-1>", lambda e: cb())
            self.c.tag_bind(tag, "<Enter>", lambda e: self._hover_in(tag))
            self.c.tag_bind(tag, "<Leave>", lambda e: self._hover_out(tag))
            return w

        pal = {
            "secondary": (C_BTN2_FILL, C_TEXT, C_BTN2_LINE, C_BTN2_HOVER),
            "ghost": (C_BTN2_FILL, C_ACCENT, "", C_BTN2_HOVER),
            "soft": (C_ACCENT_SOFT, C_ACCENT, "", C_HOVER_SOFT),
            "softred": (C_RED_SOFT, C_RED_D, "", C_HOVER_SOFTRED),
            "primary": (C_ACCENT, "#FFFFFF", "", C_ACCENT_D),
            "danger": (C_RED, "#FFFFFF", "", C_RED_D),
        }[kind]
        fill, fg, border, hover = pal
        if not enabled:
            fill, fg, border = C_DIS_FILL, C_TEXT3, ""
        if border:
            shape = self.rr(x, y, x + w, y + h, h / 2, fill, border, 1, ("ui", tag))
        else:
            shape = self.rr(x, y, x + w, y + h, h / 2, fill, "", 0, ("ui", tag))
        lbl = self.text(x + w / 2, y + h / 2 + 0.5, label, px, fg, "bold", "center", ("ui", tag))
        if enabled:
            self._hover[tag] = {"shape": shape, "lbl": lbl, "fill": fill, "hover": hover, "fg": fg}
            self.c.tag_bind(tag, "<Button-1>", lambda e: cb())
            self.c.tag_bind(tag, "<Enter>", lambda e: self._hover_in(tag))
            self.c.tag_bind(tag, "<Leave>", lambda e: self._hover_out(tag))
        return w

    def _hover_in(self, tag):
        h = self._hover.get(tag)
        if not h:
            return
        try:
            if h.get("img"):
                item, _norm, hov = h["img"]
                self.c.itemconfigure(item, image=hov)
            elif h.get("shape") is not None:
                self.c.itemconfigure(h["shape"], fill=h["hover"])
            if h.get("lbl") is not None and h.get("hover_fg"):
                self.c.itemconfigure(h["lbl"], fill=h["hover_fg"])
        except tk.TclError:
            pass
        self.c.configure(cursor="hand2")

    def _hover_out(self, tag):
        h = self._hover.get(tag)
        if not h:
            return
        try:
            if h.get("img"):
                item, norm, _hov = h["img"]
                self.c.itemconfigure(item, image=norm)
            elif h.get("shape") is not None:
                self.c.itemconfigure(h["shape"], fill=h["fill"])
            if h.get("lbl") is not None and h.get("fg"):
                self.c.itemconfigure(h["lbl"], fill=h["fg"])
        except tk.TclError:
            pass
        self.c.configure(cursor="")

    def toggle(self, x, y, on, tag, cb, enabled=True):
        w, h = 46, 27
        track = PAL["toggle_on"] if on else C_TRACK_OFF
        if not enabled:
            track = C_DISABLED
        self.rr(x, y, x + w, y + h, h / 2, track, "", 0, ("ui", tag))
        kx = x + w - h / 2 - 2.5 if on else x + h / 2 + 2.5
        self.c.create_oval(self.S(kx - h / 2 + 3.5), self.S(y + 3.5),
                           self.S(kx + h / 2 - 3.5), self.S(y + h - 3.5),
                           fill=C_KNOB, outline="", tags=("ui", tag))
        if enabled:
            self.c.tag_bind(tag, "<Button-1>", lambda e: cb())
            self.c.tag_bind(tag, "<Enter>", lambda e: self.c.configure(cursor="hand2"))
            self.c.tag_bind(tag, "<Leave>", lambda e: self.c.configure(cursor=""))
        return w

    def segmented(self, x, y, w, h, options, current, name, cb, enabled=True, px=12):
        self.rr(x, y, x + w, y + h, h / 2, C_TRACK, "", 0)
        n = len(options)
        sw_ = (w - 6) / n
        for i, (val, lab) in enumerate(options):
            sx = x + 3 + i * sw_
            tag = f"seg:{name}:{val}"
            sel = (val == current)
            if sel:
                self.rr(sx + 0.5, y + 3.5, sx + sw_ - 0.5, y + h - 3.5, (h - 7) / 2,
                        C_CARD_HI, C_HAIRLINE, 1, ("ui", tag))
            self.text(sx + sw_ / 2, y + h / 2 + 0.5, lab, px,
                      C_TEXT if sel else (C_TEXT2 if enabled else C_TEXT4),
                      "bold" if sel else "normal", "center", ("ui", tag))
            if enabled:
                self.c.tag_bind(tag, "<Button-1>", lambda e, v=val: cb(v))
                self.c.tag_bind(tag, "<Enter>", lambda e: self.c.configure(cursor="hand2"))
                self.c.tag_bind(tag, "<Leave>", lambda e: self.c.configure(cursor=""))

    def stepper(self, x, y, w, value, unit, tag, on_dec, on_inc, enabled=True, h=32):
        self.rr(x, y, x + w, y + h, h / 2, C_FIELD, "", 0)
        for sgn, cb in ((-1, on_dec), (1, on_inc)):
            bx = x + (0 if sgn < 0 else w - 26)
            t = f"{tag}:{sgn}"
            self.rr(bx + 3, y + 3, bx + 26, y + h - 3, (h - 6) / 2, C_CARD_HI, C_HAIRLINE, 1, ("ui", t))
            self.text(bx + 14.5, y + h / 2 + 0.5, "-" if sgn < 0 else "+", 14, C_TEXT2, "bold",
                      "center", ("ui", t))
            if enabled:
                self.c.tag_bind(t, "<Button-1>", lambda e, c=cb: c())
                self.c.tag_bind(t, "<Enter>", lambda e: self.c.configure(cursor="hand2"))
                self.c.tag_bind(t, "<Leave>", lambda e: self.c.configure(cursor=""))
        self.text(x + w / 2, y + h / 2 + 0.5, str(value).strip(), 13, C_TEXT, "bold",
                  "center", ("ui", tag))

    def bars(self, x, y, pct, color=None, h=13, gap=2.6, bw=4):
        pct = 0 if pct is None else max(0, min(100, int(pct)))
        for i in range(4):
            bh = h * (0.36 + 0.22 * i)
            bx = x + i * (bw + gap)
            on = pct >= (i * 25 + 12)
            self.rr(bx, y + h - bh, bx + bw, y + h, 1.2, (color or C_ACCENT) if on else C_BAR_OFF, "", 0)

    def divider(self, x, y, w, color=None):
        self.line(x, y, x + w, y, color or C_LINE_SOFT, 1)

    # ------------------------------------------------------------ 窗口同步
    def place(self, key, x, y, w, h):
        self.entry_geo[key] = (x, y, w, h)

    def _sync_windows(self):
        for key, iid in self.win.items():
            geo = self.entry_geo.get(key)
            if self.picker and key != "ssid":
                geo = None
            if not geo:
                self.c.itemconfigure(iid, state="hidden")
                continue
            x, y, w, h = geo
            self.c.coords(iid, self.S(x), self.S(y))
            self.c.itemconfigure(iid, width=self.S(w), height=self.S(h), state="normal")
            self.c.tag_raise(iid)

    # ------------------------------------------------------------ 渲染入口
    def render(self):
        if self._closing:
            return
        self.c.delete("ui")
        self._hover.clear()
        self.entry_geo.clear()
        self._draw_sidebar()
        self._draw_header()
        if self.page == "overview":
            self._page_overview()
        elif self.page == "rules":
            self._page_rules()
        elif self.page == "plan":
            self._page_plan()
        elif self.page == "settings":
            self._page_settings()
        else:
            self._page_log()
        self._draw_toast()
        if self.picker:
            self._draw_picker()
        self._sync_windows()
        if self.page == "log":
            self._fill_log_widget()

    # ------------------------------------------------------------ 侧边栏
    def _wifi_glyph(self, cx, cy, size, color, tags=("ui",), width=2.0):
        """WiFi 弧线（上开口朝上），(cx, cy) 是整个图形的视觉中心。"""
        oy = cy + size * 0.36          # 弧心略低于中心，让弧线+圆点整体居中
        for i, r in enumerate((0.34, 0.58, 0.82)):
            rad = size * r
            w = max(1, self.S(width * (1.0 - 0.15 * i)))
            self.c.create_arc(self.S(cx - rad), self.S(oy - rad), self.S(cx + rad),
                              self.S(oy + rad), start=45, extent=90, style="arc",
                              outline=color, width=w, tags=tags)
        d = size * 0.115
        self.c.create_oval(self.S(cx - d), self.S(oy - d), self.S(cx + d), self.S(oy + d),
                           fill=color, outline="", tags=tags)

    def _icon_photo(self, px: int):
        key = ("icon", px)
        ph = self._imgs.get(key)
        if ph is None:
            ph = tk.PhotoImage(data=base64.b64encode(app_icon_png(px)).decode("ascii"), master=self.root)
            self._imgs[key] = ph
        return ph

    def _draw_sidebar(self):
        H = self.LH
        self.alpha_rect(0, 0, self.SB, H, PAL["sidebar_rgba"])
        self.c.create_line(self.S(self.SB), 0, self.S(self.SB), self.S(H),
                           fill=C_SIDEBAR_LINE, width=max(1, self.S(1)), tags="ui")

        # Logo（新镂空盾牌图标）
        logo = self._icon_photo(max(24, int(round(self.S(38)))))
        self.c.create_image(self.S(23), self.S(23), image=logo, anchor="nw", tags="ui")
        self.text(70, 26, APP_NAME, 16, C_TEXT, "bold")
        self.text(70, 48, "自动重连控制中心", 11, C_TEXT3)

        # 导航
        y = 92
        for key, label, _sub in PAGES:
            sel = (key == self.page)
            tag = f"nav:{key}"
            if sel:
                self.glass_card(14, y + 2, 220, 42, r=13, shadow=0, tags=("ui", tag))
                self.rr(14, y + 13, 17.5, y + 33, 1.75, C_ACCENT, "", 0, ("ui", tag))
                shape = None
            else:
                shape = self.rr(14, y + 2, 234, y + 44, 13, C_SIDEBAR, "", 0, ("ui", tag))
            icon_col = C_ACCENT if sel else C_NAV_ICON
            ix, iy = 40, y + 23
            self._nav_icon(key, ix, iy, icon_col, ("ui", tag))
            self.text(64, y + 23 + 0.5, label, 13, C_TEXT if sel else C_TEXT2,
                      "bold" if sel else "normal", "w", ("ui", tag))
            if not sel:
                self._hover[tag] = {"shape": shape, "lbl": None, "fill": C_SIDEBAR, "hover": C_NAV_HOVER}
            self.c.tag_bind(tag, "<Button-1>", lambda e, p=key: self.goto(p))
            self.c.tag_bind(tag, "<Enter>", lambda e, t=tag: self._hover_in(t))
            self.c.tag_bind(tag, "<Leave>", lambda e, t=tag: self._hover_out(t))
            y += 48

        # 底部状态卡
        info = self.status_info()
        cy = H - 348
        self.card(16, cy, 216, 182, r=16, shadow=0.6)
        self.text(34, cy + 18, "守护状态", 11, C_TEXT3)
        if info["running"]:
            self.pill(34, cy + 38, "运行中", C_GREEN_D, C_GREEN_SOFT, dot=C_GREEN)
            self.text(34, cy + 76, fmt_clock(info["uptime"]), 20, C_TEXT, "bold")
            self.text(34, cy + 110, "已持续守护", 11, C_TEXT3)
            nxt = info.get("next_check")
            tail = f"下次巡检 {max(0, int(nxt))} 秒后" if nxt is not None else "巡检中…"
        elif info["waiting"]:
            self.pill(34, cy + 38, "等待开始", C_ORANGE_D, C_ORANGE_SOFT, dot=C_ORANGE)
            ns = info.get("next_start")
            if ns:
                self.text(34, cy + 78, fmt_hm(ns), 20, C_TEXT, "bold")
                self.text(34, cy + 112, f"{fmt_day(ns)} 自动开始", 11, C_TEXT3)
            tail = ""
        else:
            self.pill(34, cy + 38, "未启动", C_TEXT2, C_SOFT2, dot=C_DOT_MUTED)
            self.text(34, cy + 76, "未运行", 20, C_TEXT4, "bold")
            self.text(34, cy + 112, "还没有开始守护", 11, C_TEXT3)
            tail = ""
        if tail:
            self.text(34, cy + 136, tail, 11.5, C_TEXT2)

        # 小贴士
        ty = H - 154
        self.card(16, ty, 216, 138, r=16, shadow=0.6)
        self.text(34, ty + 16, "小贴士", 11, C_TEXT3)
        self.text(34, ty + 40, self.tip_text(), 11, C_TEXT2, width=184)

    def _nav_icon(self, key, cx, cy, col, tags):
        lw = max(1, self.S(1.7))
        if key == "overview":
            for i in range(2):
                for j in range(2):
                    bx = cx - 8 + i * 8.6
                    by = cy - 8 + j * 8.6
                    self.rr(bx, by, bx + 7, by + 7, 2.0, col, "", 0, tags)
        elif key == "rules":
            self._wifi_glyph(cx, cy, 11.5, col, tags, width=1.75)
        elif key == "plan":
            self.c.create_oval(self.S(cx - 9), self.S(cy - 9), self.S(cx + 9), self.S(cy + 9),
                               outline=col, width=lw, tags=tags)
            self.c.create_line(self.S(cx), self.S(cy), self.S(cx), self.S(cy - 5.2),
                               fill=col, width=lw, tags=tags)
            self.c.create_line(self.S(cx), self.S(cy), self.S(cx + 4.2), self.S(cy + 2.2),
                               fill=col, width=lw, tags=tags)
        elif key == "settings":
            for yy, kx in ((cy - 6.5, cx + 3.8), (cy, cx - 3.4), (cy + 6.5, cx + 1.4)):
                self.c.create_line(self.S(cx - 9), self.S(yy), self.S(cx + 9), self.S(yy),
                                   fill=col, width=lw, tags=tags)
                self.c.create_oval(self.S(kx - 2.7), self.S(yy - 2.7), self.S(kx + 2.7), self.S(yy + 2.7),
                                   fill=col, outline="", tags=tags)
        else:
            for i in range(3):
                yy = cy - 7 + i * 7
                self.c.create_line(self.S(cx - 9), self.S(yy), self.S(cx + 9), self.S(yy),
                                   fill=col, width=lw, tags=tags)

    def _draw_header(self):
        x = self.SB + self.PAD
        title, sub = next((t, s) for k, t, s in PAGES if k == self.page)
        info = self.status_info()
        self.text(x, 24, title, 23, C_TEXT, "bold")
        self.text(x, 58, sub, 12, C_TEXT3)

        bw, bh = 136, 40
        bx = self.LW - self.PAD - bw
        if self.plan["state"] == "running":
            self.button(bx, 28, bw, bh, "停止守护", "act:primary", self.cb_primary, "softred")
        elif self.plan["state"] == "waiting":
            self.button(bx, 28, bw, bh, "取消计划", "act:primary", self.cb_primary, "secondary")
        else:
            self.button(bx, 28, bw, bh, "开始守护", "act:primary", self.cb_primary, "primary")

        if self.page == "overview":
            self.button(bx - 12 - 112, 28, 112, bh, "立即检查", "act:check", self.do_check, "secondary")
            self.button(bx - 12 - 112 - 12 - 112, 28, 112, bh, "一键切换", "act:switch", self.do_switch, "secondary")
        elif self.page == "log":
            self.button(bx - 12 - 104, 28, 104, bh, "打开日志", "act:openlog", self.open_log, "secondary")

    # ------------------------------------------------------------ 概览页
    def _page_overview(self):
        x0, w = self.SB + self.PAD, self.LW - self.SB - self.PAD * 2
        st = self.state
        connected = bool(st and st.connected)
        ssid = (st.ssid if st else "") or ""
        sig = st.signal if st else None
        iface = (st.iface if st else "") or ""

        # --- 卡1 当前网络
        y, cw, ch = self.TOP, 280, 176
        self.card(x0, y, cw, ch)
        self.text(x0 + 20, y + 18, "当前网络", 15, C_TEXT, "bold")
        if connected:
            self.pill(x0 + cw - 20 - 74, y + 14, "已连接", C_GREEN_D, C_GREEN_SOFT, px=10.5, h=22)
            self.text(x0 + 20, y + 46, self.fit(ssid or "(未知 SSID)", cw - 40, 20, "bold"),
                      20, C_TEXT, "bold")
            self.bars(x0 + 20, y + 92, sig, C_ACCENT, h=15, bw=4.4, gap=3)
            pct = f"{sig}%" if sig is not None else "信号未知"
            self.text(x0 + 54, y + 99, pct, 13.5, C_TEXT, "bold", "w")
            self.text(x0 + 54 + self.fw(pct, 13.5, "bold") + 8, y + 100, "信号强度", 11, C_TEXT3, "w")
            self.text(x0 + 20, y + 132, f"网卡 {iface or 'WLAN'}", 11, C_TEXT3)
        elif st is not None and st.error:
            self.pill(x0 + cw - 20 - 74, y + 14, "不可读", C_TEXT2, C_SOFT2, px=10.5, h=22)
            self.text(x0 + 20, y + 48, "读不到无线网卡", 17, C_TEXT, "bold")
            self.text(x0 + 20, y + 84, "可能是 WLAN 服务未启动、缺少\n「位置服务」权限，或没有无线网卡。",
                      11.5, C_TEXT2, width=cw - 44)
            self.link(x0 + 20, y + 140, "打开位置服务设置", "link:loc", self.open_location)
        else:
            self.pill(x0 + cw - 20 - 74, y + 14, "未连接", C_TEXT2, C_SOFT2, px=10.5, h=22)
            self.text(x0 + 20, y + 48, "未连接", 20, C_TEXT2, "bold")
            self.text(x0 + 20, y + 84, "WiFi 当前处于断开状态。", 11.5, C_TEXT3)
            self.text(x0 + 20, y + 132, f"网卡 {iface or 'WLAN'}", 11, C_TEXT3)

        # --- 卡2 外网
        x2 = x0 + cw + 18
        self.card(x2, y, cw, ch)
        self.text(x2 + 20, y + 18, "外网连通", 15, C_TEXT, "bold")
        if self.online is None:
            self.text(x2 + 20, y + 46, "检测中…", 20, C_TEXT2, "bold")
            self.text(x2 + 20, y + 100, "正在探测外网可达性", 11.5, C_TEXT3)
        elif self.online:
            self.pill(x2 + cw - 20 - 66, y + 14, "正常", C_GREEN_D, C_GREEN_SOFT, px=10.5, h=22, dot=C_GREEN)
            self.text(x2 + 20, y + 46, "畅通", 20, C_GREEN_D, "bold")
            lat = f"{self.latency:.0f} ms" if self.latency is not None else "--"
            self.text(x2 + 20, y + 92, lat, 20, C_TEXT, "bold")
            self.text(x2 + 20 + self.fw(lat, 20, "bold") + 10, y + 100, "握手延迟", 11, C_TEXT3)
            self.text(x2 + 20, y + 132, "探测节点 223.5.5.5:443", 11, C_TEXT3)
        else:
            self.pill(x2 + cw - 20 - 66, y + 14, "异常", C_RED_D, C_RED_SOFT, px=10.5, h=22, dot=C_RED)
            self.text(x2 + 20, y + 46, "不可达", 20, C_RED, "bold")
            self.text(x2 + 20, y + 84, "WiFi 可能已断开，或出现了\n「连上但上不了网」的假连接。", 11.5, C_TEXT2, width=cw - 44)

        # --- 卡3 守护
        x3 = x2 + cw + 18
        self.card(x3, y, cw, ch)
        self.text(x3 + 20, y + 18, "守护状态", 15, C_TEXT, "bold")
        info = self.status_info()
        if info["running"]:
            self.pill(x3 + cw - 20 - 76, y + 14, "运行中", C_GREEN_D, C_GREEN_SOFT, px=10.5, h=22, dot=C_GREEN)
            self.text(x3 + 20, y + 46, "守护中", 20, C_TEXT, "bold")
            self.text(x3 + 20, y + 92, fmt_clock(info["uptime"]), 24, C_TEXT, "bold")
            self.text(x3 + 20, y + 132, f"每 {self.cfg['interval']} 秒巡检一次", 11, C_TEXT3)
        elif info["waiting"]:
            self.pill(x3 + cw - 20 - 84, y + 14, "等待开始", C_ORANGE_D, C_ORANGE_SOFT, px=10.5, h=22, dot=C_ORANGE)
            ns = info.get("next_start")
            self.text(x3 + 20, y + 46, "等待开始", 20, C_TEXT, "bold")
            self.text(x3 + 20, y + 92, fmt_hm(ns) if ns else "--:--", 24, C_TEXT, "bold")
            self.text(x3 + 20, y + 132, f"{fmt_day(ns)} 自动启动" if ns else "", 11.5, C_TEXT3)
        else:
            self.pill(x3 + cw - 20 - 72, y + 14, "已停止", C_TEXT2, C_SOFT2, px=10.5, h=22, dot=C_DOT_MUTED)
            self.text(x3 + 20, y + 46, "未启动", 20, C_TEXT2, "bold")
            self.text(x3 + 20, y + 84, "点击右上角「开始守护」\n按当前规则自动重连", 11.5, C_TEXT3)

        # --- 计划卡 + 规则卡
        y2 = self.TOP + ch + 18
        lw = 548
        self.card(x0, y2, lw, 196)
        self.text(x0 + 20, y2 + 18, "本次计划", 15, C_TEXT, "bold")
        self.link(x0 + lw - 20, y2 + 18, "调整计划", "link:plan", lambda: self.goto("plan"), anchor="ne")
        self.text(x0 + lw - 20 - self.fw("调整计划", 11.5, "bold") - 10, y2 + 20,
                  "时间轴示意 ·", 11, C_TEXT3, anchor="ne")
        sch = self.cfg["schedule"]
        start_txt = "立即开始" if sch["mode"] == "now" else (
            (f"{fmt_day(self.plan['next_start'])} " if self.plan.get("next_start") else "") + str(sch.get("start", "")))
        if self.plan["state"] == "waiting" and self.plan.get("next_start"):
            start_txt = f"{fmt_day(self.plan['next_start'])} {fmt_hm(self.plan['next_start'])}"
        elif self.plan["state"] == "running" and self.plan.get("started_at"):
            start_txt = f"已开始 · {self.plan['started_at'].strftime('%H:%M')}"
        if sch["end_mode"] != "at":
            end_txt = "永不结束"
        elif self.plan.get("end_at"):
            end_txt = f"{fmt_day(self.plan['end_at'])} {fmt_hm(self.plan['end_at'])}"
        else:
            end_txt = str(sch.get("end", ""))
        freq_txt = f"每 {self.cfg['interval']} 秒"
        cols = [("开始", start_txt, C_ACCENT), ("结束", end_txt, C_TEXT), ("检查频率", freq_txt, C_TEXT)]
        for i, (lab, val, col) in enumerate(cols):
            cxx = x0 + 20 + i * 176
            self.text(cxx, y2 + 46, lab, 11, C_TEXT3)
            self.text(cxx, y2 + 66, self.fit(val, 158, 14, "bold"), 14, col, "bold")

        # 24 小时时间轴
        tx1, tx2 = x0 + 20, x0 + lw - 20
        ty = y2 + 132
        self._plan_bar(tx1 + 8, ty, tx2 - tx1 - 16, 16)
        for hh in (0, 6, 12, 18, 24):
            xx = tx1 + (tx2 - tx1) * hh / 24
            self.text(xx, ty + 36, f"{hh:02d}:00", 10, C_TEXT3,
                      anchor="center" if 0 < hh < 24 else ("nw" if hh == 0 else "ne"))
        # 时间轴只是示意：点它直接去「计划任务」调整
        self.c.tag_bind("timeline", "<Button-1>", lambda e: self.goto("plan"))
        self.c.tag_bind("timeline", "<Enter>", lambda e: self.c.configure(cursor="hand2"))
        self.c.tag_bind("timeline", "<Leave>", lambda e: self.c.configure(cursor=""))

        # 规则卡
        x4 = x0 + lw + 18
        rw = w - lw - 18
        self.card(x4, y2, rw, 196)
        self.text(x4 + 20, y2 + 18, "连接规则", 15, C_TEXT, "bold")
        self.link(x4 + rw - 20, y2 + 18, "修改", "link:rules", lambda: self.goto("rules"), anchor="ne")
        yy = y2 + 48
        if self.cfg["whitelist_enabled"] and self.cfg["ssids"]:
            self.text(x4 + 20, yy, "只连", 11.5, C_ACCENT, "bold")
            names = "、".join(self.cfg["ssids"])
            self.text(x4 + 20, yy + 22, self.fit(names, rw - 40, 13, "bold"), 13, C_TEXT, "bold")
        else:
            self.text(x4 + 20, yy, "自动选择", 11.5, C_TEXT3, "bold")
            self.text(x4 + 20, yy + 22, "信号最强的已保存网络", 12.5, C_TEXT2)
        yy += 62
        if self.cfg["blacklist_enabled"] and self.cfg["excluded"]:
            self.text(x4 + 20, yy, "永不连接", 11.5, C_RED, "bold")
            names = "、".join(self.cfg["excluded"])
            self.text(x4 + 20, yy + 22, self.fit(names, rw - 40, 13, "bold"), 13, C_TEXT, "bold")
        else:
            self.text(x4 + 20, yy, "黑名单", 11.5, C_TEXT3, "bold")
            self.text(x4 + 20, yy + 22, "未启用", 12.5, C_TEXT3)
        yy += 62
        self.pill(x4 + 20, yy, f"每 {self.cfg['interval']} 秒检查", C_TEXT2, C_SOFT, px=10.5, h=24)

        # --- 最近事件
        y3 = y2 + 196 + 18
        eh = self.LH - y3 - self.PAD
        self.card(x0, y3, w, eh)
        self.text(x0 + 20, y3 + 18, "最近事件", 15, C_TEXT, "bold")
        self.link(x0 + w - 20, y3 + 18, "查看全部日志", "link:log", lambda: self.goto("log"), anchor="ne")
        stats = self.today_stats()
        sx = x0 + 20
        for lab, val, col in (("今日断网", stats["outage"], C_TEXT),
                              ("自动重连", stats["fix"], C_TEXT),
                              ("最近恢复", stats["last_ok"],
                               C_GREEN_D if stats["last_ok"] != "--" else C_TEXT3)):
            self.text(sx, y3 + 46, lab, 11, C_TEXT3)
            self.text(sx, y3 + 63, val, 14, col, "bold")
            sx += 150
        self.divider(x0 + 20, y3 + 94, w - 40)
        evs = self.recent_events(4)
        if not evs:
            self.rr(x0 + 20, y3 + 110, x0 + 58, y3 + 148, 12, C_SOFT, "", 0)
            self._wifi_glyph(x0 + 39, y3 + 134, 11, C_TEXT4, width=1.5)
            self.text(x0 + 72, y3 + 114, "还没有事件记录", 13, C_TEXT2, "bold")
            self.text(x0 + 72, y3 + 134, "点击「开始守护」后，断网、重连、恢复都会记录在这里。",
                      11.5, C_TEXT3)
        else:
            ry = y3 + 106
            for ev in evs:
                kind = ev.get("kind", "info")
                col = {"info": C_ACCENT, "ok": C_GREEN, "warn": C_ORANGE,
                       "error": C_RED, "stop": C_TEXT3}.get(kind, C_ACCENT)
                self.c.create_oval(self.S(x0 + 22), self.S(ry + 7), self.S(x0 + 30),
                                   self.S(ry + 15), fill=col, outline="", tags="ui")
                t = time.strftime("%H:%M:%S", time.localtime(ev.get("ts") or 0))
                self.text(x0 + 40, ry + 11, t, 11.5, C_TEXT3, anchor="w", family=MONO)
                self.text(x0 + 112, ry + 11, self.fit(ev.get("text", ""), w - 150, 12.5),
                          12.5, C_TEXT, anchor="w")
                ry += 31

    def link(self, x, y, text, tag, cb, px=11.5, anchor="nw", color=C_ACCENT):
        item = self.text(x, y, text, px, color, "bold", anchor, ("ui", tag))
        self._hover[tag] = {"shape": None, "lbl": item, "fill": color, "hover": color, "fg": color, "hover_fg": C_ACCENT_D}
        self.c.tag_bind(tag, "<Button-1>", lambda e: cb())
        self.c.tag_bind(tag, "<Enter>", lambda e: self._hover_in(tag))
        self.c.tag_bind(tag, "<Leave>", lambda e: self._hover_out(tag))
        return item

    def _plan_bar(self, x, y, w, h, tags=("ui", "timeline")):
        """24 小时时间轴（只示意、不可拖动）：实心段=计划守护时段，细竖线=当前时间。"""
        sch = self.cfg["schedule"]
        self.rr(x, y, x + w, y + h, h / 2, C_TRACK, "", 0, tags)
        segs = []
        full = False
        if sch.get("mode") == "now":
            if sch.get("end_mode") == "at":
                et = parse_hhmm(sch.get("end"))
                if et:
                    now = dt.datetime.now()
                    s0 = (now.hour * 60 + now.minute) / 1440.0
                    e0 = (et.hour * 60 + et.minute) / 1440.0
                    segs = [(s0, e0)] if e0 > s0 else [(s0, 1.0), (0.0, e0)]
            else:
                full = True
        else:
            st = parse_hhmm(sch.get("start"))
            if st:
                s0 = (st.hour * 60 + st.minute) / 1440.0
                if sch.get("end_mode") == "at":
                    et = parse_hhmm(sch.get("end"))
                    if et:
                        e0 = (et.hour * 60 + et.minute) / 1440.0
                        segs = [(s0, e0)] if e0 > s0 else [(s0, 1.0), (0.0, e0)]
                    else:
                        segs = [(s0, 1.0)]
                else:
                    segs = [(s0, 1.0)]
        if full:
            self.rr(x, y, x + w, y + h, h / 2, C_BAR_FILL, "", 0, tags)
        for a, b in segs:
            if b - a > 0.004:
                self.rr(x + w * a, y, x + w * b, y + h, h / 2, C_BAR_FILL, "", 0, tags)
        # 当前时间：一根细竖线 + 上方“现在 HH:MM”，不再用圆点（避免看起来像滑块）
        now = dt.datetime.now()
        nx = x + w * (now.hour * 60 + now.minute) / 1440.0
        self.c.create_line(self.S(nx), self.S(y - 4), self.S(nx), self.S(y + h + 4),
                           fill=C_TEXT, width=max(1, self.S(1.3)), tags=tags)
        lbl = f"现在 {now.hour:02d}:{now.minute:02d}"
        lx = clamp(nx, x + self.fw(lbl, 10.5) / 2 + 2, x + w - self.fw(lbl, 10.5) / 2 - 2)
        self.text(lx, y - 5, lbl, 10.5, C_TEXT2, "bold", "s", tags=tags)

    # ------------------------------------------------------------ 规则页
    def _chip(self, x, y, label, tag, on_remove, color, bg):
        tw = self.fw(label, 12.5, "bold")
        w = tw + 56
        self.rr(x, y, x + w, y + 30, 15, bg, "", 0, ("ui", tag))
        self.text(x + 14, y + 15.5, label, 12.5, color, "bold", "w", ("ui", tag))
        wt = tag + ":x"
        self.rr(x + w - 27, y + 4, x + w - 4, y + 26, 11, "#FFFFFF", "", 0, ("ui", wt))
        self.text(x + w - 15.5, y + 15, "×", 12.5, color, "bold", "center", ("ui", wt))
        self.c.tag_bind(wt, "<Button-1>", lambda e: on_remove())
        self.c.tag_bind(tag, "<Enter>", lambda e: self.c.configure(cursor="hand2"))
        self.c.tag_bind(wt, "<Enter>", lambda e: self.c.configure(cursor="hand2"))
        self.c.tag_bind(tag, "<Leave>", lambda e: self.c.configure(cursor=""))
        self.c.tag_bind(wt, "<Leave>", lambda e: self.c.configure(cursor=""))
        return w

    def _add_chip(self, x, y, label, tag, cb):
        w = self.fw(label, 12, "bold") + 34
        self.rr(x, y, x + w, y + 30, 15, C_BTN2_FILL, C_CHIP_LINE, 1, ("ui", tag))
        self.text(x + w / 2, y + 15.5, label, 12, C_ACCENT, "bold", "center", ("ui", tag))
        self._hover[tag] = {"shape": self.c.find_withtag(tag)[0], "lbl": None, "fill": C_BTN2_FILL, "hover": C_ACCENT_SOFT}
        self.c.tag_bind(tag, "<Button-1>", lambda e: cb())
        self.c.tag_bind(tag, "<Enter>", lambda e: self._hover_in(tag))
        self.c.tag_bind(tag, "<Leave>", lambda e: self._hover_out(tag))
        return w

    def _chips_block(self, x, y, maxw, key, kind, add_label, rows=2):
        items = self.cfg[key]
        color = C_ACCENT if kind == "white" else C_RED
        bg = C_ACCENT_SOFT if kind == "white" else C_RED_SOFT
        cx, cy = x, y
        placed = 0
        for i, s in enumerate(items):
            tw = self.fw(s, 12.5, "bold") + 56
            if cx > x and cx + tw > x + maxw:
                cx, cy = x, cy + 38
            if cy + 30 > y + rows * 38 - 8:
                break
            self._chip(cx, cy, self.fit(s, 260, 12.5, "bold"), f"chip:{kind}:{i}",
                       lambda i=i, k=kind: self.remove_ssid(k, i), color, bg)
            cx += tw + 8
            placed += 1
        aw = self.fw(add_label, 12, "bold") + 34
        if cx > x and cx + aw > x + maxw:
            cx, cy = x, cy + 38
        if cy + 30 <= y + rows * 38 - 8:
            self._add_chip(cx, cy, add_label, f"add:{kind}", lambda: self.open_picker(kind))
            cx += aw + 8
        if placed < len(items):
            self.text(x + maxw, cy + 15, f"… 另有 {len(items) - placed} 个", 11.5, C_TEXT3,
                      anchor="e")
        return cy + 30

    def _page_rules(self):
        x0, w = self.SB + self.PAD, self.LW - self.SB - self.PAD * 2

        # --- 首选 WiFi
        y, ch = self.TOP, 184
        self.card(x0, y, w, ch)
        self.text(x0 + 20, y + 18, "首选 WiFi", 15, C_TEXT, "bold")
        self.text(x0 + 20, y + 42, "开启后只连接下面列表里的 WiFi，按顺序依次尝试；其它网络一律不连。",
                  11.5, C_TEXT3)
        self.toggle(x0 + w - 20 - 46, y + 16, self.cfg["whitelist_enabled"], "tog:white",
                    lambda: self.flip("whitelist_enabled"))
        on = self.cfg["whitelist_enabled"]
        st = self.state
        reserve = 0
        if st and st.connected and st.ssid and st.ssid.lower() not in [x.lower() for x in self.cfg["ssids"]]:
            lab2 = f"加入当前 {self.fit(st.ssid, 88, 11.5, 'bold')}"
            bw2 = self.fw(lab2, 11.5, "bold") + 30
            reserve = bw2 + 14
            self._add_chip(x0 + w - 20 - bw2, y + 80, lab2, "add:current",
                           lambda: self.add_ssid("white", st.ssid))
        if on and not self.cfg["ssids"]:
            self.text(x0 + 20, y + 88, "名单还是空的 —— 点右边的「添加 WiFi」，从附近网络里挑一个。",
                      12, C_ORANGE_D, "bold")
            self._add_chip(x0 + w - 20 - self.fw("添加 WiFi", 12, "bold") - 34, y + 78,
                           "添加 WiFi", "add:white", lambda: self.open_picker("white"))
        else:
            self._chips_block(x0 + 20, y + 80, w - 40 - reserve, "ssids", "white", "添加 WiFi")
            if not on and not self.cfg["ssids"]:
                self.text(x0 + 20, y + 148, "未开启：自动连接信号最强、且电脑里已保存密码的 WiFi。",
                          11.5, C_TEXT3)

        # --- 黑名单
        y2 = y + ch + 18
        self.card(x0, y2, w, ch)
        self.text(x0 + 20, y2 + 18, "永不连接", 15, C_TEXT, "bold")
        self.text(x0 + 20, y2 + 42, "这些 WiFi 永远不会被自动连接，哪怕信号最强、也没有其它可用网络。",
                  11.5, C_TEXT3)
        self.toggle(x0 + w - 20 - 46, y2 + 16, self.cfg["blacklist_enabled"], "tog:black",
                    lambda: self.flip("blacklist_enabled"))
        if self.cfg["excluded"]:
            self._chips_block(x0 + 20, y2 + 80, w - 40, "excluded", "black", "添加 WiFi")
        else:
            self._add_chip(x0 + 20, y2 + 80, "添加 WiFi", "add:black", lambda: self.open_picker("black"))
            self.text(x0 + 130, y2 + 96, "还没有排除任何网络", 11.5, C_TEXT3, anchor="w")

        # --- 检查与重试
        y3 = y2 + ch + 18
        h3 = self.LH - y3 - self.PAD
        self.card(x0, y3, w, h3)
        self.text(x0 + 20, y3 + 16, "检查与重试", 15, C_TEXT, "bold")

        iv = int(self.cfg["interval"])
        preset = str(iv) if iv in (10, 20, 30, 60) else "custom"
        colx = [x0 + 20, x0 + 252, x0 + 468, x0 + 684]

        self.text(colx[0], y3 + 56, "检查频率", 11.5, C_TEXT3)
        self.segmented(colx[0], y3 + 78, 224, 34,
                       [("10", "10 秒"), ("20", "20 秒"), ("30", "30 秒"),
                        ("60", "1 分"), ("custom", "自定义")],
                       preset, "freq", self.set_freq, px=10.5)

        self.text(colx[1], y3 + 56, "判定为假连接", 11.5, C_TEXT3)
        self.stepper(colx[1], y3 + 78, 132, f"{self.cfg['fail_threshold']} 次", "",
                     "thr", lambda: self.bump("fail_threshold", -1, 1, 15),
                     lambda: self.bump("fail_threshold", 1, 1, 15))

        self.text(colx[2], y3 + 56, "单次连接等待", 11.5, C_TEXT3)
        self.stepper(colx[2], y3 + 78, 132, f"{self.cfg['connect_wait']} 秒", "",
                     "wait", lambda: self.bump("connect_wait", -5, 5, 90),
                     lambda: self.bump("connect_wait", 5, 5, 90))

        self.text(colx[3], y3 + 56, "重连退避上限", 11.5, C_TEXT3)
        self.stepper(colx[3], y3 + 78, 132, f"{self.cfg['backoff_max']} 秒", "",
                     "backoff", lambda: self.bump("backoff_max", -60, 30, 3600),
                     lambda: self.bump("backoff_max", 60, 30, 3600))

        self.divider(x0 + 20, y3 + 132, w - 40)

        # 自定义间隔
        self.text(colx[0], y3 + 152, "自定义间隔", 11.5, C_TEXT3)
        custom_on = (preset == "custom")
        if custom_on:
            self.rr(colx[0] + 92, y3 + 144, colx[0] + 172, y3 + 178, 17, C_FIELD, "", 0)
            self.place("custom", colx[0] + 101, y3 + 148, 62, 26)
            self.text(colx[0] + 180, y3 + 161, "秒（5 - 3600）", 11.5, C_TEXT3, anchor="w")
        else:
            self.text(colx[0] + 92, y3 + 161, f"当前每 {iv} 秒检查一次", 11.5, C_TEXT3, anchor="w")

        # 兜底
        admin = is_admin()
        self.toggle(colx[2], y3 + 145, bool(self.cfg["restart_wlan_service"]), "tog:svc",
                    self.flip_service, enabled=admin)
        self.text(colx[2] + 58, y3 + 148, "失败后重启 WLAN 服务", 12.5, C_TEXT, "bold")
        self.text(colx[2] + 58, y3 + 168, "需要管理员权限" + ("（已是管理员）" if admin else "（当前不是）"),
                  10.5, C_TEXT3)
        self.rr(x0 + 20, y3 + 202, x0 + w - 20, y3 + 246, 12, C_SOFT, "", 0)
        self.text(x0 + 36, y3 + 224, "守护会在你设定的频率下自动巡检；断网、假连接都会自动重连，无需人工干预。",
                  11, C_TEXT2, anchor="w")

    # ------------------------------------------------------------ 计划页
    def _page_plan(self):
        x0, w = self.SB + self.PAD, self.LW - self.SB - self.PAD * 2
        sch = self.cfg["schedule"]

        y, ch = self.TOP, 286
        self.card(x0, y, w, ch)
        self.text(x0 + 20, y + 18, "运行时段", 15, C_TEXT, "bold")
        self.text(x0 + 20, y + 42, "控制守护在什么时候开始与结束；到点会自动停止，不会一直占着后台。",
                  11.5, C_TEXT3)

        # 开始
        self.text(x0 + 20, y + 84, "开始时间", 12.5, C_TEXT2)
        self.segmented(x0 + 110, y + 70, 150, 34, [("now", "立即开始"), ("at", "定时开始")],
                       sch.get("mode", "now"), "startmode", self.set_sched_mode)
        if sch.get("mode") == "at":
            self.rr(x0 + 274, y + 70, x0 + 362, y + 104, 17, C_FIELD, "", 0)
            self.place("start", x0 + 283, y + 74, 70, 26)
            t = parse_hhmm(sch.get("start"))
            self.text(x0 + 374, y + 87, "每天" if sch.get("daily") else "当天", 12, C_TEXT2, anchor="w")

        # 结束
        self.text(x0 + 20, y + 142, "结束时间", 12.5, C_TEXT2)
        self.segmented(x0 + 110, y + 128, 174, 34, [("never", "永不结束"), ("at", "定时结束")],
                       sch.get("end_mode", "never"), "endmode", self.set_end_mode)
        if sch.get("end_mode") == "at":
            self.rr(x0 + 298, y + 128, x0 + 386, y + 162, 17, C_FIELD, "", 0)
            self.place("end", x0 + 307, y + 132, 70, 26)
        else:
            self.text(x0 + 298, y + 145, "一直守护到手动停止", 11.5, C_TEXT3, anchor="w")

        # 每天重复
        self.divider(x0 + 20, y + 186, w - 40)
        self.toggle(x0 + 20, y + 204, bool(sch.get("daily")), "tog:daily", self.flip_daily)
        self.text(x0 + 76, y + 208, "每天重复", 12.5, C_TEXT, "bold")
        self.text(x0 + 76, y + 226, "每天在相同时段自动开始、自动结束", 10.5, C_TEXT3)

        # 预览句
        self.rr(x0 + 300, y + 196, x0 + w - 20, y + 266, 14, C_SOFT, "", 0)
        self.text(x0 + 318, y + 208, "计划预览", 10.5, C_TEXT3)
        self.text(x0 + 318, y + 228, self.plan_preview(), 12.5, C_TEXT, "bold", width=w - 360)

        # 24 小时
        y2 = y + ch + 18
        self.card(x0, y2, w, 124)
        self.text(x0 + 20, y2 + 18, "24 小时视图", 12, C_TEXT3)
        self.text(x0 + w - 20, y2 + 18, "实心段 = 计划守护时段 · 竖线 = 当前时间", 10.5, C_TEXT3, anchor="ne")
        tx1, tx2 = x0 + 20, x0 + w - 20
        ty = y2 + 76
        self._plan_bar(tx1 + 8, ty, tx2 - tx1 - 16, 16)
        for hh in (0, 3, 6, 9, 12, 15, 18, 21, 24):
            xx = tx1 + (tx2 - tx1) * hh / 24
            self.text(xx, ty + 36, f"{hh:02d}:00", 10, C_TEXT3,
                      anchor="nw" if hh == 0 else ("ne" if hh == 24 else "n"))

        # 接下来
        y3 = y2 + 124 + 18
        h3 = self.LH - y3 - self.PAD
        self.card(x0, y3, w, h3)
        self.text(x0 + 20, y3 + 18, "接下来", 15, C_TEXT, "bold")
        self.link(x0 + w - 20, y3 + 20, "后台与启动设置", "link:settings", lambda: self.goto("settings"), anchor="ne")
        info = self.status_info()
        state = self.plan["state"]
        if state == "running":
            head, head_col = "守护中", C_GREEN_D
            body = f"已运行 {fmt_clock(info['uptime'])}"
        elif state == "waiting" and info.get("next_start"):
            ns = info["next_start"]
            head, head_col = f"{fmt_day(ns)} {fmt_hm(ns)} 开始", C_ACCENT
            body = "到点会自动进入守护，不需要你守着。"
        else:
            head, head_col = "空闲", C_TEXT
            body = "还没有安排守护。设好上面的时段，或直接点右上角「开始守护」。"
        self.text(x0 + 20, y3 + 52, head, 20, head_col, "bold")
        self.text(x0 + 20, y3 + 84, body, 12, C_TEXT2)
        self.rr(x0 + 20, y3 + 116, x0 + w - 20, y3 + 160, 12, C_SOFT, "", 0)
        flags = ("开机自启 " + ("开" if self.cfg.get("autostart_login") else "关")
                 + "　·　打开即自动开始 " + ("开" if sch.get("auto_start") else "关")
                 + "　·　关窗后继续守护 " + ("开" if self.cfg.get("keep_background") else "关"))
        self.text(x0 + 36, y3 + 138, flags, 11.5, C_TEXT2, anchor="w")
        self.link(x0 + w - 36, y3 + 138, "调整", "link:settings2", lambda: self.goto("settings"), anchor="e")

    def plan_preview(self):
        sch = self.cfg["schedule"]
        iv = self.cfg["interval"]
        if sch.get("mode") == "now":
            head = "现在开始"
        else:
            head = f"{'每天' if sch.get('daily') else ''} {sch.get('start', '')} 开始".strip()
        if sch.get("end_mode") == "at":
            tail = f"到 {sch.get('end', '')} 自动结束"
            if sch.get("mode") == "at":
                st = parse_hhmm(sch.get("start"))
                et = parse_hhmm(sch.get("end"))
                if st and et and (et.hour * 60 + et.minute) <= (st.hour * 60 + st.minute):
                    tail = f"到次日 {sch.get('end', '')} 自动结束"
        else:
            tail = "永不结束"
        return f"{head}，{tail}；每 {iv} 秒检查一次。"

    # ------------------------------------------------------------ 设置页
    def _theme_preview(self, x, y, w, h, pal, active):
        bg = pal["bg_top"]
        self.rr(x, y, x + w, y + h, 12, bg, C_ACCENT if active else C_HAIRLINE, 2 if active else 1)
        side = blend(bg, "#FFFFFF", 0.24 if pal is LIGHT else 0.05)
        self.rr(x + 1.5, y + 1.5, x + 46, y + h - 1.5, 10, side, "", 0)
        card = blend(bg, "#FFFFFF", 0.72 if pal is LIGHT else 0.10)
        for k in range(2):
            self.rr(x + 54, y + 12 + k * 34, x + w - 12, y + 40 + k * 34, 7, card, "", 0)
        dot = pal["accent"]
        self.c.create_oval(self.S(x + 16), self.S(y + 14), self.S(x + 28), self.S(y + 26),
                           fill=dot, outline="", tags="ui")
        for k in range(3):
            yy = y + 36 + k * 12
            self.c.create_line(self.S(x + 14), self.S(yy), self.S(x + 34), self.S(yy),
                               fill=pal["text3"], width=max(1, self.S(1.4)), tags="ui")

    def _page_settings(self):
        x0, w = self.SB + self.PAD, self.LW - self.SB - self.PAD * 2

        # ---- 外观
        y, ch = self.TOP, 262
        self.card(x0, y, w, ch)
        self.text(x0 + 20, y + 18, "外观", 15, C_TEXT, "bold")
        self.text(x0 + 20, y + 42, "切换浅色 / 深色主题；标题栏会与主界面同色融合，窗口控件随主题自动切换。", 11.5, C_TEXT3)
        self.text(x0 + 20, y + 79, "主题", 12.5, C_TEXT2)
        self.segmented(x0 + 78, y + 66, 312, 36,
                       [("light", "浅色"), ("dark", "深色"), ("system", "跟随系统")],
                       self.theme_mode, "theme", self.set_theme, px=12)
        tags = {"light": "浅色 · 白天更清爽", "dark": "深色 · 夜里不刺眼", "system": "跟随 Windows 的深浅色设置"}
        self.text(x0 + 404, y + 79, tags.get(self.theme_mode, ""), 11.5, C_TEXT3, anchor="w")

        tx = x0 + 20
        for mode, label, pal in (("light", "浅色", LIGHT), ("dark", "深色", DARK),
                                 ("system", "跟随系统", DARK if self.theme == "dark" else LIGHT)):
            active = self.theme_mode == mode
            self._theme_preview(tx, y + 114, 264, 96, pal, active)
            self.text(tx + 132, y + 224, ("✓ " if active else "") + label + (" · 当前" if active else ""),
                      12, C_ACCENT if active else C_TEXT2, "bold" if active else "normal", "center")
            tag = f"themepv:{mode}"
            hit = self.c.create_rectangle(self.S(tx), self.S(y + 114), self.S(tx + 264), self.S(y + 240),
                                          fill="", outline="", tags=("ui", tag))
            self.c.tag_bind(tag, "<Button-1>", lambda e, m=mode: self.set_theme(m))
            self.c.tag_bind(tag, "<Enter>", lambda e: self.c.configure(cursor="hand2"))
            self.c.tag_bind(tag, "<Leave>", lambda e: self.c.configure(cursor=""))
            tx += 280

        # ---- 后台与启动
        y2 = y + ch + 18
        ch2 = 214
        self.card(x0, y2, w, ch2)
        self.text(x0 + 20, y2 + 18, "后台与启动", 15, C_TEXT, "bold")
        rows = [
            ("tog:autostart", bool(self.cfg.get("autostart_login")), self.flip_autostart,
             "开机自动启动", "登录 Windows 后自动打开本界面（并自动进入计划）"),
            ("tog:auto", bool(self.cfg["schedule"].get("auto_start")), self.flip_auto_start,
             "打开界面后自动开始计划", "不用再点「开始守护」，按「计划任务」里的时段自动进入守护"),
            ("tog:bg", bool(self.cfg.get("keep_background")), self.flip_bg,
             "关闭窗口后继续守护", "点 × 关闭界面时，守护进程继续在后台运行"),
        ]
        ry = y2 + 54
        for i, (tag, on, cb, title, sub) in enumerate(rows):
            self.toggle(x0 + 20, ry + 3, on, tag, cb)
            self.text(x0 + 76, ry + 2, title, 12.5, C_TEXT, "bold")
            self.text(x0 + 76, ry + 21, sub, 11, C_TEXT3)
            if i < len(rows) - 1:
                self.divider(x0 + 76, ry + 43, w - 96)
            ry += 48

        # ---- 关于与工具
        y3 = y2 + ch2 + 18
        h3 = self.LH - y3 - self.PAD
        self.card(x0, y3, w, h3)
        self.text(x0 + 20, y3 + 18, "关于与工具", 15, C_TEXT, "bold")
        self.text(x0 + 20, y3 + 48, f"{APP_NAME}  v{APP_VER}  ·  本地运行，不联网也能守护", 12, C_TEXT2)
        self.text(x0 + 20, y3 + 76, "配置与日志保存在项目 runtime 目录（wifi_guard_config.json / wifi_watchdog.log）。",
                  11, C_TEXT3)
        bx = x0 + w - 20
        for lbl, tag, cb, kind in (("打开使用说明", "act:help", self.open_help, "secondary"),
                                   ("打开所在文件夹", "act:folder", lambda: self.open_path(BASE_DIR), "ghost"),
                                   ("创建桌面快捷方式", "act:shortcut", self.make_desktop_shortcut, "secondary")):
            bw = self.fw(lbl, 12, "bold") + 48
            bx -= bw
            self.button(bx, y3 + 92, bw, 38, lbl, tag, cb, kind, px=12)
            bx -= 10

    def open_help(self):
        self.open_path(HELP_PATH if os.path.exists(HELP_PATH) else BASE_DIR)

    # ------------------------------------------------------------ 日志页
    def _page_log(self):
        x0, w = self.SB + self.PAD, self.LW - self.SB - self.PAD * 2
        self.segmented(x0, self.TOP - 6, 300, 34, [("all", "全部"), ("event", "仅事件"),
                                                   ("warn", "警告"), ("error", "错误")],
                       self.log_filter, "logfilter", self.set_log_filter, px=11.5)
        self.button(x0 + w - 108, self.TOP - 6, 108, 34, "刷新", "act:refreshlog",
                    self.refresh_log, "secondary", px=12)
        self.button(x0 + w - 108 - 10 - 108, self.TOP - 6, 108, 34, "清空显示", "act:clearlog",
                    self.clear_log_view, "ghost", px=12)
        self.button(x0 + w - 108 - 10 - 108 - 10 - 116, self.TOP - 6, 116, 34, "复制全部",
                    "act:copylog", self.copy_log, "ghost", px=12)

        y = self.TOP + 40
        h = self.LH - y - self.PAD
        self.card(x0, y, w, h, r=18)
        self.place("log", x0 + 12, y + 12, w - 24, h - 24)
        self._fill_log_widget()

    # ------------------------------------------------------------ 浮层
    def _draw_toast(self):
        if not self.toast:
            return
        text, kind, ts = self.toast
        if time.time() - ts > 2.8:
            self.toast = None
            return
        tw = self.fw(text, 12.5, "bold")
        w = tw + 56
        x = (self.SB + self.LW) / 2 - w / 2
        y = self.LH - 62
        self.rr(x - 2, y + 1, x + w + 2, y + 42, 21, C_POP_SHADOW, "", 0)
        self.rr(x, y, x + w, y + 40, 20, C_TOAST_BG, "", 0)
        col = {"ok": C_GREEN, "warn": C_ORANGE, "error": C_RED}.get(kind, "#4DA3FF")
        self.c.create_oval(self.S(x + 18), self.S(y + 16), self.S(x + 26), self.S(y + 24),
                           fill=col, outline="", tags="ui")
        self.text(x + 34, y + 20.5, text, 12.5, "#FFFFFF", "bold", "w")

    # ------------------------------------------------------------ WiFi 选择器
    def open_picker(self, kind):
        self.picker = {"kind": kind}
        self.v_ssid.set("")
        self.root.focus_set()
        self.render()

    def _close_picker(self):
        if self.picker:
            self.picker = None
            self.v_ssid.set("")
            self.render()

    def picker_rows(self):
        saved = {p.lower() for p in self.profiles}
        cur = {s.lower() for s in (self.cfg["ssids"] if self.picker and self.picker["kind"] == "white"
                                    else self.cfg["excluded"])}
        rows, seen = [], set()
        for n in sorted(self.nets, key=lambda n: -(n["signal"] or 0)):
            k = n["ssid"].lower()
            if k in seen:
                continue
            seen.add(k)
            rows.append({"ssid": n["ssid"], "signal": n["signal"],
                         "saved": k in saved, "added": k in cur})
        for p in self.profiles:
            if p.lower() not in seen:
                rows.append({"ssid": p, "signal": None, "saved": True, "added": p.lower() in cur})
        rows.sort(key=lambda r: (r["added"], not r["saved"], -(r["signal"] or 0)))
        return rows

    def _draw_picker(self):
        kind = self.picker["kind"]
        rows = self.picker_rows()
        self.alpha_rect(0, 0, self.LW, self.LH, (6, 10, 18, 140 if C_THEME_NAME == "light" else 165),
                        tags=("ui", "scrim"))
        self.c.tag_bind("scrim", "<Button-1>", lambda e: self._close_picker())

        pw = 560
        ph = max(420, min(600, 132 + max(1, min(len(rows), 7)) * 52 + 120))
        px = (self.LW - pw) / 2
        py = (self.LH - ph) / 2
        self.rr(px - 3, py + 4, px + pw + 3, py + ph + 10, 26, C_POP_SHADOW, "", 0)
        self.rr(px, py, px + pw, py + ph, 24, C_PANEL, C_LINE, 1, ("ui", "panel"))

        title = "添加到「首选 WiFi」" if kind == "white" else "添加到「永不连接」"
        sub = ("点击即可加入名单；只有电脑里保存过密码的网络才能自动连接。"
               if kind == "white" else "被排除的 WiFi 不会被自动连接，即使信号更强。")
        self.text(px + 24, py + 22, title, 16, C_TEXT, "bold")
        self.text(px + 24, py + 48, sub, 11.5, C_TEXT3)

        ct = "pick:close"
        self.rr(px + pw - 44, py + 18, px + pw - 18, py + 44, 13, C_FIELD, "", 0, ("ui", ct))
        self.text(px + pw - 31, py + 31.5, "×", 14, C_TEXT2, "bold", "center", ("ui", ct))
        self.c.tag_bind(ct, "<Button-1>", lambda e: self._close_picker())
        self.c.tag_bind(ct, "<Enter>", lambda e: self.c.configure(cursor="hand2"))
        self.c.tag_bind(ct, "<Leave>", lambda e: self.c.configure(cursor=""))

        ry = py + 84
        max_rows = 7
        if not rows:
            self.text(px + 24, ry + 12, "附近没有扫描到无线网络", 12.5, C_TEXT3)
            ry += 60
        for i, r in enumerate(rows[:max_rows]):
            tag = f"pick:{i}"
            hover = C_SOFT if not r["added"] else C_PANEL
            self.rr(px + 20, ry, px + pw - 20, ry + 46, 12, C_ROW, "", 0, ("ui", tag))
            if r["signal"] is not None:
                self.bars(px + 34, ry + 16, r["signal"], C_ACCENT if not r["added"] else C_TEXT3,
                          h=14, bw=4, gap=2.6)
            else:
                self.text(px + 34, ry + 23, "--", 11, C_TEXT3, "bold", "w", family=MONO)
            nm = self.fit(r["ssid"], 240, 13, "bold")
            self.text(px + 62, ry + 23, nm, 13, C_TEXT if not r["added"] else C_TEXT3, "bold", "w", ("ui", tag))
            rx = px + pw - 34
            if r["added"]:
                bw = self.fw("已添加", 10.5, "bold") + 20
                self.pill(rx - bw, ry + 12, "已添加", C_TEXT3, C_SOFT2, px=10.5, h=22)
            elif r["saved"]:
                bw = self.fw("可自动连接", 10.5, "bold") + 20
                self.pill(rx - bw, ry + 12, "可自动连接", C_GREEN_D, C_GREEN_SOFT, px=10.5, h=22)
                self._hover[tag] = {"shape": self.c.find_withtag(tag)[0], "lbl": None, "fill": C_ROW, "hover": hover}
                self.c.tag_bind(tag, "<Button-1>", lambda e, s=r["ssid"]: self.add_ssid(kind, s))
                self.c.tag_bind(tag, "<Enter>", lambda e, t=tag: self._hover_in(t))
                self.c.tag_bind(tag, "<Leave>", lambda e, t=tag: self._hover_out(t))
            else:
                bw = self.fw("需先连接一次", 10.5, "bold") + 20
                self.pill(rx - bw, ry + 12, "需先连接一次", C_TEXT2, C_SOFT2, px=10.5, h=22)
            ry += 52
        if len(rows) > max_rows:
            self.text(px + pw - 24, ry - 8, f"仅显示信号最强的 {max_rows} 个，可手动输入其它名称",
                      10.5, C_TEXT3, anchor="ne")

        # 手动输入
        my = py + ph - 108
        self.divider(px + 24, my - 14, pw - 48)
        self.text(px + 24, my - 2, "或手动输入名称", 11, C_TEXT3)
        self.rr(px + 24, my + 18, px + pw - 24 - 92, my + 56, 19, C_FIELD, "", 0)
        self.place("ssid", px + 34, my + 22, pw - 48 - 92 - 20, 30)
        self.button(px + pw - 24 - 84, my + 18, 84, 38, "添加", "pick:add", self.add_manual, "primary", px=12.5)
        self.button(px + 24, py + ph - 50, 84, 32, "取消", "pick:cancel", self._close_picker, "ghost", px=12)

    # ------------------------------------------------------------ 状态与事件
    TIPS = (
        "「假连接」= 已连上 WiFi 却上不了网，默认连续 3 次失败才重连。",
        "把常用 WiFi 加进「首选 WiFi」，守护会按顺序尝试。",
        "计划任务里设好开始 / 结束时间，到点自动停止。",
        "想关窗后继续守护？去「设置」打开同名开关。",
        "开启「首选 WiFi」能避免被信号强却不能上网的热点吸走。",
    )

    def tip_text(self):
        return self.TIPS[int(time.time() // 12) % len(self.TIPS)]

    def today_stats(self):
        day0 = dt.datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        outage = fix = 0
        last_ok = "--"
        for e in self.events:
            ts = e.get("ts") or 0
            if ts < day0:
                continue
            t = e.get("text") or ""
            if "无外网" in t or "外网不通" in t:
                outage += 1
            if "已连上" in t or "重连" in t:
                fix += 1
            if e.get("kind") == "ok":
                last_ok = time.strftime("%H:%M", time.localtime(ts))
        return {"outage": outage, "fix": fix, "last_ok": last_ok}

    def status_info(self):
        info = {"running": False, "waiting": False, "uptime": 0.0,
                "next_check": None, "next_start": None}
        if self.plan["state"] == "waiting":
            info["waiting"] = True
            info["next_start"] = self.plan.get("next_start")
            return info
        if self.plan["state"] == "running" and self.daemon.running():
            info["running"] = True
            st = self.plan.get("started_at")
            info["uptime"] = time.time() - (st.timestamp() if isinstance(st, dt.datetime) else (st or time.time()))
            hb = self.daemon.fresh_hb() or {}
            nc = hb.get("next_check_ts")
            if nc:
                info["next_check"] = max(0.0, float(nc) - time.time())
        return info

    def add_event(self, kind, text):
        self.events.append({"ts": time.time(), "kind": kind, "text": text})
        self.events = self.events[-60:]

    def recent_events(self, n=5):
        return list(reversed(self.events[-n:]))

    def _merge_events(self, hb):
        if not hb:
            return False
        hist = hb.get("history") or []
        known = {(round(float(e.get("ts") or 0), 1), e.get("text")) for e in self.events}
        added = False
        for e in hist:
            key = (round(float(e.get("ts") or 0), 1), e.get("text"))
            if key in known:
                continue
            known.add(key)
            self.events.append({"ts": float(e.get("ts") or 0),
                                "kind": e.get("kind") or "info",
                                "text": str(e.get("text") or "")})
            added = True
        if added:
            self.events.sort(key=lambda e: e["ts"])
            self.events = self.events[-60:]
        return added

    # ------------------------------------------------------------ 交互动作
    log_filter = "all"
    _log_buf = None
    _reapply_job = None

    def toast_msg(self, text, kind="info"):
        self.toast = (text, kind, time.time())
        self.root.after(2900, lambda: (setattr(self, "toast", None), self.render()))

    def goto(self, page):
        if page == self.page:
            return
        self.commit_entries()
        self.page = page
        self.cfg["page"] = page
        save_cfg(self.cfg)
        self.picker = None
        self.render()

    def flip(self, key):
        self.cfg[key] = not bool(self.cfg.get(key))
        save_cfg(self.cfg)
        if key in ("whitelist_enabled", "blacklist_enabled"):
            self.maybe_reapply()
        self.render()

    def flip_service(self):
        if not is_admin():
            if messagebox.askyesno(
                    "需要管理员权限",
                    "「失败后重启 WLAN 服务」需要管理员权限才能生效。\n\n"
                    "是否以管理员身份重新打开 WiFi 守护？\n（会自动重启当前窗口）",
                    parent=self.root):
                self.relaunch_elevated()
            return
        self.cfg["restart_wlan_service"] = 0 if self.cfg["restart_wlan_service"] else self.cfg["fail_threshold"]
        save_cfg(self.cfg)
        self.maybe_reapply()
        self.render()

    def bump(self, key, delta, lo, hi):
        self.cfg[key] = int(clamp(int(self.cfg[key]) + delta, lo, hi))
        save_cfg(self.cfg)
        self.maybe_reapply()
        self.render()

    def set_freq(self, val):
        if val == "custom":
            self.cfg["interval"] = int(clamp(int(self.cfg["interval"]), 5, 3600))
        else:
            self.cfg["interval"] = int(val)
            self.v_custom.set(str(self.cfg["interval"]))
        save_cfg(self.cfg)
        self.maybe_reapply()
        self.render()

    def rearm_if_waiting(self):
        if self.plan["state"] == "waiting":
            self.plan = {"state": "idle", "next_start": None, "end_at": None, "started_at": None}
            self.start_plan()

    def set_sched_mode(self, val):
        self.cfg["schedule"]["mode"] = val
        save_cfg(self.cfg)
        self.rearm_if_waiting()
        self.render()

    def set_end_mode(self, val):
        self.cfg["schedule"]["end_mode"] = val
        save_cfg(self.cfg)
        self.rearm_if_waiting()
        self.render()

    def flip_daily(self):
        self.cfg["schedule"]["daily"] = not self.cfg["schedule"].get("daily")
        if self.cfg["schedule"]["daily"] and self.cfg["schedule"]["mode"] == "now":
            self.cfg["schedule"]["mode"] = "at"
        save_cfg(self.cfg)
        self.rearm_if_waiting()
        self.render()

    def flip_autostart(self):
        want = not self.cfg.get("autostart_login")
        ok = set_autostart(want)
        self.cfg["autostart_login"] = want if ok else self.cfg.get("autostart_login", False)
        save_cfg(self.cfg)
        self.toast_msg("已设为开机自动启动" if want else "已取消开机自动启动", "ok" if ok else "error")
        self.render()

    def flip_auto_start(self):
        self.cfg["schedule"]["auto_start"] = not self.cfg["schedule"].get("auto_start")
        save_cfg(self.cfg)
        self.render()

    def flip_bg(self):
        self.cfg["keep_background"] = not self.cfg.get("keep_background")
        save_cfg(self.cfg)
        self.render()

    def add_ssid(self, kind, ssid):
        ssid = str(ssid).strip()
        if not ssid:
            return
        key = "ssids" if kind == "white" else "excluded"
        other = "excluded" if kind == "white" else "ssids"
        self.cfg[other] = [s for s in self.cfg[other] if s.lower() != ssid.lower()]
        if ssid.lower() not in [s.lower() for s in self.cfg[key]]:
            self.cfg[key].append(ssid)
        self.cfg["whitelist_enabled" if kind == "white" else "blacklist_enabled"] = True
        save_cfg(self.cfg)
        if kind == "white":
            self.toast_msg(f"已加入首选：{ssid}", "ok")
        else:
            self.toast_msg(f"已从自动连接中排除：{ssid}", "warn")
        self.picker = None
        self.v_ssid.set("")
        self.maybe_reapply()
        self.render()

    def remove_ssid(self, kind, idx):
        key = "ssids" if kind == "white" else "excluded"
        if 0 <= idx < len(self.cfg[key]):
            self.cfg[key].pop(idx)
            save_cfg(self.cfg)
            self.maybe_reapply()
            self.render()

    def add_manual(self):
        txt = self.v_ssid.get().strip()
        if not txt:
            self.toast_msg("请输入 WiFi 名称", "warn")
            self.render()
            return
        if self.picker:
            self.add_ssid(self.picker["kind"], txt)

    def set_log_filter(self, val):
        self.log_filter = val
        self.render()

    def set_theme(self, mode):
        if mode not in ("light", "dark", "system"):
            return
        self.theme_mode = mode
        self.cfg["theme"] = mode
        save_cfg(self.cfg)
        self.apply_theme(force=True)
        self.toast_msg("已切换主题：" + {"light": "浅色", "dark": "深色", "system": "跟随系统"}[mode], "ok")

    def apply_theme(self, force=False):
        new = resolve_theme(self.theme_mode)
        if not force and new == self.theme:
            return
        self.theme = new
        apply_palette(new)
        self.root.configure(bg=C_CAPTION)
        self.c.configure(bg=C_BG_TOP)
        self._restyle_widgets()
        self._bg()
        style_windows(self.root, new, C_CAPTION)
        self.render()

    # ------------------------------------------------------------ 计划与守护
    def _wd_args(self, mode="run", deadline=None):
        cfg = self.cfg
        if paths.IS_FROZEN:
            a = [sys.executable, "--daemon"]
        else:
            a = [pythonw_exe(), WATCHDOG]
        if cfg.get("whitelist_enabled"):
            for s in cfg.get("ssids", []):
                a += ["--ssid", s]
        if cfg.get("blacklist_enabled"):
            for s in cfg.get("excluded", []):
                a += ["--exclude", s]
        if cfg.get("interface"):
            a += ["--interface", cfg["interface"]]
        a += ["--interval", str(cfg["interval"]),
              "--fail-threshold", str(cfg["fail_threshold"]),
              "--connect-wait", str(cfg["connect_wait"]),
              "--backoff-max", str(cfg["backoff_max"])]
        if cfg.get("restart_wlan_service"):
            a += ["--restart-wlan-service", str(cfg["restart_wlan_service"])]
        if mode == "run":
            a += ["--state-file", STATE_PATH, "--stop-file", STOP_PATH, "--log", LOG_PATH]
            if deadline:
                a += ["--deadline", str(int(deadline.timestamp()))]
        else:
            a += [f"--{mode}", "--log", LOG_PATH]
        return a

    def maybe_reapply(self):
        if self.plan["state"] != "running":
            return
        if self._reapply_job:
            try:
                self.root.after_cancel(self._reapply_job)
            except Exception:
                pass
        self._reapply_job = self.root.after(1500, self._reapply)

    def _reapply(self):
        self._reapply_job = None
        if self.plan["state"] != "running":
            return
        end = self.plan.get("end_at")
        threading.Thread(target=self._reapply_bg, args=(end,), daemon=True).start()

    def _reapply_bg(self, end):
        self.daemon.stop()
        self.root.after(60, lambda: self._restart_after_reapply(end))

    def _restart_after_reapply(self, end):
        if self._closing or self.plan["state"] != "running":
            return
        self.start_watchdog(end, quiet=True)
        self.toast_msg("新设置已生效", "ok")
        self.render()

    def start_watchdog(self, until=None, quiet=False):
        try:
            self.daemon.start(self._wd_args("run", until))
        except Exception as exc:
            self.toast_msg(f"启动失败：{exc}", "error")
            self.plan.update(state="idle", next_start=None, end_at=None, started_at=None)
            self.render()
            return False
        self.plan.update(state="running", started_at=dt.datetime.now(), end_at=until, next_start=None)
        self.add_event("info", "守护已启动" + (
            f"，{fmt_day(until)} {fmt_hm(until)} 自动结束" if until else "（永不结束）"))
        if not quiet:
            self.toast_msg("守护已启动", "ok")
        self.render()
        return True

    def stop_plan(self, auto=False):
        self.daemon.stop()
        self.add_event("stop", "已到结束时间，守护停止" if auto else "手动停止守护")
        self.plan = {"state": "idle", "next_start": None, "end_at": None, "started_at": None}
        if auto:
            self._advance()
            self.toast_msg("到结束时间了，守护已自动停止", "ok")
        else:
            self.toast_msg("守护已停止", "ok")
        self.render()

    def _advance(self):
        sch = self.cfg["schedule"]
        self.plan = {"state": "idle", "next_start": None, "end_at": None, "started_at": None}
        if sch.get("mode") == "at" and sch.get("daily"):
            start, end = calc_window(self.cfg, dt.datetime.now() + dt.timedelta(seconds=1))
            self.plan.update(state="waiting", next_start=start, end_at=end)
            self.add_event("info", f"已安排下一次自动开始：{fmt_day(start)} {fmt_hm(start)}")

    def start_plan(self):
        self.commit_entries()
        sch = self.cfg["schedule"]
        if sch.get("mode") == "at" and parse_hhmm(sch.get("start")) is None:
            self.toast_msg("开始时间格式应为 HH:MM，例如 22:00", "error")
            self.render()
            return
        if sch.get("end_mode") == "at" and parse_hhmm(sch.get("end")) is None:
            self.toast_msg("结束时间格式应为 HH:MM，例如 07:00", "error")
            self.render()
            return
        if self.cfg.get("whitelist_enabled") and not self.cfg.get("ssids"):
            self.toast_msg("「首选 WiFi」已开启，但名单是空的", "warn")
            self.render()
            return
        if self.plan["state"] != "idle":
            return
        now = dt.datetime.now()
        start, end = calc_window(self.cfg, now)
        if start <= now:
            self.start_watchdog(end)
        else:
            self.plan.update(state="waiting", next_start=start, end_at=end)
            self.add_event("info", f"已安排在 {fmt_day(start)} {fmt_hm(start)} 自动开始")
            self.toast_msg(f"已安排：{fmt_day(start)} {fmt_hm(start)} 自动开始", "ok")
            self.render()

    def auto_start_plan(self):
        if self.plan["state"] == "idle":
            self.start_plan()

    def cb_primary(self):
        if self.plan["state"] == "idle":
            self.start_plan()
        elif self.plan["state"] == "waiting":
            self.plan = {"state": "idle", "next_start": None, "end_at": None, "started_at": None}
            self.toast_msg("已取消计划", "ok")
            self.render()
        else:
            self.stop_plan()

    def _oneshot(self, mode):
        self.commit_entries()
        if mode == "switch" and not self.cfg.get("whitelist_enabled") and not self.cfg.get("excluded"):
            pass
        try:
            p = subprocess.Popen(self._wd_args(mode), cwd=BASE_DIR, creationflags=CREATE_NO_WINDOW,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception as exc:
            self.toast_msg(f"启动失败：{exc}", "error")
            return
        self.add_event("info", "正在检查网络并按规则修复…" if mode == "once" else "正在切换到最佳 WiFi…")
        self.toast_msg("正在检查…" if mode == "once" else "正在切换…", "info")
        threading.Thread(target=self._oneshot_wait, args=(p, mode), daemon=True).start()
        self.render()

    def _oneshot_wait(self, p, mode):
        rc = None
        try:
            rc = p.wait(timeout=240)
        except Exception:
            pass
        self.root.after(0, lambda: self._oneshot_done(rc, mode))

    def _oneshot_done(self, rc, mode):
        if rc == 0:
            self.toast_msg("检查完成：网络正常" if mode == "once" else "已切换到最佳 WiFi", "ok")
        else:
            self.toast_msg("未能自动恢复，详见日志页", "warn")
        self.wake.set()

    def do_check(self):
        self._oneshot("once")

    def do_switch(self):
        self._oneshot("switch")

    def commit_entries(self):
        sch = self.cfg["schedule"]
        t = parse_hhmm(self.v_start.get())
        if t is not None:
            sch["start"] = fmt_hhmm(t)
        else:
            self.v_start.set(sch.get("start", "22:00"))
        t = parse_hhmm(self.v_end.get())
        if t is not None:
            sch["end"] = fmt_hhmm(t)
        else:
            self.v_end.set(sch.get("end", "07:00"))
        try:
            iv = int(float(self.v_custom.get()))
            if 5 <= iv <= 3600:
                if str(self.cfg["interval"]) not in ("10", "20", "30", "60"):
                    self.cfg["interval"] = iv
        except Exception:
            self.v_custom.set(str(self.cfg["interval"]))
        save_cfg(self.cfg)
        self.rearm_if_waiting()

    # ------------------------------------------------------------ 轮询与日志
    def _drain(self):
        if self._closing:
            return
        latest = None
        try:
            while True:
                latest = self.q.get_nowait()
        except queue.Empty:
            pass
        if latest is not None:
            prev = self.online
            self.state = latest.get("state")
            self.online = latest.get("online")
            self.latency = latest.get("latency")
            if latest.get("profiles") is not None:
                self.profiles = latest.get("profiles") or []
                self.nets = latest.get("nets") or []
            if prev is False and self.online is True:
                self.add_event("ok", "外网已恢复")
            elif prev is True and self.online is False:
                self.add_event("warn", "检测到外网不通")
            self._merge_events(self.daemon.fresh_hb())
            self.render()
        self.root.after(250, self._drain)

    def _tick(self):
        if self._closing:
            return
        now = dt.datetime.now()
        changed = False
        st = self.plan["state"]
        if st == "waiting":
            ns = self.plan.get("next_start")
            if ns and now >= ns:
                if self.plan.get("end_at") and now >= self.plan["end_at"]:
                    self._advance()
                else:
                    self.start_watchdog(self.plan.get("end_at"))
                changed = True
        elif st == "running":
            if self.plan.get("end_at") and now >= self.plan["end_at"]:
                self.stop_plan(auto=True)
                changed = True
            elif not self.daemon.running():
                hb = self.daemon.heartbeat() or {}
                if hb.get("phase") == "finished":
                    self.toast_msg("已到结束时间，守护自动停止", "ok")
                    self._advance()
                else:
                    self.toast_msg("守护进程已退出", "warn")
                    self.plan = {"state": "idle", "next_start": None,
                                 "end_at": None, "started_at": None}
                changed = True
            else:
                self._merge_events(self.daemon.fresh_hb())
                changed = True if self.plan["state"] == "running" else changed
        if self.theme_mode == "system" and resolve_theme("system") != self.theme:
            self.apply_theme()
            changed = False
        if changed:
            self.render()
        self.root.after(1000, self._tick)

    def _read_log_all(self):
        try:
            if not os.path.exists(LOG_PATH):
                return []
            with open(LOG_PATH, "rb") as f:
                data = f.read()
            self._log_pos = len(data)
            out = []
            for ln in data.decode("utf-8", "replace").splitlines():
                if not ln.strip():
                    continue
                lvl = "INFO"
                for l in ("DEBUG", "WARNING", "ERROR"):
                    if f"[{l}]" in ln:
                        lvl = l
                        break
                out.append((lvl, ln))
            return out[-800:]
        except Exception:
            return []

    def _tail_log(self):
        if self._closing:
            return
        try:
            if self._log_buf is None:
                self._log_buf = self._read_log_all()
            elif os.path.exists(LOG_PATH):
                size = os.path.getsize(LOG_PATH)
                if size < self._log_pos:
                    self._log_pos = 0
                if size > self._log_pos:
                    with open(LOG_PATH, "rb") as f:
                        f.seek(self._log_pos)
                        data = f.read(256 * 1024)
                        self._log_pos = f.tell()
                    for ln in data.decode("utf-8", "replace").splitlines():
                        if not ln.strip():
                            continue
                        lvl = "INFO"
                        for l in ("DEBUG", "WARNING", "ERROR"):
                            if f"[{l}]" in ln:
                                lvl = l
                                break
                        self._log_buf.append((lvl, ln))
                    del self._log_buf[:-800]
            if self.page == "log":
                self._fill_log_widget()
        except Exception:
            pass
        self.root.after(1200, self._tail_log)

    def _fill_log_widget(self):
        buf = self._log_buf or []
        f = self.log_filter
        if f == "event":
            lines = [x for x in buf if x[0] != "DEBUG"]
        elif f == "warn":
            lines = [x for x in buf if x[0] in ("WARNING", "ERROR")]
        elif f == "error":
            lines = [x for x in buf if x[0] == "ERROR"]
        else:
            lines = buf
        t = self.txt_log
        t.configure(state="normal")
        t.delete("1.0", "end")
        if not lines:
            t.insert("end", "（这里还没有日志）\n\n点击「开始守护」后，断网、重连、恢复的每一步都会记录在这里。", "DEBUG")
        else:
            for lvl, ln in lines[-500:]:
                t.insert("end", ln + "\n", lvl)
        t.configure(state="disabled")
        t.see("end")

    def refresh_log(self):
        self._log_buf = self._read_log_all()
        self._fill_log_widget()
        self.toast_msg("日志已刷新", "ok")
        self.render()

    def clear_log_view(self):
        self._log_buf = []
        self._fill_log_widget()
        self.toast_msg("显示已清空（文件未改动）", "ok")
        self.render()

    def copy_log(self):
        try:
            text = "\n".join(ln for _, ln in (self._log_buf or [])[-300:])
            self.root.clipboard_clear()
            self.root.clipboard_append(text or "(空)")
            self.toast_msg("已复制到剪贴板", "ok")
        except Exception:
            self.toast_msg("复制失败", "error")
        self.render()

    def open_log(self):
        self.open_path(LOG_PATH if os.path.exists(LOG_PATH) else BASE_DIR)

    def open_path(self, path):
        try:
            os.startfile(path)  # type: ignore[attr-defined]
        except Exception as exc:
            self.toast_msg(f"打不开：{exc}", "error")
            self.render()

    def open_location(self):
        try:
            os.startfile("ms-settings:privacy-location")  # type: ignore[attr-defined]
        except Exception:
            self.toast_msg("请手动打开 设置 > 隐私和安全性 > 位置", "warn")
            self.render()

    def make_desktop_shortcut(self):
        cands = [os.path.join(os.path.expanduser("~"), "Desktop"),
                 os.path.join(os.environ.get("OneDrive", ""), "Desktop"),
                 os.path.join(os.environ.get("USERPROFILE", ""), "Desktop")]
        dest = next((c for c in cands if c and os.path.isdir(c)), "")
        if not dest:
            self.toast_msg("找不到桌面文件夹", "error")
            self.render()
            return
        lnk = create_shortcut(dest)
        ok = os.path.exists(lnk)
        self.toast_msg("桌面快捷方式已创建" if ok else "创建失败，可手动发送快捷方式", "ok" if ok else "error")
        self.render()

    def relaunch_elevated(self):
        try:
            if paths.IS_FROZEN:
                exe, params, workdir = sys.executable, "", str(paths.APP_ROOT)
            else:
                exe = pythonw_exe()
                params = subprocess.list2cmdline([os.path.abspath(__file__)])
                workdir = BASE_DIR
            rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, workdir, 1)
        except Exception as exc:
            self.toast_msg(f"提权失败：{exc}", "error")
            return
        if rc > 32:
            self._closing = True
            try:
                self.daemon.stop()
            except Exception:
                pass
            self.root.destroy()

    # ------------------------------------------------------------ 生命周期
    def _restore_daemon(self):
        hb = self.daemon.fresh_hb(30)
        if not hb or not pid_alive(int(hb.get("pid") or 0)):
            return
        if hb.get("phase") not in ("running", "fixing"):
            return
        self.daemon.external = True
        started = float(hb.get("started") or time.time())
        dl = float(hb.get("deadline") or 0)
        self.plan.update(state="running",
                         started_at=dt.datetime.fromtimestamp(started),
                         end_at=dt.datetime.fromtimestamp(dl) if dl else None,
                         next_start=None)
        self._merge_events(hb)
        self.toast = ("检测到后台守护正在运行，已接管显示", "ok", time.time())

    def on_close(self):
        save_cfg(self.cfg)
        running = self.plan["state"] == "running"
        if running and not self.cfg.get("keep_background"):
            if not messagebox.askyesno(
                    "守护还在运行",
                    "关闭窗口会同时停止自动重连。\n\n"
                    "如果希望关掉界面后它继续工作，请先在「计划任务」里打开"
                    "「关闭窗口后继续守护」。\n\n仍要退出吗？",
                    parent=self.root):
                return
        self._closing = True
        if running and not self.cfg.get("keep_background"):
            try:
                self.daemon.stop()
            except Exception:
                pass
        try:
            self.root.destroy()
        except Exception:
            pass

    def capture(self, path):
        """把窗口画成 BMP（仅用于自测/反馈截图）。"""
        try:
            user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
            hwnd = int(user32.GetParent(self.root.winfo_id()) or self.root.winfo_id())

            class RECT(ctypes.Structure):
                _fields_ = [("l", ctypes.c_long), ("t", ctypes.c_long),
                            ("r", ctypes.c_long), ("b", ctypes.c_long)]

            class BIH(ctypes.Structure):
                _fields_ = [("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_long),
                            ("biHeight", ctypes.c_long), ("biPlanes", ctypes.c_uint16),
                            ("biBitCount", ctypes.c_uint16), ("biCompression", ctypes.c_uint32),
                            ("biSizeImage", ctypes.c_uint32), ("biXPelsPerMeter", ctypes.c_long),
                            ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", ctypes.c_uint32),
                            ("biClrImportant", ctypes.c_uint32)]

            r = RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(r))
            w, h = r.r - r.l, r.b - r.t
            hdc = user32.GetWindowDC(hwnd)
            mem = gdi32.CreateCompatibleDC(hdc)
            bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
            gdi32.SelectObject(mem, bmp)
            user32.PrintWindow(hwnd, mem, 2)
            bi = BIH()
            bi.biSize = ctypes.sizeof(BIH)
            bi.biWidth, bi.biHeight = w, -h
            bi.biPlanes, bi.biBitCount = 1, 32
            buf = ctypes.create_string_buffer(w * h * 4)
            gdi32.GetDIBits(mem, bmp, 0, h, buf, ctypes.byref(bi), 0)
            with open(path, "wb") as f:
                f.write(b"BM" + struct.pack("<IHHI", 54 + len(buf), 0, 0, 54))
                f.write(struct.pack("<IiiHHIIiiII", 40, w, -h, 1, 32, 0, len(buf),
                                    2835, 2835, 0, 0))
                f.write(buf)
            return True
        except Exception:
            return False


# ----------------------------------------------------------------- 时间计算
def compute_end(sch, start):
    if sch.get("end_mode") != "at":
        return None
    et = parse_hhmm(sch.get("end")) or dt.time(23, 59)
    end = start.replace(hour=et.hour, minute=et.minute, second=0, microsecond=0)
    if end <= start:
        end += dt.timedelta(days=1)
    return end


def calc_window(cfg, now):
    """本次计划窗口 (start, end)；end 为 None 表示永不结束。"""
    sch = cfg["schedule"]
    if sch.get("mode") == "now":
        return now, compute_end(sch, now)
    st_t = parse_hhmm(sch.get("start")) or dt.time(0, 0)
    today_start = now.replace(hour=st_t.hour, minute=st_t.minute, second=0, microsecond=0)
    if sch.get("daily"):
        today_end = compute_end(sch, today_start)
        if now >= today_start and (today_end is None or now < today_end):
            return now, today_end
        if now >= today_start:
            today_start += dt.timedelta(days=1)
        return today_start, compute_end(sch, today_start)
    start = today_start if today_start > now else today_start + dt.timedelta(days=1)
    return start, compute_end(sch, start)


def _report_error(exc_type, exc, tb):
    """pythonw 下没有控制台，出错时写日志并弹窗，避免"双击没反应"。"""
    import traceback
    text = "".join(traceback.format_exception(exc_type, exc, tb))
    try:
        with open(paths.ERROR_LOG_PATH, "a", encoding="utf-8") as f:
            f.write(time.strftime("[%Y-%m-%d %H:%M:%S]\n") + text + "\n")
    except Exception:
        pass
    try:
        messagebox.showerror(APP_NAME, "出错了，详情已写入 wifi_guard_error.log\n\n" + text[-900:])
    except Exception:
        pass


def main() -> int:
    paths.ensure_runtime_dir()
    set_dpi_awareness()
    root = tk.Tk()
    root.tk.call("tk", "scaling", max(1.0, root.winfo_fpixels("1i") / 96.0))
    cfg = load_cfg()
    apply_palette(resolve_theme(cfg.get("theme", "light")))
    style_windows(root, C_THEME_NAME, C_CAPTION)
    try:
        # 多尺寸图标：标题栏 16px、任务栏 32px、Alt+Tab 64px 都是清晰的新版盾牌
        icons = [tk.PhotoImage(data=base64.b64encode(app_icon_png(sz)).decode("ascii"), master=root)
                 for sz in (64, 32, 16)]
        root.iconphoto(True, *icons)
        root._icon_ref = icons  # type: ignore[attr-defined]
    except Exception:
        pass

    selftest = "--selftest" in sys.argv
    try:
        app = App(root, selftest=selftest)
    except Exception:
        import traceback
        _report_error(*sys.exc_info())
        raise

    if selftest:
        def shots():
            outdir = os.environ.get("WIFIGUARD_SHOT_DIR", str(paths.RUNTIME_DIR / "_devshots"))
            try:
                os.makedirs(outdir, exist_ok=True)
            except Exception:
                pass
            pages = ("overview", "rules", "plan", "log", "settings")
            for pg in pages:
                app.page = pg
                app.render()
                root.update_idletasks()
                root.update()
                app.capture(os.path.join(outdir, f"ui_{app.theme}_{pg}.bmp"))
            # 深色主题
            app.theme_mode = "dark"
            app.apply_theme(force=True)
            for pg in ("overview", "settings"):
                app.page = pg
                app.render()
                root.update_idletasks()
                root.update()
                app.capture(os.path.join(outdir, f"ui_dark_{pg}.bmp"))
            app.picker = {"kind": "white"}
            app.page = "rules"
            app.render()
            root.update_idletasks()
            root.update()
            app.capture(os.path.join(outdir, "ui_picker.bmp"))
            app.picker = None
            app._closing = True
            root.destroy()
        root.after(1500, shots)

    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
