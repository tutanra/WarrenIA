"""Temas, relojes y preferencias."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from warrenia.domain.clocks import describe_clocks
from warrenia.ui.settings_store import Settings, load_settings, save_settings
from warrenia.ui.theme import THEMES, stylesheet, theme_by_id


def test_themes_include_common_light_and_dark_palettes() -> None:
    kinds = {theme.kind for theme in THEMES}
    assert kinds == {"Oscuro", "Claro"}
    assert {theme.id for theme in THEMES} >= {"grafito", "medianoche", "nord", "dracula", "papel", "nieve", "solar", "lino"}


def test_stylesheet_follows_the_palette() -> None:
    theme = theme_by_id("papel")
    css = stylesheet(theme)
    assert theme.window in css
    assert theme.accent in css
    assert theme_by_id("no-existe").id == "grafito"


def test_settings_roundtrip(tmp_path) -> None:
    path = tmp_path / "configuracion.json"
    save_settings(Settings(theme="nord"), path)
    assert load_settings(path).theme == "nord"
    path.write_text('{"theme": "no-existe"}', encoding="utf-8")
    assert load_settings(path).theme == "grafito"


def test_clocks_show_new_york_and_the_local_zone() -> None:
    moment = datetime(2026, 12, 14, 16, 7, 5, tzinfo=ZoneInfo("Europe/Madrid"))
    ny, local = describe_clocks(moment, local_zone=ZoneInfo("Europe/Madrid"))
    assert ny.startswith("Nueva York")
    assert "10:07:05" in ny
    assert "14 dic" in ny
    assert local.startswith("Local")
    assert "16:07:05" in local
    assert "14 dic" in local
