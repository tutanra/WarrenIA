"""Rutas de trabajo del proyecto."""

from __future__ import annotations

from pathlib import Path


def app_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "pyproject.toml").exists():
            return parent
    return Path.cwd()


def cache_dir() -> Path:
    path = app_root() / "cache" / "ohlcv"
    path.mkdir(parents=True, exist_ok=True)
    return path


def export_dir() -> Path:
    path = app_root() / "exports"
    path.mkdir(parents=True, exist_ok=True)
    return path
