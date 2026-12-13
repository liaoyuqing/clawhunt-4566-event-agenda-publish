"""群二维码接口桩：EVT-06 交付前，按素材 id + 版本生成稳定的演示二维码图。

同一 asset_id + version 永远得到同一张图，方便「替换入口后二维码变了」被断言。
真图由 EVT-06 的素材服务提供，本单只存引用（asset_id + version）。
"""
from __future__ import annotations

import hashlib
import struct
import zlib

MODULES = 25
SCALE = 9
QUIET = 3


def _png(width: int, height: int, rows: list[bytes]) -> bytes:
    raw = b"".join(b"\x00" + row for row in rows)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


def _finder(grid: list[list[int]], top: int, left: int) -> None:
    for dy in range(7):
        for dx in range(7):
            edge = dy in (0, 6) or dx in (0, 6)
            core = 2 <= dy <= 4 and 2 <= dx <= 4
            grid[top + dy][left + dx] = 1 if (edge or core) else 0


def qr_png(asset_id: str, version: str) -> bytes:
    seed = hashlib.sha256((asset_id + "|" + str(version)).encode("utf-8")).digest()
    grid = [[0] * MODULES for _ in range(MODULES)]
    _finder(grid, 0, 0)
    _finder(grid, 0, MODULES - 7)
    _finder(grid, MODULES - 7, 0)
    for i in range(8, MODULES - 8):
        grid[6][i] = 1 if i % 2 == 0 else 0
        grid[i][6] = 1 if i % 2 == 0 else 0
    bits = "".join(format(b, "08b") for b in seed) * 3
    cursor = 0
    for y in range(MODULES):
        for x in range(MODULES):
            if (y < 8 and x < 8) or (y < 8 and x >= MODULES - 8) or (y >= MODULES - 8 and x < 8):
                continue
            if y == 6 or x == 6:
                continue
            grid[y][x] = 1 if bits[cursor % len(bits)] == "1" else 0
            cursor += 1
    size = (MODULES + QUIET * 2) * SCALE
    rows: list[bytes] = []
    for py in range(size):
        my = py // SCALE - QUIET
        row = bytearray()
        for px in range(size):
            mx = px // SCALE - QUIET
            on = 0 <= mx < MODULES and 0 <= my < MODULES and grid[my][mx] == 1
            row.append(0 if on else 255)
        rows.append(bytes(row))
    return _png(size, size, rows)
