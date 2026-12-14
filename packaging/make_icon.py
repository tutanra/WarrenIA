"""Icono plano para el AppImage."""

from __future__ import annotations

import struct
import sys
import zlib
from pathlib import Path


def write_icon(path: Path, size: int = 128) -> None:
    red, green, blue = 0x3D, 0x8B, 0x6E
    rows = bytearray()
    for _ in range(size):
        rows.append(0)
        rows.extend(bytes((red, green, blue)) * size)
    payload = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", _header(size)) + _chunk(b"IDAT", zlib.compress(bytes(rows), 9))
    payload += _chunk(b"IEND", b"")
    path.write_bytes(payload)


def _header(size: int) -> bytes:
    return struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)


def _chunk(tag: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


if __name__ == "__main__":
    write_icon(Path(sys.argv[1]))
