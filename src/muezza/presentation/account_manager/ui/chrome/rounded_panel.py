# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 bet3rd
# Copyright (C) 2026 muezza (https://muezza.at/)

from PyQt5.QtCore import QPointF, QRectF
from PyQt5.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PyQt5.QtWidgets import QWidget

from muezza.presentation.account_manager.ui.theme import accent, palette


class RoundedPanel(QWidget):
    """The window's surfaces: deep violet-black with a faint glow of the
    accent from the top, a hairline accent edge, and a soft border."""

    RADIUS = 14.0
    BG = QColor(palette.BG)
    BG_TOP = QColor(palette.BG_TOP)
    BORDER = QColor(palette.BORDER)

    def paintEvent(self, _event):
        w, h = float(self.width()), float(self.height())
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(0.5, 0.5, w - 1, h - 1)
        path = QPainterPath()
        path.addRoundedRect(rect, self.RADIUS, self.RADIUS)

        base = QLinearGradient(0, 0, 0, h)
        base.setColorAt(0.0, self.BG_TOP)
        base.setColorAt(min(1.0, 140.0 / max(h, 1.0)), self.BG)
        base.setColorAt(1.0, self.BG)
        painter.fillPath(path, QBrush(base))

        shades = accent.current()
        glow_color = QColor(shades.base)
        glow = QRadialGradient(QPointF(w * 0.5, -h * 0.05), max(w, 1.0) * 0.75)
        glow_color.setAlpha(34)
        glow.setColorAt(0.0, glow_color)
        glow_color.setAlpha(0)
        glow.setColorAt(1.0, glow_color)
        painter.fillPath(path, QBrush(glow))

        painter.setPen(QPen(self.BORDER, 1.0))
        painter.drawPath(path)

        # Hairline of accent along the top edge, fading out to both sides.
        edge = QLinearGradient(0, 0, w, 0)
        line = QColor(shades.bright)
        line.setAlpha(0)
        edge.setColorAt(0.0, line)
        line.setAlpha(150)
        edge.setColorAt(0.5, line)
        line.setAlpha(0)
        edge.setColorAt(1.0, line)
        painter.setPen(QPen(QBrush(edge), 1.0))
        painter.drawLine(QPointF(self.RADIUS, 0.5), QPointF(w - self.RADIUS, 0.5))
        painter.end()
