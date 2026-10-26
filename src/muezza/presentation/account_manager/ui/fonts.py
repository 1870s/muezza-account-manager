# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 bet3rd
# Copyright (C) 2026 muezza (https://muezza.at/)

"""The bundled display font (Poppins ExtraBold): CS2 ratings and the wordmark."""

from __future__ import annotations

import sys
from pathlib import Path

from PyQt5.QtGui import QFont, QFontDatabase

_family: str | None = None
_loaded = False


def _fonts_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / "assets" / "fonts"
    return Path(__file__).resolve().parents[5] / "assets" / "fonts"


def display_family() -> str | None:
    """Poppins ExtraBold's family name, loaded once; None if unavailable."""
    global _family, _loaded
    if not _loaded:
        _loaded = True
        try:
            ttf = _fonts_dir() / "Poppins-ExtraBold.ttf"
            if ttf.exists():
                families = QFontDatabase.applicationFontFamilies(QFontDatabase.addApplicationFont(str(ttf)))
                _family = families[0] if families else None
        except Exception:  # noqa: BLE001 - the font is cosmetic
            _family = None
    return _family


def display_font(px: int, weight: int = 800) -> QFont:
    """Poppins at ``px`` pixels, or a heavy Segoe UI when it can't be loaded."""
    family = display_family()
    font = QFont(family or "Segoe UI")
    font.setPixelSize(px)
    if not family:
        font.setWeight(QFont.Black if weight >= 800 else QFont.Bold)
    return font
