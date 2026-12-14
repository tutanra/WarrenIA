"""Rutas de trabajo del proyecto."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def app_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "pyproject.toml").exists():
            return parent
    return Path.cwd()


def work_root() -> Path:
    """Carpeta escribible: el proyecto en desarrollo y el perfil al instalar."""
    if not getattr(sys, "frozen", False):
        return app_root()
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        path = Path(base) / "WarrenIA"
    else:
        base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
        path = Path(base) / "warrenia"
    path.mkdir(parents=True, exist_ok=True)
    return path


def cache_dir() -> Path:
    path = work_root() / "cache" / "ohlcv"
    path.mkdir(parents=True, exist_ok=True)
    return path


def export_dir() -> Path:
    path = work_root() / "exports"
    path.mkdir(parents=True, exist_ok=True)
    return path


def market_path() -> Path:
    folder = work_root() / "cache"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / "mercado.json"


def settings_path() -> Path:
    folder = work_root() / "cache"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / "configuracion.json"


def portfolio_path() -> Path:
    folder = work_root() / "portfolio"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / "posiciones.json"
