# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 bet3rd
# Copyright (C) 2026 muezza (https://muezza.at/)

"""Muezza's surface palette: every colour the UI paints that isn't the accent.

Deep violet-black surfaces with lilac-tinted greys, after muezza.at. The QSS
files reference these as ``@bg``-style tokens (see ``render_qss``); painted
widgets import the constants directly, so a tweak here restyles both.
"""

BG = "#0c0a13"             # panel body
BG_TOP = "#14101f"         # top of the panel gradient (header)
SURFACE = "#16121f"        # inputs, cards, menus, tooltips
SURFACE_ALT = "#120f1a"    # read-only panes (log, bulk text)
SURFACE_HOVER = "#1d1829"
SURFACE_PRESSED = "#110d19"
BORDER = "#262035"
BORDER_STRONG = "#3a3150"
SEPARATOR = "#1e1929"
SCROLL_HANDLE = "#2e2740"
SCROLL_HANDLE_HOVER = "#463b61"

TEXT = "#ece9f6"
TEXT_SECONDARY = "#c9c3dc"
TEXT_DIM = "#a59fbb"
TEXT_MUTED = "#6b6580"
TEXT_FAINT = "#4a4560"

DANGER = "#fb7185"
DANGER_STRONG = "#e11d48"
WARNING = "#f5b454"
SUCCESS = "#5bd69a"
INFO = "#7aa2ff"

TOKENS: dict[str, str] = {
    "bg": BG,
    "bg-top": BG_TOP,
    "surface": SURFACE,
    "surface-alt": SURFACE_ALT,
    "surface-hover": SURFACE_HOVER,
    "surface-pressed": SURFACE_PRESSED,
    "border": BORDER,
    "border-strong": BORDER_STRONG,
    "separator": SEPARATOR,
    "scroll-handle": SCROLL_HANDLE,
    "scroll-handle-hover": SCROLL_HANDLE_HOVER,
    "text": TEXT,
    "text-secondary": TEXT_SECONDARY,
    "text-dim": TEXT_DIM,
    "text-muted": TEXT_MUTED,
    "text-faint": TEXT_FAINT,
    "danger": DANGER,
    "danger-strong": DANGER_STRONG,
    "warning": WARNING,
    "success": SUCCESS,
}
