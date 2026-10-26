# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 muezza (https://muezza.at/)

"""The muezza logo mark and wordmark, painted (crisp at any display scale).

Both take their gradient from the current accent, so the header always
matches the colour the user picked."""

from __future__ import annotations

from PyQt5.QtCore import QPointF, QRectF, QSize, Qt
from PyQt5.QtGui import QColor, QFontMetricsF, QLinearGradient, QPainter, QPainterPath
from PyQt5.QtWidgets import QSizePolicy, QWidget

from muezza.presentation.account_manager.ui.fonts import display_font
from muezza.presentation.account_manager.ui.theme import accent, palette


class BrandMark(QWidget):
    """Rounded square with an accent gradient and a white lowercase "m"."""

    def __init__(self, size: int = 22, parent=None) -> None:
        super().__init__(parent)
        self._size = size
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def paintEvent(self, _event) -> None:
        shades = accent.current()
        s = float(self._size)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.TextAntialiasing)
        gradient = QLinearGradient(0, 0, s, s)
        gradient.setColorAt(0.0, QColor(shades.bright))
        gradient.setColorAt(0.55, QColor(shades.base))
        gradient.setColorAt(1.0, QColor(shades.deep or shades.pressed))
        box = QPainterPath()
        box.addRoundedRect(QRectF(0, 0, s, s), s * 0.27, s * 0.27)
        painter.fillPath(box, gradient)

        glyph = QPainterPath()
        glyph.addText(0, 0, display_font(max(8, round(s * 0.66))), "m")
        bounds = glyph.boundingRect()
        glyph.translate(
            (s - bounds.width()) / 2 - bounds.left(),
            (s - bounds.height()) / 2 - bounds.top() - s * 0.02,
        )
        painter.fillPath(glyph, QColor("#ffffff"))
        painter.end()


class Wordmark(QWidget):
    """"muezza" in the display font, light-to-accent gradient."""

    def __init__(self, text: str = "muezza", px: int = 17, parent=None) -> None:
        super().__init__(parent)
        self._text = text
        self._font = display_font(px)
        metrics = QFontMetricsF(self._font)
        self._w = int(metrics.horizontalAdvance(text)) + 2
        self._h = int(metrics.height())
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def sizeHint(self) -> QSize:
        return QSize(self._w, self._h)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def paintEvent(self, _event) -> None:
        shades = accent.current()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        metrics = QFontMetricsF(self._font)
        baseline = (self.height() - metrics.height()) / 2 + metrics.ascent()
        path.addText(QPointF(1, baseline), self._font, self._text)
        gradient = QLinearGradient(0, 0, self.width(), 0)
        gradient.setColorAt(0.0, QColor(palette.TEXT))
        gradient.setColorAt(1.0, QColor(shades.bright_hover))
        painter.fillPath(path, gradient)
        painter.end()
