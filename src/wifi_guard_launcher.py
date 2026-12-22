#!/usr/bin/env python3
"""Wifi Guard 统一入口：默认启动 GUI，传入 --daemon 时启动后台守护。"""

from __future__ import annotations

import sys


def main() -> int:
    if "--daemon" in sys.argv[1:]:
        sys.argv = [sys.argv[0], *(arg for arg in sys.argv[1:] if arg != "--daemon")]
        from wifi_auto_reconnect import main as daemon_main
        return daemon_main()

    from wifi_auto_reconnect_gui import main as gui_main
    return gui_main()


if __name__ == "__main__":
    raise SystemExit(main())
