"""Wifi Guard 的应用图标生成器。

图标采用真正的镂空样式：透明背景、黑色线稿盾牌与 WiFi 信号，
外缘附一圈很细的白色光晕，兼顾浅色与深色桌面/任务栏。
"""

from __future__ import annotations

import math
import struct
import zlib

from image_tools import clamp, png_rgba

ICON_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def _arc_edge(x, y, cx, cy, rad, half_w, span):
    dx, dy = x - cx, y - cy
    d = (dx * dx + dy * dy) ** 0.5
    ang = math.degrees(math.atan2(dy, dx))
    diff = abs(((ang + 90 + 180) % 360) - 180)
    if diff <= span:
        return abs(d - rad) - half_w
    best = 9.0
    for a in (-90 - span, -90 + span):
        ar = math.radians(a)
        best = min(best, ((x - (cx + rad * math.cos(ar))) ** 2
                          + (y - (cy + rad * math.sin(ar))) ** 2) ** 0.5)
    return best - half_w


def _bez(p0, p1, p2, p3, n=16):
    out = []
    for i in range(n + 1):
        t = i / n
        mt = 1 - t
        out.append((mt ** 3 * p0[0] + 3 * mt * mt * t * p1[0]
                    + 3 * mt * t * t * p2[0] + t ** 3 * p3[0],
                    mt ** 3 * p0[1] + 3 * mt * mt * t * p1[1]
                    + 3 * mt * t * t * p2[1] + t ** 3 * p3[1]))
    return out


def _crest_shield():
    """校徽式盾牌：顶边中间略下凹、两侧肩角挺立、腰线以下收拢成尖底。"""
    pts = _bez((0.155, 0.150), (0.29, 0.156), (0.41, 0.118), (0.50, 0.082), 16)
    pts += _bez((0.50, 0.082), (0.59, 0.118), (0.71, 0.156), (0.845, 0.150), 16)[1:]
    pts += [(0.845, 0.375)]
    pts += _bez((0.845, 0.375), (0.845, 0.585), (0.725, 0.755), (0.50, 0.880), 20)[1:]
    pts += _bez((0.50, 0.880), (0.275, 0.755), (0.155, 0.585), (0.155, 0.375), 20)[1:]
    pts.append(pts[0])
    return pts


_SHIELD_PTS = _crest_shield()


def _poly_dist(x, y, pts):
    best = 9.0
    for i in range(len(pts) - 1):
        ax, ay = pts[i]
        bx, by = pts[i + 1]
        vx, vy = bx - ax, by - ay
        wx, wy = x - ax, y - ay
        length_sq = vx * vx + vy * vy
        t = 0.0 if length_sq <= 0 else max(0.0, min(1.0, (wx * vx + wy * vy) / length_sq))
        dx, dy = wx - t * vx, wy - t * vy
        d = dx * dx + dy * dy
        if d < best:
            best = d
    return best ** 0.5


def _icon_rgba(size: int) -> bytes:
    """透明底 + 黑色线条的盾牌轮廓与 WiFi 信号，外缘带白色光晕。"""
    px = 1.0 / max(1, size)
    simple = size <= 24
    shield_half_width = 0.060 if simple else 0.040
    wifi_half_width = 0.052 if simple else 0.028
    halo = 0.0 if size < 32 else 0.014
    cx, cy = 0.5, 0.545
    dot_radius = 0.062 if simple else 0.050
    arcs = ((0.150, 46.0), (0.310, 42.0)) if simple else (
        (0.100, 46.0), (0.200, 43.0), (0.300, 40.0))
    rows = []
    for j in range(size):
        y = (j + 0.5) / size
        row = bytearray()
        for i in range(size):
            x = (i + 0.5) / size
            shield_dist = _poly_dist(x, y, _SHIELD_PTS)
            wifi_dist = abs(math.hypot(x - cx, y - cy) - dot_radius)
            for radius, span in arcs:
                wifi_dist = min(wifi_dist, _arc_edge(x, y, cx, cy, radius, 0.0, span))
            shield_ink = clamp((shield_half_width - shield_dist) / px + 0.5, 0.0, 1.0)
            wifi_ink = clamp((wifi_half_width - wifi_dist) / px + 0.5, 0.0, 1.0)
            ink = max(shield_ink, wifi_ink)
            if halo > 0:
                shield_halo = clamp((shield_half_width + halo - shield_dist) / px + 0.5, 0.0, 1.0)
                wifi_halo = clamp((wifi_half_width + halo - wifi_dist) / px + 0.5, 0.0, 1.0)
                glow = max(shield_halo, wifi_halo)
            else:
                glow = 0.0
            alpha = ink + glow * (1 - ink)
            if alpha <= 0.004:
                row += b"\x00\x00\x00\x00"
                continue
            white = 255 * glow * (1 - ink)
            black = 17 * ink
            red = (white + black) / alpha
            green = (white + black) / alpha
            blue = (white + 19 * ink) / alpha
            row += bytes((int(clamp(red, 0, 255)), int(clamp(green, 0, 255)),
                          int(clamp(blue, 0, 255)), int(clamp(alpha, 0.0, 1.0) * 255)))
        rows.append(bytes(row))
    return png_rgba(size, size, rows)


def app_icon_png(size: int = 64) -> bytes:
    return _icon_rgba(size)


def _ico_dib(png: bytes, size: int) -> bytes:
    """把 RGBA PNG 拆成 ICO 用的 32bpp DIB（小尺寸帧，兼容性最好）。"""
    raw = zlib.decompress(png[png.index(b"IDAT") + 4: png.rindex(b"IEND") - 8])
    stride = size * 4 + 1
    xor = bytearray()
    for y in range(size - 1, -1, -1):
        line = raw[y * stride + 1:(y + 1) * stride]
        for x in range(0, len(line), 4):
            r, g, b, a = line[x:x + 4]
            xor += bytes((b, g, r, a))
    mask_row = ((size + 31) // 32) * 4
    mask = bytes(mask_row * size)
    header = struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0,
                         len(xor) + len(mask), 0, 0, 0, 0)
    return header + bytes(xor) + mask


def make_ico_bytes() -> bytes:
    frames = []
    for size in ICON_SIZES:
        png = app_icon_png(size)
        frames.append((size, png if size >= 128 else _ico_dib(png, size)))
    out = bytearray(struct.pack("<HHH", 0, 1, len(frames)))
    offset = 6 + 16 * len(frames)
    for size, data in frames:
        out += struct.pack("<BBBBHHII", 0 if size >= 256 else size,
                           0 if size >= 256 else size, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    for _, data in frames:
        out += data
    return bytes(out)


def make_ico_file(dest: str) -> bool:
    """写出 16–256 共 9 个尺寸的 ICO，小尺寸用 DIB、大尺寸用 PNG。"""
    try:
        with open(dest, "wb") as f:
            f.write(make_ico_bytes())
        return True
    except OSError:
        return False
