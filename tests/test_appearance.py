"""Temas, relojes y preferencias."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from warrenia.domain.clocks import describe_clocks
from warrenia.ui.settings_store import Settings, load_settings, save_settings
from warrenia.ui.theme import THEMES, stylesheet, theme_by_id, ui_scale, use_scale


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
    save_settings(Settings(theme="nord", ui_scale=1.3), path)
    loaded = load_settings(path)
    assert loaded.theme == "nord"
    assert loaded.ui_scale == 1.3
    path.write_text('{"theme": "no-existe"}', encoding="utf-8")
    missing = load_settings(path)
    assert missing.theme == "grafito"
    assert missing.ui_scale == 1.0
    path.write_text('{"theme": "grafito", "ui_scale": "grande"}', encoding="utf-8")
    assert load_settings(path).ui_scale == 1.0
    path.write_text('{"theme": "grafito", "ui_scale": 3}', encoding="utf-8")
    assert load_settings(path).ui_scale == 1.0


def test_stylesheet_scales_the_base_font() -> None:
    previous = ui_scale()
    try:
        use_scale(1.5)
        css = stylesheet(theme_by_id("papel"))
        assert "font-size: 20px" in css
        assert "font-size: 13px" not in css
        use_scale(0.8)
        shrunk = stylesheet(theme_by_id("papel"))
        assert "font-size: 10px" in shrunk
        assert "1px solid" in shrunk
    finally:
        use_scale(previous)


def test_cash_session_marks_the_new_york_day() -> None:
    from warrenia.domain.sessions import day_fraction, session_state

    opened = datetime(2026, 12, 15, 16, 0, tzinfo=ZoneInfo("Europe/Madrid"))
    assert session_state(opened) == "open"
    assert abs(day_fraction(opened) - 10 / 24) < 0.001
    before = datetime(2026, 12, 15, 7, 54, tzinfo=ZoneInfo("Europe/Madrid"))
    assert session_state(before) == "before"
    assert day_fraction(before) < 2 / 24
    closed = datetime(2026, 12, 15, 23, 0, tzinfo=ZoneInfo("Europe/Madrid"))
    assert session_state(closed) == "after"
    weekend = datetime(2026, 12, 19, 16, 0, tzinfo=ZoneInfo("Europe/Madrid"))
    assert session_state(weekend) == "weekend"


def test_clocks_show_new_york_and_the_local_zone() -> None:
    moment = datetime(2026, 12, 14, 16, 7, 5, tzinfo=ZoneInfo("Europe/Madrid"))
    ny, local = describe_clocks(moment, local_zone=ZoneInfo("Europe/Madrid"))
    assert ny.startswith("Nueva York")
    assert "10:07:05" in ny
    assert "14 dic" in ny
    assert local.startswith("Local")
    assert "16:07:05" in local
    assert "14 dic" in local
