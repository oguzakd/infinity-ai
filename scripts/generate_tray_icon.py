"""Render the project's original infinity tray mark with only Python stdlib."""

from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1] / "infinity_app" / "assets"


def png(size: int) -> bytes:
    scale = 4
    width = height = size * scale
    pixels = bytearray(width * height * 4)

    def dot(cx: float, cy: float, radius: float, color: tuple[int, int, int]) -> None:
        x0, x1 = max(0, int(cx - radius)), min(width - 1, int(cx + radius))
        y0, y1 = max(0, int(cy - radius)), min(height - 1, int(cy + radius))
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                if (x - cx) ** 2 + (y - cy) ** 2 <= radius**2:
                    i = (y * width + x) * 4
                    pixels[i : i + 4] = bytes((*color, 255))

    bg = (size * 0.14, size * 0.14, size * 0.72, size * 0.72)
    radius = size * 0.17
    for y in range(height):
        for x in range(width):
            px, py = x / scale + 0.5, y / scale + 0.5
            qx, qy = max(bg[0] + radius - px, 0, px - bg[2] + radius), max(bg[1] + radius - py, 0, py - bg[3] + radius)
            if qx * qx + qy * qy <= radius * radius:
                u = max(0.0, min(1.0, (px + py) / (size * 2)))
                color = (int(23 + 13 * u), int(26 + 7 * u), int(43 + 16 * u), 255)
                i = (y * width + x) * 4
                pixels[i : i + 4] = bytes(color)

    thickness = size * 0.075 * scale
    count = 2400
    for index in range(count + 1):
        t = math.tau * index / count
        px = size / 2 + math.sin(t) * size * 0.34
        py = size / 2 + math.sin(2 * t) * size * 0.22
        u = (px + py) / (size * 2)
        color = (int(188 - 82 * u), int(140 + 89 * u), int(255 - 10 * u))
        dot(px * scale, py * scale, thickness / 2, color)

    # Box-filter 4x supersampling for clean tray edges.
    out = bytearray(size * size * 4)
    for y in range(size):
        for x in range(size):
            sums = [0, 0, 0, 0]
            for dy in range(scale):
                for dx in range(scale):
                    src = ((y * scale + dy) * width + x * scale + dx) * 4
                    for channel in range(4):
                        sums[channel] += pixels[src + channel]
            dst = (y * size + x) * 4
            out[dst : dst + 4] = bytes(value // (scale * scale) for value in sums)

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    rows = b"".join(b"\0" + out[y * size * 4 : (y + 1) * size * 4] for y in range(size))
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(rows, 9))
        + chunk(b"IEND", b"")
    )


ROOT.mkdir(parents=True, exist_ok=True)
(ROOT / "infinity_tray.png").write_bytes(png(64))
icon = png(128)
entry = struct.pack("<BBBBHHII", 128, 128, 0, 0, 1, 32, len(icon), 22)
(ROOT / "infinity_tray.ico").write_bytes(struct.pack("<HHH", 0, 1, 1) + entry + icon)
