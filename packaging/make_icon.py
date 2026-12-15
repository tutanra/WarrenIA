"""Copia el icono de la aplicación para el AppImage."""

from __future__ import annotations

import sys
from pathlib import Path


def write_icon(path: Path) -> None:
    source = Path(__file__).resolve().parents[1] / "src" / "warrenia" / "ui" / "icon.png"
    path.write_bytes(source.read_bytes())


if __name__ == "__main__":
    write_icon(Path(sys.argv[1]))
