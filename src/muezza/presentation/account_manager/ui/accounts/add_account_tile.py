# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 muezza (https://muezza.at/)

"""The "+" tile at the end of the account grid: add an account through Steam."""

from __future__ import annotations

from PyQt5.QtCore import QEasingCurve, QRectF, Qt, QVariantAnimation, pyqtSignal
from PyQt5.QtGui import QColor, QConicalGradient, QFont, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import QWidget

from muezza.presentation.account_manager.ui.theme import accent, palette


class AddAccountTile(QWidget):
    clicked = pyqtSignal()

    RADIUS = 10.0

    def __init__(self, width: int, height: int, parent=None) -> None:
        super().__init__(parent)
        self.setFixedSize(width, height)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.setToolTip("Add an account by signing in to Steam")
        self._hover = 0.0
        self._waiting = False
        self._angle = 0.0
        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(160)
        self._hover_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._hover_anim.valueChanged.connect(self._on_hover_value)
        self._spin = QVariantAnimation(self)
        self._spin.setStartValue(0.0)
        self._spin.setEndValue(360.0)
        self._spin.setDuration(1100)
        self._spin.setLoopCount(-1)
        self._spin.valueChanged.connect(self._on_spin_value)

    @property
    def waiting(self) -> bool:
        return self._waiting

    def set_waiting(self, waiting: bool) -> None:
        self._waiting = waiting
        self.setToolTip(
            "Waiting for your Steam sign-in — click to cancel" if waiting
            else "Add an account by signing in to Steam"
        )
        if waiting:
            self._spin.start()
        else:
            self._spin.stop()
        self.update()

    def _on_hover_value(self, value) -> None:
        self._hover = float(value)
        self.update()

    def _on_spin_value(self, value) -> None:
        self._angle = float(value)
        self.update()

    def _animate_hover(self, target: float) -> None:
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover)
        self._hover_anim.setEndValue(target)
        self._hover_anim.start()

    def enterEvent(self, _event):
        self._animate_hover(1.0)

    def leaveEvent(self, _event):
        self._animate_hover(0.0)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(event.pos()):
            self.clicked.emit()

    def paintEvent(self, _event):
        shades = accent.current()
        t = self._hover
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(1.5, 1.5, self.width() - 3, self.height() - 3)
        path = QPainterPath()
        path.addRoundedRect(rect, self.RADIUS, self.RADIUS)

        wash = QColor(shades.base)
        wash.setAlpha(int(10 + 26 * t))
        painter.fillPath(path, wash)
        edge = QColor(palette.BORDER_STRONG) if t < 0.5 and not self._waiting else QColor(shades.bright)
        edge.setAlpha(255 if self._waiting else int(170 + 85 * t))
        pen = QPen(edge, 1.3, Qt.DashLine)
        pen.setDashPattern([4, 3])
        painter.setPen(pen)
        painter.drawPath(path)

        cx, cy = self.width() / 2.0, self.height() / 2.0 - 12
        radius = 22.0
        if self._waiting:
            ring = QRectF(cx - radius, cy - radius, radius * 2, radius * 2)
            painter.setPen(QPen(QColor(255, 255, 255, 25), 2.4))
            painter.drawEllipse(ring)
            bright = QColor(shades.bright)
            faded = QColor(bright)
            faded.setAlpha(0)
            gradient = QConicalGradient(ring.center(), -self._angle)
            gradient.setColorAt(0.0, bright)
            gradient.setColorAt(0.3, faded)
            gradient.setColorAt(1.0, faded)
            arc = QPen(gradient, 2.4)
            arc.setCapStyle(Qt.RoundCap)
            painter.setPen(arc)
            painter.drawArc(ring, int(-self._angle * 16), 110 * 16)
        else:
            disc = QColor(shades.base)
            disc.setAlpha(int(40 + 60 * t))
            painter.setPen(Qt.NoPen)
            painter.setBrush(disc)
            painter.drawEllipse(QRectF(cx - radius, cy - radius, radius * 2, radius * 2))
            plus = QColor(shades.bright_hover if t > 0.5 else shades.bright)
            painter.setPen(QPen(plus, 2.6, Qt.SolidLine, Qt.RoundCap))
            painter.drawLine(int(cx - 9), int(cy), int(cx + 9), int(cy))
            painter.drawLine(int(cx), int(cy - 9), int(cx), int(cy + 9))

        painter.setPen(QColor(palette.TEXT if t > 0.5 or self._waiting else palette.TEXT_SECONDARY))
        painter.setFont(QFont("Segoe UI", 9, QFont.Bold))
        title = "Waiting for sign-in…" if self._waiting else "Add account"
        painter.drawText(QRectF(8, cy + radius + 10, self.width() - 16, 18), Qt.AlignCenter, title)
        painter.setPen(QColor(palette.TEXT_MUTED))
        painter.setFont(QFont("Segoe UI", 8))
        sub = "click to cancel" if self._waiting else "sign in through Steam"
        painter.drawText(QRectF(8, cy + radius + 28, self.width() - 16, 16), Qt.AlignCenter, sub)
        painter.end()
