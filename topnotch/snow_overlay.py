from __future__ import annotations

import ctypes
import math
import random
from typing import Optional

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QLinearGradient, QPainter, QPainterPath
from PySide6.QtWidgets import QWidget


class FullScreenSnowOverlay(QWidget):
    """Click-through full-screen snowfall overlay with extra snow drift at the bottom edge."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        screen = QGuiApplication.primaryScreen()
        if screen:
            self.setGeometry(screen.geometry())

        self._enabled = True
        # [x_norm, y_norm, radius, speed_y, sway_amp, phase, alpha]
        self._flakes: list[list[float]] = []
        self._init_flakes()

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._step)
        self._timer.start(35)

    def _init_flakes(self) -> None:
        self._flakes.clear()
        for _ in range(85):
            self._flakes.append([
                random.uniform(0.0, 1.0),
                random.uniform(0.0, 1.0),
                random.uniform(1.2, 3.2),
                random.uniform(0.0012, 0.0036),
                random.uniform(0.0004, 0.0014),
                random.uniform(0.0, math.tau),
                random.uniform(85, 220),
            ])

    def set_snow_enabled(self, enabled: bool) -> None:
        self._enabled = enabled
        if enabled:
            self._timer.start(35)
            self.show()
        else:
            self._timer.stop()
            self.hide()

    def _step(self) -> None:
        for f in self._flakes:
            f[1] += f[3]
            f[5] += 0.04
            f[0] += f[4] * math.sin(f[5])
            if f[1] > 1.02:
                f[1] = -0.02
                f[0] = random.uniform(0.0, 1.0)
            if f[0] < 0.0:
                f[0] = 1.0
            elif f[0] > 1.0:
                f[0] = 0.0
        self.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        try:
            hwnd = int(self.winId())
            user32 = ctypes.windll.user32
            GWL_EXSTYLE = -20
            WS_EX_TRANSPARENT = 0x00000020
            WS_EX_LAYERED = 0x00080000
            WS_EX_NOACTIVATE = 0x08000000
            ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex | WS_EX_TRANSPARENT | WS_EX_LAYERED | WS_EX_NOACTIVATE)
            user32.ShowWindow(hwnd, 4)
            user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0002 | 0x0001 | 0x0010 | 0x0040)
        except Exception:
            pass

    def paintEvent(self, event) -> None:
        if not self._enabled:
            return
        w = self.width()
        h = self.height()
        if w <= 0 or h <= 0:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)

        # Soft winter frost mist along the very bottom of the screen
        mist = QLinearGradient(0, h - 55, 0, h)
        mist.setColorAt(0.0, QColor(220, 238, 255, 0))
        mist.setColorAt(1.0, QColor(225, 240, 255, 36))
        painter.setBrush(mist)
        painter.drawRect(0, h - 55, w, 55)

        # Gentle snow drift wave right at the bottom edge
        drift = QPainterPath()
        drift.moveTo(0, h)
        drift.lineTo(0, h - 4)
        steps = 24
        for i in range(steps + 1):
            px = (w / steps) * i
            wave = 2.5 + 2.2 * math.sin(i * 0.9)
            drift.lineTo(px, h - wave)
        drift.lineTo(w, h)
        drift.closeSubpath()
        painter.setBrush(QColor(240, 248, 255, 135))
        painter.drawPath(drift)

        # Falling snowflakes across full screen (slightly brighter near bottom)
        for x_n, y_n, r, _sy, _sa, _ph, alpha in self._flakes:
            boost = 1.2 if y_n > 0.78 else 1.0
            a = min(245, int(alpha * boost))
            painter.setBrush(QColor(245, 250, 255, a))
            sz = max(2, int(r * 1.7))
            painter.drawEllipse(int(x_n * w), int(y_n * h), sz, sz)

        painter.end()
