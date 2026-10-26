# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 bet3rd
# Copyright (C) 2026 muezza (https://muezza.at/)

"""User-selectable accent colour: one base colour -> every shade the UI uses.

The QSS files reference shades as ``@accent``-style tokens and the surface
palette as ``@bg``-style tokens; ``render_qss`` fills both in. Painted widgets
read ``current()`` at paint time so a live change only needs a restyle +
repaint.
"""

import re
from dataclasses import dataclass

from PyQt5.QtGui import QColor

from muezza.presentation.account_manager.ui.theme import palette

DEFAULT_ACCENT = "#8b5cf6"  # muezza violet
# WareStore's red: an old settings.json still carries it as "the default".
LEGACY_DEFAULT_ACCENT = "#880808"

ACCENT_PRESETS: tuple[tuple[str, str], ...] = (
    ("Violet", DEFAULT_ACCENT),
    ("Indigo", "#5865f2"),
    ("Rose", "#e8456b"),
    ("Teal", "#14a8a0"),
    ("Amber", "#d98a13"),
    ("Crimson", LEGACY_DEFAULT_ACCENT),
)

_PANEL_BG = QColor(palette.BG)
_HEX_RE = re.compile(r"^#?([0-9a-fA-F]{6}|[0-9a-fA-F]{3})$")
_TOKEN_RE = re.compile(r"@([a-z][a-z-]*)")


@dataclass(frozen=True)
class AccentShades:
    base: str
    hover: str
    pressed: str
    disabled_bg: str
    disabled_text: str
    border: str  # checked checkbox outline
    bright: str  # accent used as text / icon on the dark background
    bright_hover: str
    sel_bg: str  # selected account card
    sel_border: str
    on_accent: str  # text drawn on top of `base`
    deep: str = ""  # far end of the primary-button gradient
    soft: str = ""  # translucent accent wash (hover rows, focus glow)


# Hand-tuned violet, matched to muezza.at (#8b5cf6 → #a78bfa → #c4b5fd).
_DEFAULT_SHADES = AccentShades(
    base="#8b5cf6",
    hover="#9a70f8",
    pressed="#7346e0",
    disabled_bg="#251d3b",
    disabled_text="#5a4c80",
    border="#a78bfa",
    bright="#a78bfa",
    bright_hover="#c4b5fd",
    sel_bg="#1d1630",
    sel_border="#8b5cf6",
    on_accent="#ffffff",
    deep="#6d4fe6",
    soft="rgba(139, 92, 246, 40)",
)


def parse_hex(value) -> str | None:
    """Lower-case ``#rrggbb`` for ``#rgb`` / ``rrggbb`` / … input, else None."""
    if not isinstance(value, str):
        return None
    m = _HEX_RE.match(value.strip())
    if not m:
        return None
    digits = m.group(1).lower()
    if len(digits) == 3:
        digits = "".join(ch * 2 for ch in digits)
    return "#" + digits


def normalize_accent(value) -> str:
    """Lower-case ``#rrggbb`` for a valid hex colour, else the default."""
    return parse_hex(value) or DEFAULT_ACCENT


def _mix(a: QColor, b: QColor, t: float) -> str:
    return QColor(
        round(a.red() + (b.red() - a.red()) * t),
        round(a.green() + (b.green() - a.green()) * t),
        round(a.blue() + (b.blue() - a.blue()) * t),
    ).name()


def accent_shades(accent: str) -> AccentShades:
    accent = normalize_accent(accent)
    if accent == DEFAULT_ACCENT:
        return _DEFAULT_SHADES
    base = QColor(accent)
    h, s, l, _ = base.getHslF()
    h = max(h, 0.0)  # achromatic colours report hue -1
    bright = QColor.fromHslF(h, min(1.0, s * 0.85 + 0.1), min(0.8, max(0.52, l + 0.25)))
    luminance = 0.2126 * base.redF() + 0.7152 * base.greenF() + 0.0722 * base.blueF()
    # The gradient's far end: a touch darker, hue nudged toward blue/violet.
    deep = QColor.fromHslF((h + 0.97) % 1.0, s, max(0.0, l * 0.82))
    return AccentShades(
        base=base.name(),
        hover=base.lighter(118).name(),
        pressed=base.darker(133).name(),
        disabled_bg=_mix(_PANEL_BG, base, 0.28),
        disabled_text=_mix(_PANEL_BG, base, 0.5),
        border=base.lighter(125).name(),
        bright=bright.name(),
        bright_hover=bright.lighter(115).name(),
        sel_bg=_mix(_PANEL_BG, base, 0.12),
        sel_border=QColor.fromHslF(h, s, min(0.8, max(0.42, l + 0.1))).name(),
        on_accent="#ffffff" if luminance < 0.55 else "#101010",
        deep=deep.name(),
        soft=f"rgba({base.red()}, {base.green()}, {base.blue()}, 40)",
    )


def render_qss(template: str, shades: AccentShades) -> str:
    """Replace ``@accent``, ``@accent-hover``, ``@bg``, ``@text`` … with colours."""
    values = {
        **palette.TOKENS,
        "accent": shades.base,
        "accent-hover": shades.hover,
        "accent-pressed": shades.pressed,
        "accent-disabled-bg": shades.disabled_bg,
        "accent-disabled-text": shades.disabled_text,
        "accent-border": shades.border,
        "accent-bright": shades.bright,
        "accent-bright-hover": shades.bright_hover,
        "accent-deep": shades.deep or shades.pressed,
        "accent-soft": shades.soft or shades.disabled_bg,
        "on-accent": shades.on_accent,
    }
    return _TOKEN_RE.sub(lambda m: values[m.group(1)], template)


_current = _DEFAULT_SHADES


def current() -> AccentShades:
    return _current


def set_current(accent: str) -> AccentShades:
    global _current
    _current = accent_shades(accent)
    return _current


def migrate_accent(settings: dict) -> bool:
    """Once, when coming from WareStore: its default red becomes Muezza's
    violet. A colour the user picked themselves is kept. True if changed."""
    if settings.get("muezza_theme"):
        return False
    settings["muezza_theme"] = True
    if parse_hex(settings.get("accent_color")) == LEGACY_DEFAULT_ACCENT:
        settings["accent_color"] = DEFAULT_ACCENT
    return True
