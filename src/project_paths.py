"""Wifi Guard 的统一路径定义（同时支持源码运行与打包运行）。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

IS_FROZEN = bool(getattr(sys, "frozen", False))
_SOURCE_ROOT = Path(__file__).resolve().parent.parent
_BUNDLE_ROOT = Path(getattr(sys, "_MEIPASS", _SOURCE_ROOT))

if IS_FROZEN:
    APP_ROOT = Path(sys.executable).resolve().parent
    SRC_DIR = _BUNDLE_ROOT
    ASSETS_DIR = APP_ROOT / "assets"
    if not ASSETS_DIR.exists():
        ASSETS_DIR = _BUNDLE_ROOT / "assets"
    DOCS_DIR = APP_ROOT / "docs"
    if not DOCS_DIR.exists():
        DOCS_DIR = _BUNDLE_ROOT / "docs"
    _runtime_override = os.environ.get("WIFIGUARD_RUNTIME_DIR", "").strip()
    if _runtime_override:
        RUNTIME_DIR = Path(_runtime_override).expanduser()
    else:
        RUNTIME_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "Wifi Guard" / "runtime"
    WATCHDOG_PATH = Path(sys.executable).resolve()
else:
    APP_ROOT = _SOURCE_ROOT
    SRC_DIR = Path(__file__).resolve().parent
    ASSETS_DIR = APP_ROOT / "assets"
    DOCS_DIR = APP_ROOT / "docs"
    RUNTIME_DIR = APP_ROOT / "runtime"
    WATCHDOG_PATH = SRC_DIR / "wifi_auto_reconnect.py"

ICON_PATH = ASSETS_DIR / "wifi_guard.ico"
HELP_PATH = DOCS_DIR / "使用说明.md"

CONFIG_PATH = RUNTIME_DIR / "wifi_guard_config.json"
STATE_PATH = RUNTIME_DIR / "wifi_guard_state.json"
STOP_PATH = RUNTIME_DIR / "wifi_guard.stop"
LOG_PATH = RUNTIME_DIR / "wifi_watchdog.log"
ERROR_LOG_PATH = RUNTIME_DIR / "wifi_guard_error.log"


def ensure_runtime_dir() -> None:
    """确保可写运行时目录存在。"""
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
