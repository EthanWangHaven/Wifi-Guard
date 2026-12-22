"""界面与图标共用的轻量 PNG 编码工具。"""

from __future__ import annotations

import struct
import zlib


def clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    return (struct.pack(">I", len(data)) + tag + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))


def png_bytes(width: int, height: int, rows: list[bytes]) -> bytes:
    """编码 RGB PNG；每行由调用方提供原始 RGB 字节。"""
    raw = b"".join(b"\x00" + row for row in rows)
    return (b"\x89PNG\r\n\x1a\n"
            + _png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + _png_chunk(b"IDAT", zlib.compress(raw, 6))
            + _png_chunk(b"IEND", b""))


def png_rgba(width: int, height: int, rows: list[bytes]) -> bytes:
    """编码 RGBA PNG；Tk 可逐像素合成透明背景。"""
    raw = b"".join(b"\x00" + row for row in rows)
    return (b"\x89PNG\r\n\x1a\n"
            + _png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + _png_chunk(b"IDAT", zlib.compress(raw, 9))
            + _png_chunk(b"IEND", b""))
