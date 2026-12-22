#!/usr/bin/env python3
"""重新生成 assets/wifi_guard.ico。"""

from __future__ import annotations

import argparse
from pathlib import Path

from app_icon import ICON_SIZES, make_ico_file
from project_paths import ICON_PATH


def main() -> int:
    parser = argparse.ArgumentParser(description="生成 Wifi Guard 多尺寸图标")
    parser.add_argument("output", nargs="?", default=str(ICON_PATH), help="输出 .ico 路径")
    args = parser.parse_args()
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    ok = make_ico_file(str(output))
    if ok:
        print(f"已生成 {output}（{', '.join(map(str, ICON_SIZES))} px）")
        return 0
    print(f"生成失败: {output}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
