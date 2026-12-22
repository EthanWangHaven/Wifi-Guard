"""Wifi Guard 的统一路径定义。"""

from __future__ import annotations

from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
APP_ROOT = SRC_DIR.parent
ASSETS_DIR = APP_ROOT / "assets"
DOCS_DIR = APP_ROOT / "docs"
RUNTIME_DIR = APP_ROOT / "runtime"

ICON_PATH = ASSETS_DIR / "wifi_guard.ico"
HELP_PATH = DOCS_DIR / "使用说明.md"
WATCHDOG_PATH = SRC_DIR / "wifi_auto_reconnect.py"

CONFIG_PATH = RUNTIME_DIR / "wifi_guard_config.json"
STATE_PATH = RUNTIME_DIR / "wifi_guard_state.json"
STOP_PATH = RUNTIME_DIR / "wifi_guard.stop"
LOG_PATH = RUNTIME_DIR / "wifi_watchdog.log"
ERROR_LOG_PATH = RUNTIME_DIR / "wifi_guard_error.log"


def ensure_runtime_dir() -> None:
    """确保可写运行时目录存在。"""
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
