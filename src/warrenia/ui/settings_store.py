"""Preferencias guardadas junto a la caché."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from warrenia.paths import settings_path
from warrenia.ui.prompts import DEFAULT_PROMPT_NAME
from warrenia.ui.theme import normalize_scale, theme_by_id


@dataclass
class Settings:
    theme: str = "grafito"
    ui_scale: float = 1.0
    prompts: list[tuple[str, str]] = field(default_factory=list)
    default_prompt: str | None = None


def load_settings(path: Path | None = None) -> Settings:
    file = path or settings_path()
    if not file.exists():
        return Settings()
    try:
        payload = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeError):
        return Settings()
    if not isinstance(payload, dict):
        return Settings()
    theme = theme_by_id(str(payload.get("theme") or "")).id
    prompts = _prompts(payload.get("prompts"))
    default_prompt = payload.get("default_prompt")
    if not isinstance(default_prompt, str):
        default_prompt = None
    return Settings(
        theme=theme,
        ui_scale=normalize_scale(payload.get("ui_scale", 1.0)),
        prompts=prompts,
        default_prompt=default_prompt,
    )


def _prompts(raw: object) -> list[tuple[str, str]]:
    if not isinstance(raw, list):
        return []
    prompts: list[tuple[str, str]] = []
    seen: set[str] = set()
    for item in raw:
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        text = item.get("text")
        if not isinstance(name, str) or not isinstance(text, str):
            continue
        title = name.strip()
        if not title or title == DEFAULT_PROMPT_NAME or title in seen:
            continue
        seen.add(title)
        prompts.append((title, text))
    return prompts


def save_settings(settings: Settings, path: Path | None = None) -> None:
    file = path or settings_path()
    file.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "theme": settings.theme,
        "ui_scale": normalize_scale(settings.ui_scale),
        "prompts": [{"name": name, "text": text} for name, text in settings.prompts],
        "default_prompt": settings.default_prompt,
    }
    file.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
