# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 muezza (https://muezza.at/)

"""The medal drop-down an account card opens from its medal pill.

A popup window (closes on a click outside or Esc) laid over the grid, so the
cards keep their fixed size. Every medal shows as its 64px icon at 36px with
its name on hover; medals whose icon isn't cached yet are listed by name.
"""

from __future__ import annotations

import ctypes
import sys

from PyQt5.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QRect, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPen, QPixmap
from PyQt5.QtWidgets import QApplication, QGridLayout, QLabel, QVBoxLayout, QWidget

from muezza.presentation.account_manager.ui.theme import accent, palette

_DWMWA_WINDOW_CORNER_PREFERENCE = 33
_DWMWCP_ROUNDSMALL = 3
_DWMWA_BORDER_COLOR = 34


def _colorref(hex_color: str) -> int:
    c = QColor(hex_color)
    return c.red() | (c.green() << 8) | (c.blue() << 16)


class MedalPopup(QWidget):
    closed = pyqtSignal()

    PER_ROW = 6
    ICON = 36

    def __init__(self, medals, *, title: str, parent=None) -> None:
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_DeleteOnClose)
        # Read by the app's popup filter: hidden from screen capture like menus.
        self.setProperty("capture_popup", True)
        self._rounded_by_dwm = False

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 12)
        root.setSpacing(8)

        head = QLabel(
            f"<span style='color:{palette.TEXT};font-weight:600'>Medals</span>"
            f"<span style='color:{palette.TEXT_MUTED}'> · {len(medals)} · {self._esc(title)}</span>"
        )
        head.setTextFormat(Qt.RichText)
        head.setStyleSheet("font-size: 11px; background: transparent;")
        root.addWidget(head)

        grid = QGridLayout()
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(6)
        names_only: list[str] = []
        col = row = 0
        for name, path in medals:
            pix = QPixmap(path) if path else QPixmap()
            if pix.isNull():
                names_only.append(name)
                continue
            cell = QLabel()
            cell.setObjectName("medal_cell")
            cell.setFixedSize(self.ICON + 8, self.ICON + 8)
            cell.setAlignment(Qt.AlignCenter)
            dpr = cell.devicePixelRatioF() or 1.0
            scaled = pix.scaled(
                round(self.ICON * dpr), round(self.ICON * dpr), Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
            scaled.setDevicePixelRatio(dpr)
            cell.setPixmap(scaled)
            cell.setToolTip(name)
            grid.addWidget(cell, row, col)
            col += 1
            if col == self.PER_ROW:
                col, row = 0, row + 1
        if grid.count():
            root.addLayout(grid)
        if names_only:
            text = QLabel(", ".join(self._esc(n) for n in names_only))
            text.setWordWrap(True)
            text.setMaximumWidth(self.PER_ROW * (self.ICON + 14))
            text.setStyleSheet(f"color: {palette.TEXT_DIM}; font-size: 11px; background: transparent;")
            root.addWidget(text)

        self.setStyleSheet(
            "QLabel#medal_cell { background: transparent; border-radius: 8px; }"
            f"QLabel#medal_cell:hover {{ background: {accent.current().soft}; }}"
        )
        self.adjustSize()

    @staticmethod
    def _esc(text: str) -> str:
        return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    def open_below(self, anchor: QWidget) -> None:
        """Show under ``anchor``, kept on the anchor's screen, and fade in."""
        self.adjustSize()
        pos = anchor.mapToGlobal(QPoint(0, anchor.height() + 6))
        screen = QApplication.screenAt(pos) or QApplication.primaryScreen()
        area: QRect = screen.availableGeometry()
        x = max(area.left() + 4, min(pos.x(), area.right() - self.width() - 4))
        y = pos.y()
        if y + self.height() > area.bottom() - 4:  # no room below: open above
            y = anchor.mapToGlobal(QPoint(0, 0)).y() - self.height() - 6
        self.move(x, y)
        self.setWindowOpacity(0.0)
        self.show()
        self._fade = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade.setDuration(140)
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade.setEasingCurve(QEasingCurve.OutCubic)
        self._fade.start()

    def showEvent(self, event):
        self._rounded_by_dwm = self._round_corners()
        super().showEvent(event)

    def _round_corners(self) -> bool:
        """Windows 11 rounds the popup and draws its border; else we draw one."""
        if sys.platform != "win32":
            return False
        try:
            hwnd = int(self.winId())
            dwm = ctypes.windll.dwmapi
            pref = ctypes.c_int(_DWMWCP_ROUNDSMALL)
            if dwm.DwmSetWindowAttribute(hwnd, _DWMWA_WINDOW_CORNER_PREFERENCE, ctypes.byref(pref), 4):
                return False
            border = ctypes.c_uint(_colorref(palette.BORDER_STRONG))
            dwm.DwmSetWindowAttribute(hwnd, _DWMWA_BORDER_COLOR, ctypes.byref(border), 4)
            return True
        except Exception:  # noqa: BLE001 - Windows 10 / no DWM: square corners
            return False

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(palette.SURFACE))
        # A hairline of accent along the top, like the main panels.
        line = QColor(accent.current().bright)
        line.setAlpha(140)
        painter.setPen(QPen(line, 1))
        painter.drawLine(8, 0, self.width() - 9, 0)
        if not self._rounded_by_dwm:
            painter.setPen(QPen(QColor(palette.BORDER_STRONG), 1))
            painter.drawRect(self.rect().adjusted(0, 0, -1, -1))
        painter.end()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.close()
            return
        super().keyPressEvent(event)

    def hideEvent(self, event):
        self.closed.emit()
        super().hideEvent(event)
