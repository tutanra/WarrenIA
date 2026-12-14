"""Preferencias guardadas junto a la caché."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from warrenia.paths import settings_path
from warrenia.ui.theme import theme_by_id


@dataclass
class Settings:
    theme: str = "grafito"


def load_settings(path: Path | None = None) -> Settings:
    file = path or settings_path()
    if not file.exists():
        return Settings()
    try:
        payload = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeError):
        return Settings()
    theme = theme_by_id(str(payload.get("theme") or "")).id
    return Settings(theme=theme)


def save_settings(settings: Settings, path: Path | None = None) -> None:
    file = path or settings_path()
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps({"theme": settings.theme}, indent=2), encoding="utf-8")
