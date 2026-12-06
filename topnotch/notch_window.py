from __future__ import annotations

import ctypes
import math
import os
import random
from pathlib import Path
from typing import Optional

from PySide6.QtCore import (
    QEasingCurve,
    QFileInfo,
    QMimeData,
    QPoint,
    QPropertyAnimation,
    QRect,
    QSize,
    Qt,
    QTimer,
    QUrl,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QDrag,
    QDragEnterEvent,
    QDropEvent,
    QGuiApplication,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPixmap,
    QPolygonF,
)
from PySide6.QtWidgets import (
    QApplication,
    QFileIconProvider,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSlider,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .clipboard_manager import ClipboardEntry, ClipboardManager
from .controls_panel import ControlsPanel
from .file_shelf import FileShelfManager, ShelfItem
from .media_controller import MediaController, MediaInfo
from .volume_control import WindowsVolumeControl
from .widgets_panel import WidgetsPanel


def make_media_icon(kind: str, color: str = "#FFFFFF") -> QIcon:
    """Draws crisp monochrome vector media icons (avoids chunky Windows emoji glyphs)."""
    from PySide6.QtCore import QPointF

    size = 32
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QColor(color))
    p.setPen(Qt.PenStyle.NoPen)

    if kind == "play":
        tri = QPolygonF([QPointF(10, 7), QPointF(24, 16), QPointF(10, 25)])
        p.drawPolygon(tri)
    elif kind == "pause":
        p.drawRoundedRect(9, 7, 5, 18, 1.5, 1.5)
        p.drawRoundedRect(18, 7, 5, 18, 1.5, 1.5)
    elif kind == "prev":
        p.drawRoundedRect(7, 8, 3, 16, 1.0, 1.0)
        tri = QPolygonF([QPointF(24, 8), QPointF(11, 16), QPointF(24, 24)])
        p.drawPolygon(tri)
    elif kind == "next":
        tri = QPolygonF([QPointF(8, 8), QPointF(21, 16), QPointF(8, 24)])
        p.drawPolygon(tri)
        p.drawRoundedRect(22, 8, 3, 16, 1.0, 1.0)
    elif kind == "vol_down":
        # Speaker + minus
        body = QPolygonF([QPointF(6, 12), QPointF(10, 12), QPointF(15, 7), QPointF(15, 25), QPointF(10, 20), QPointF(6, 20)])
        p.drawPolygon(body)
        p.drawRoundedRect(18, 15, 8, 2.5, 1.0, 1.0)
    elif kind == "vol_up":
        # Speaker + plus
        body = QPolygonF([QPointF(6, 12), QPointF(10, 12), QPointF(15, 7), QPointF(15, 25), QPointF(10, 20), QPointF(6, 20)])
        p.drawPolygon(body)
        p.drawRoundedRect(18, 15, 8, 2.5, 1.0, 1.0)
        p.drawRoundedRect(20.75, 12.25, 2.5, 8, 1.0, 1.0)
    elif kind == "vol_waves":
        # Speaker + sound wave arcs (unmuted)
        from PySide6.QtGui import QPen
        body = QPolygonF([QPointF(5, 12), QPointF(9, 12), QPointF(14, 7), QPointF(14, 25), QPointF(9, 20), QPointF(5, 20)])
        p.drawPolygon(body)
        pen = QPen(QColor(color), 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(14, 11, 6, 10, -55 * 16, 110 * 16)
        p.drawArc(16, 8, 9, 16, -55 * 16, 110 * 16)
        p.drawArc(18, 5, 11, 22, -55 * 16, 110 * 16)
    elif kind == "vol_mute":
        # Speaker + X
        from PySide6.QtGui import QPen
        body = QPolygonF([QPointF(6, 12), QPointF(10, 12), QPointF(15, 7), QPointF(15, 25), QPointF(10, 20), QPointF(6, 20)])
        p.drawPolygon(body)
        pen = QPen(QColor(color), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawLine(19, 12, 25, 20)
        p.drawLine(25, 12, 19, 20)

    p.end()
    return QIcon(pix)


def rounded_pixmap(pixmap: QPixmap, size: int, radius: int) -> QPixmap:
    scaled = pixmap.scaled(
        size,
        size,
        Qt.AspectRatioMode.KeepAspectRatioByExpanding,
        Qt.TransformationMode.SmoothTransformation,
    )
    out = QPixmap(size, size)
    out.fill(Qt.GlobalColor.transparent)
    painter = QPainter(out)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    path = QPainterPath()
    path.addRoundedRect(0, 0, size, size, radius, radius)
    painter.setClipPath(path)
    x = (size - scaled.width()) // 2
    y = (size - scaled.height()) // 2
    painter.drawPixmap(x, y, scaled)
    painter.end()
    return out


THEMES = {
    "spider": {
        "label": "Red",
        "accent": "#B91C1C",
        "shell_bg": "rgba(11, 13, 19, 0.58)",
        "border_side": "rgba(185, 28, 28, 0.55)",
        "border_bottom": "rgba(220, 38, 38, 0.60)",
        "sheen_mid": (185, 28, 28, 14),
        "glow": (185, 28, 28, 28),
        "app_label": "#1DB954",
    },
}


class SnowNotchShell(QFrame):
    """Notch container with falling snow particles, frosty rim, and snow-cap drift."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._snow_enabled = True
        self._sheen_mid = THEMES["spider"]["sheen_mid"]
        self._glow = THEMES["spider"]["glow"]
        self._flakes: list[list[float]] = []  # [x_norm, y_norm, radius, speed, drift, alpha]
        self._init_flakes()
        self._snow_timer = QTimer(self)
        self._snow_timer.timeout.connect(self._tick_snow)
        self._snow_timer.start(35)

    def set_theme_colors(self, sheen_mid: tuple, glow: tuple) -> None:
        self._sheen_mid = sheen_mid
        self._glow = glow
        self.update()

    def _init_flakes(self) -> None:
        self._flakes.clear()
        for _ in range(34):
            self._flakes.append([
                random.uniform(0.0, 1.0),
                random.uniform(0.0, 1.0),
                random.uniform(1.0, 2.6),
                random.uniform(0.006, 0.016),
                random.uniform(-0.0025, 0.0025),
                random.uniform(90, 235),
            ])

    def set_snow_enabled(self, enabled: bool) -> None:
        self._snow_enabled = enabled
        if enabled:
            self._snow_timer.start(35)
        else:
            self._snow_timer.stop()
        self.update()

    def _tick_snow(self) -> None:
        for f in self._flakes:
            f[1] += f[3]
            f[0] += f[4] + 0.0012 * math.sin(f[1] * 12.0)
            if f[1] > 1.04:
                f[1] = -0.04
                f[0] = random.uniform(0.0, 1.0)
            if f[0] < 0.0:
                f[0] = 1.0
            elif f[0] > 1.0:
                f[0] = 0.0
        self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if not self._snow_enabled:
            return

        w = self.width()
        h = self.height()
        if w <= 0 or h <= 0:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Clip to the notch's rounded bottom silhouette
        clip = QPainterPath()
        clip.moveTo(1, 0)
        clip.lineTo(w - 1, 0)
        clip.lineTo(w - 1, h - 20)
        clip.quadTo(w - 1, h - 1, w - 20, h - 1)
        clip.lineTo(20, h - 1)
        clip.quadTo(1, h - 1, 1, h - 20)
        clip.closeSubpath()
        painter.setClipPath(clip)

        # Clean dark frosted glass sheen + subtle theme edge glow
        painter.setPen(Qt.PenStyle.NoPen)
        sheen = QLinearGradient(0, 0, 0, h)
        sheen.setColorAt(0.0, QColor(255, 255, 255, 24))
        sheen.setColorAt(0.4, QColor(*self._sheen_mid))
        sheen.setColorAt(1.0, QColor(10, 12, 18, 10))
        painter.setBrush(sheen)
        painter.drawRect(0, 0, w, h)

        painter.setBrush(QColor(*self._glow))
        painter.drawEllipse(-18, h - 38, 64, 48)
        painter.drawEllipse(w - 46, h - 38, 64, 48)

        # Soft snow drift cap along the bottom rim
        drift = QPainterPath()
        drift.moveTo(0, h)
        drift.lineTo(0, h - 4)
        steps = 8
        for i in range(steps + 1):
            px = (w / steps) * i
            wave = 2.0 + 1.8 * math.sin(i * 1.4)
            drift.lineTo(px, h - wave)
        drift.lineTo(w, h)
        drift.closeSubpath()
        painter.setBrush(QColor(240, 247, 255, 190))
        painter.drawPath(drift)

        # Falling snowflakes
        for x_n, y_n, r, _spd, _dr, alpha in self._flakes:
            painter.setBrush(QColor(245, 250, 255, int(alpha)))
            painter.drawEllipse(int(x_n * w), int(y_n * h), max(2, int(r * 1.6)), max(2, int(r * 1.6)))

        painter.end()


class AudioBeatsWidget(QWidget):
    """Animated Dynamic Island-style equalizer bars shown when music is playing."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedSize(22, 16)
        self._active = False
        self._color = QColor("#B91C1C")
        self._phase = 0.0
        self._heights = [0.35, 0.75, 0.50, 0.85]
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._step)

    def set_color(self, hex_color: str) -> None:
        self._color = QColor(hex_color)
        self.update()

    def set_active(self, active: bool) -> None:
        if self._active == active:
            return
        self._active = active
        if active:
            self._timer.start(75)
            self.setVisible(True)
        else:
            self._timer.stop()
            self.setVisible(False)
        self.update()

    def _step(self) -> None:
        self._phase += 0.45
        for i in range(4):
            wave = 0.45 + 0.40 * math.sin(self._phase + i * 1.35)
            jitter = random.uniform(-0.12, 0.15)
            self._heights[i] = max(0.22, min(1.0, wave + jitter))
        self.update()

    def paintEvent(self, event) -> None:
        if not self._active:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bar_w = 3
        gap = 2.5
        total_w = 4 * bar_w + 3 * gap
        start_x = (self.width() - total_w) / 2.0
        max_h = self.height() - 2
        color = self._color

        for i, ratio in enumerate(self._heights):
            h = max(3.0, max_h * ratio)
            x = start_x + i * (bar_w + gap)
            y = (self.height() - h) / 2.0
            painter.setBrush(color)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(int(round(x)), int(round(y)), bar_w, int(round(h)), 1.5, 1.5)
        painter.end()


class DraggableShelfRow(QFrame):
    """A single file row in the File Shelf that supports dragging out to other apps."""

    def __init__(
        self,
        item: ShelfItem,
        index: int,
        icon_provider: QFileIconProvider,
        on_remove,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._item = item
        self._drag_start_pos: Optional[QPoint] = None
        self.setObjectName("ShelfRow")
        self.setStyleSheet(
            """
            QFrame#ShelfRow {
                background-color: rgba(255, 255, 255, 0.08);
                border: 1px solid rgba(255, 255, 255, 0.16);
                border-radius: 10px;
            }
            QFrame#ShelfRow:hover {
                background-color: rgba(255, 255, 255, 0.14);
                border: 1px solid rgba(255, 255, 255, 0.28);
            }
            """
        )
        self.setCursor(Qt.CursorShape.OpenHandCursor)

        row = QHBoxLayout(self)
        row.setContentsMargins(8, 6, 8, 6)
        row.setSpacing(8)

        icon_lbl = QLabel()
        icon = icon_provider.icon(QFileInfo(item.path))
        icon_lbl.setPixmap(icon.pixmap(QSize(20, 20)))
        icon_lbl.setStyleSheet("border: none; background: transparent;")
        row.addWidget(icon_lbl)

        text_col = QVBoxLayout()
        text_col.setSpacing(0)
        name_lbl = QLabel(item.name)
        name_lbl.setStyleSheet("color: #FFFFFF; font-size: 12px; font-weight: 600; border: none;")
        meta_lbl = QLabel(f"{item.formatted_size()} · Drag out or click Open")
        meta_lbl.setStyleSheet("color: #8E8E9A; font-size: 10px; border: none;")
        text_col.addWidget(name_lbl)
        text_col.addWidget(meta_lbl)
        row.addLayout(text_col, 1)

        open_btn = QPushButton("Open")
        open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        open_btn.setStyleSheet(
            """
            QPushButton {
                background-color: rgba(59, 130, 246, 0.20);
                color: #93C5FD;
                border: none;
                border-radius: 6px;
                padding: 4px 8px;
                font-size: 11px;
                font-weight: 600;
            }
            QPushButton:hover { background-color: rgba(59, 130, 246, 0.35); }
            """
        )
        open_btn.clicked.connect(lambda: os.startfile(item.path) if Path(item.path).exists() else None)
        row.addWidget(open_btn)

        del_btn = QPushButton("×")
        del_btn.setFixedSize(22, 22)
        del_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        del_btn.setStyleSheet(
            """
            QPushButton {
                background-color: rgba(255, 255, 255, 0.06);
                color: #9A9AA6;
                border: none;
                border-radius: 11px;
                font-size: 13px;
                font-weight: 700;
            }
            QPushButton:hover { background-color: rgba(239, 68, 68, 0.30); color: #FCA5A5; }
            """
        )
        del_btn.clicked.connect(lambda: on_remove(index))
        row.addWidget(del_btn)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_start_pos = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if not (event.buttons() & Qt.MouseButton.LeftButton) or self._drag_start_pos is None:
            return
        if (event.position().toPoint() - self._drag_start_pos).manhattanLength() < QApplication.startDragDistance():
            return
        if not Path(self._item.path).exists():
            return
        drag = QDrag(self)
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(self._item.path)])
        drag.setMimeData(mime)
        drag.exec(Qt.DropAction.CopyAction | Qt.DropAction.MoveAction)


class NotchWindow(QWidget):
    """Dynamic Island / Notch overlay anchored at the top-center of the primary screen."""

    snow_toggled = Signal(bool)

    COLLAPSED_W = 240
    COLLAPSED_H = 34
    EXPANDED_W = 560
    EXPANDED_H = 232

    def __init__(self) -> None:
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAcceptDrops(True)

        self._expanded = False
        self._pinned = False
        self._is_muted = False
        self._theme_name = "spider"
        self._idle_avatar_pixmap = self._load_idle_avatar()
        self._active_timer_text = ""
        self._current_media = MediaInfo()
        self._icon_provider = QFileIconProvider()

        # Core managers
        self.media_controller = MediaController(self)
        self.clipboard_manager = ClipboardManager(self)
        self.file_shelf = FileShelfManager(self)
        self.volume_control = WindowsVolumeControl()

        # Sync Windows volume when expanded
        self._vol_sync_timer = QTimer(self)
        self._vol_sync_timer.timeout.connect(self._sync_volume_ui)
        self._vol_sync_timer.start(500)

        # Hover intent timers
        self._expand_timer = QTimer(self)
        self._expand_timer.setSingleShot(True)
        self._expand_timer.timeout.connect(self.expand)

        self._collapse_timer = QTimer(self)
        self._collapse_timer.setSingleShot(True)
        self._collapse_timer.timeout.connect(self._try_collapse)

        # Animation (smooth Dynamic Island liquid morph)
        self._anim = QPropertyAnimation(self, b"geometry", self)
        self._anim.setDuration(420)
        self._expand_curve = QEasingCurve(QEasingCurve.Type.OutQuart)
        self._collapse_curve = QEasingCurve(QEasingCurve.Type.OutQuart)
        self._anim.setEasingCurve(self._expand_curve)

        self._fade_delay_timer = QTimer(self)
        self._fade_delay_timer.setSingleShot(True)
        self._fade_delay_timer.timeout.connect(self._fade_in_expanded)

        self._build_ui()
        self._connect_signals()

        # Initial geometry at top-center
        self.setGeometry(self._target_rect(expanded=False))

    def _target_rect(self, expanded: bool) -> QRect:
        screen = QGuiApplication.primaryScreen()
        geo = screen.geometry() if screen else QRect(0, 0, 1920, 1080)
        w = self.EXPANDED_W if expanded else self.COLLAPSED_W
        h = self.EXPANDED_H if expanded else self.COLLAPSED_H
        x = geo.x() + (geo.width() - w) // 2
        y = geo.y()
        return QRect(x, y, w, h)

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.shell = SnowNotchShell(self)
        self.shell.setObjectName("NotchShell")
        self.shell.setStyleSheet(
            """
            QFrame#NotchShell {
                background-color: rgba(11, 13, 19, 0.58);
                border-left: 1px solid rgba(185, 28, 28, 0.55);
                border-right: 1px solid rgba(185, 28, 28, 0.55);
                border-bottom: 1px solid rgba(220, 38, 38, 0.60);
                border-top: none;
                border-bottom-left-radius: 20px;
                border-bottom-right-radius: 20px;
            }
            """
        )
        outer.addWidget(self.shell)

        # --- COLLAPSED BAR ---
        self.collapsed_bar = QWidget(self.shell)
        self.collapsed_bar.setFixedHeight(26)
        c_layout = QHBoxLayout(self.collapsed_bar)
        c_layout.setContentsMargins(4, 0, 4, 0)
        c_layout.setSpacing(8)

        self.mini_art = QLabel()
        self.mini_art.setFixedSize(18, 18)
        self.mini_art.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._set_idle_mini_art()
        c_layout.addWidget(self.mini_art)

        self.mini_status = QLabel("UD")
        self.mini_status.setStyleSheet("color: #E4E4EA; font-size: 11px; font-weight: 600;")
        c_layout.addWidget(self.mini_status, 1)

        self.mini_badge = QLabel("")
        self.mini_badge.setStyleSheet("color: #22C55E; font-size: 11px; font-weight: 700;")
        c_layout.addWidget(self.mini_badge)

        self.mini_beats = AudioBeatsWidget()
        self.mini_beats.setVisible(False)
        c_layout.addWidget(self.mini_beats)

        self._col_opacity = QGraphicsOpacityEffect(self.collapsed_bar)
        self._col_opacity.setOpacity(1.0)
        self.collapsed_bar.setGraphicsEffect(self._col_opacity)
        self._col_opacity_anim = QPropertyAnimation(self._col_opacity, b"opacity", self)
        self._col_opacity_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        # --- EXPANDED CONTENT ---
        self.expanded_container = QWidget(self.shell)
        self.expanded_container.setFixedSize(self.EXPANDED_W - 24, self.EXPANDED_H - 14)
        self.expanded_container.setVisible(False)
        self._exp_opacity = QGraphicsOpacityEffect(self.expanded_container)
        self._exp_opacity.setOpacity(0.0)
        self.expanded_container.setGraphicsEffect(self._exp_opacity)
        self._opacity_anim = QPropertyAnimation(self._exp_opacity, b"opacity", self)
        self._opacity_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        exp_layout = QVBoxLayout(self.expanded_container)
        exp_layout.setContentsMargins(0, 2, 0, 0)
        exp_layout.setSpacing(8)

        # Top navigation tabs + pin/hide controls
        nav = QHBoxLayout()
        nav.setSpacing(6)

        self._tab_buttons: list[QPushButton] = []
        for idx, label in enumerate(("Music", "Controls", "Clipboard", "Shelf", "Widgets")):
            btn = QPushButton(label)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, i=idx: self.switch_tab(i))
            self._tab_buttons.append(btn)
            nav.addWidget(btn)

        nav.addStretch()

        self.snow_btn = QPushButton("❄ Snow")
        self.snow_btn.setCheckable(True)
        self.snow_btn.setChecked(True)
        self.snow_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.snow_btn.clicked.connect(self._toggle_snow)
        self._update_snow_btn_style()
        nav.addWidget(self.snow_btn)

        self.pin_btn = QPushButton("Pin")
        self.pin_btn.setCheckable(True)
        self.pin_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pin_btn.clicked.connect(self._toggle_pin)
        nav.addWidget(self.pin_btn)

        self.hide_btn = QPushButton("—")
        self.hide_btn.setFixedWidth(28)
        self.hide_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.hide_btn.setToolTip("Collapse notch")
        self.hide_btn.clicked.connect(self._force_collapse)
        self.hide_btn.setStyleSheet(
            """
            QPushButton {
                background-color: rgba(255, 255, 255, 0.07);
                color: #9A9AA6;
                border: none;
                border-radius: 8px;
                padding: 4px;
                font-size: 11px;
                font-weight: 700;
            }
            QPushButton:hover { background-color: rgba(255, 255, 255, 0.16); color: #FFFFFF; }
            """
        )
        nav.addWidget(self.hide_btn)

        exp_layout.addLayout(nav)

        # Stacked views
        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_music_tab())
        self.controls_panel = ControlsPanel(self.volume_control)
        self.stack.addWidget(self.controls_panel)
        self.stack.addWidget(self._build_clipboard_tab())
        self.stack.addWidget(self._build_shelf_tab())
        self.widgets_panel = WidgetsPanel()
        self.stack.addWidget(self.widgets_panel)

        exp_layout.addWidget(self.stack, 1)

        self._update_tab_styles(0)
        self._update_pin_style()
        self._apply_theme(self._theme_name)

    def _build_music_tab(self) -> QWidget:
        w = QWidget()
        layout = QHBoxLayout(w)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(14)

        self.album_art = QLabel("♪")
        self.album_art.setFixedSize(92, 92)
        self.album_art.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.album_art.setStyleSheet(
            """
            background-color: rgba(255, 255, 255, 0.08);
            border: 1px solid rgba(255, 255, 255, 0.18);
            border-radius: 16px;
            color: #9CA3AF;
            font-size: 32px;
            """
        )
        layout.addWidget(self.album_art)

        right = QVBoxLayout()
        right.setSpacing(4)
        right.addStretch()

        self.track_app = QLabel("SPOTIFY")
        self.track_app.setStyleSheet("color: #1DB954; font-size: 10px; font-weight: 700; letter-spacing: 0.8px;")
        right.addWidget(self.track_app)

        self.track_title = QLabel("Nothing Playing")
        self.track_title.setStyleSheet("color: #FFFFFF; font-size: 16px; font-weight: 700;")
        self.track_title.setWordWrap(False)
        right.addWidget(self.track_title)

        self.track_artist = QLabel("Play music or video on Windows to control it here")
        self.track_artist.setStyleSheet("color: #9A9AA6; font-size: 12px;")
        right.addWidget(self.track_artist)

        controls = QHBoxLayout()
        controls.setSpacing(8)
        controls.setContentsMargins(0, 6, 0, 0)

        btn_style = """
            QPushButton {
                background-color: rgba(255, 255, 255, 0.08);
                color: #FFFFFF;
                border: none;
                border-radius: 16px;
                font-size: 13px;
                font-weight: 700;
            }
            QPushButton:hover { background-color: rgba(255, 255, 255, 0.18); }
        """
        self.prev_btn = QPushButton()
        self.prev_btn.setIcon(make_media_icon("prev", "#FFFFFF"))
        self.prev_btn.setIconSize(QSize(16, 16))
        self.prev_btn.setFixedSize(36, 32)
        self.prev_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.prev_btn.setStyleSheet(btn_style)
        self.prev_btn.clicked.connect(self.media_controller.previous_track)

        self.play_btn = QPushButton()
        self.play_btn.setIcon(make_media_icon("play", "#0B0B0E"))
        self.play_btn.setIconSize(QSize(18, 18))
        self.play_btn.setFixedSize(46, 32)
        self.play_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.play_btn.setStyleSheet(
            """
            QPushButton {
                background-color: #FFFFFF;
                color: #0B0B0E;
                border: none;
                border-radius: 16px;
            }
            QPushButton:hover { background-color: #E5E7EB; }
            """
        )
        self.play_btn.clicked.connect(self.media_controller.toggle_play_pause)

        self.next_btn = QPushButton()
        self.next_btn.setIcon(make_media_icon("next", "#FFFFFF"))
        self.next_btn.setIconSize(QSize(16, 16))
        self.next_btn.setFixedSize(36, 32)
        self.next_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.next_btn.setStyleSheet(btn_style)
        self.next_btn.clicked.connect(self.media_controller.next_track)

        controls.addWidget(self.prev_btn)
        controls.addWidget(self.play_btn)
        controls.addWidget(self.next_btn)
        controls.addStretch()

        right.addLayout(controls)
        right.addStretch()
        layout.addLayout(right, 1)

        # Right-side glass Volume & Beats card
        vol_card = QFrame()
        vol_card.setObjectName("VolCard")
        vol_card.setFixedWidth(156)
        vol_card.setStyleSheet(
            """
            QFrame#VolCard {
                background-color: rgba(255, 255, 255, 0.07);
                border: 1px solid rgba(255, 255, 255, 0.15);
                border-radius: 14px;
            }
            """
        )
        v_layout = QVBoxLayout(vol_card)
        v_layout.setContentsMargins(12, 10, 12, 10)
        v_layout.setSpacing(10)

        v_header = QHBoxLayout()
        v_lbl = QLabel("VOLUME")
        v_lbl.setStyleSheet("color: #9A9AA6; font-size: 10px; font-weight: 700; letter-spacing: 0.7px; border: none;")
        self.vol_pct_lbl = QLabel("100%")
        self.vol_pct_lbl.setStyleSheet("color: #E4E4EA; font-size: 11px; font-weight: 700; border: none;")
        self.expanded_beats = AudioBeatsWidget()
        self.expanded_beats.setVisible(False)
        v_header.addWidget(v_lbl)
        v_header.addSpacing(4)
        v_header.addWidget(self.vol_pct_lbl)
        v_header.addStretch()
        v_header.addWidget(self.expanded_beats)
        v_layout.addLayout(v_header)

        vol_row = QHBoxLayout()
        vol_row.setSpacing(8)

        self.vol_mute_btn = QPushButton()
        self.vol_mute_btn.setIcon(make_media_icon("vol_waves", "#FFFFFF"))
        self.vol_mute_btn.setIconSize(QSize(16, 16))
        self.vol_mute_btn.setFixedSize(28, 28)
        self.vol_mute_btn.setToolTip("Mute / Unmute")
        self.vol_mute_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.vol_mute_btn.setStyleSheet(
            """
            QPushButton {
                background-color: rgba(255, 255, 255, 0.09);
                border: 1px solid rgba(255, 255, 255, 0.14);
                border-radius: 8px;
            }
            QPushButton:hover { background-color: rgba(255, 255, 255, 0.20); }
            """
        )
        self.vol_mute_btn.clicked.connect(self._on_volume_mute)

        self.vol_slider = QSlider(Qt.Orientation.Horizontal)
        self.vol_slider.setRange(0, 100)
        self.vol_slider.setCursor(Qt.CursorShape.PointingHandCursor)
        self.vol_slider.setStyleSheet(
            """
            QSlider::groove:horizontal {
                height: 6px;
                background: rgba(255, 255, 255, 0.16);
                border-radius: 3px;
            }
            QSlider::sub-page:horizontal {
                background: #B91C1C;
                border-radius: 3px;
            }
            QSlider::handle:horizontal {
                background: #FFFFFF;
                width: 14px;
                height: 14px;
                margin: -4px 0;
                border-radius: 7px;
            }
            QSlider::handle:horizontal:hover {
                background: #E0F2FE;
            }
            """
        )
        self.vol_slider.valueChanged.connect(self._on_volume_slider_changed)

        vol_row.addWidget(self.vol_mute_btn)
        vol_row.addWidget(self.vol_slider, 1)
        v_layout.addLayout(vol_row)
        v_layout.addStretch()

        self._sync_volume_ui()
        layout.addWidget(vol_card)
        return w

    def _build_clipboard_tab(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(2, 0, 2, 0)
        layout.setSpacing(6)

        header = QHBoxLayout()
        lbl = QLabel("Recent Clipboard (click to copy)")
        lbl.setStyleSheet("color: #9A9AA6; font-size: 11px; font-weight: 600;")
        clear_btn = QPushButton("Clear")
        clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        clear_btn.setStyleSheet(
            """
            QPushButton {
                background-color: rgba(255, 255, 255, 0.07);
                color: #9A9AA6;
                border: none;
                border-radius: 6px;
                padding: 3px 10px;
                font-size: 11px;
            }
            QPushButton:hover { background-color: rgba(239, 68, 68, 0.25); color: #FCA5A5; }
            """
        )
        clear_btn.clicked.connect(self.clipboard_manager.clear)
        header.addWidget(lbl)
        header.addStretch()
        header.addWidget(clear_btn)
        layout.addLayout(header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("background: transparent;")

        self.clip_container = QWidget()
        self.clip_container.setStyleSheet("background: transparent;")
        self.clip_list_layout = QVBoxLayout(self.clip_container)
        self.clip_list_layout.setContentsMargins(0, 0, 4, 0)
        self.clip_list_layout.setSpacing(5)
        self.clip_list_layout.addStretch()

        scroll.setWidget(self.clip_container)
        layout.addWidget(scroll, 1)
        self._refresh_clipboard_ui()
        return w

    def _build_shelf_tab(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(2, 0, 2, 0)
        layout.setSpacing(6)

        header = QHBoxLayout()
        lbl = QLabel("Drop files onto the notch to store them here")
        lbl.setStyleSheet("color: #9A9AA6; font-size: 11px; font-weight: 600;")
        clear_btn = QPushButton("Clear Shelf")
        clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        clear_btn.setStyleSheet(
            """
            QPushButton {
                background-color: rgba(255, 255, 255, 0.07);
                color: #9A9AA6;
                border: none;
                border-radius: 6px;
                padding: 3px 10px;
                font-size: 11px;
            }
            QPushButton:hover { background-color: rgba(239, 68, 68, 0.25); color: #FCA5A5; }
            """
        )
        clear_btn.clicked.connect(self.file_shelf.clear)
        header.addWidget(lbl)
        header.addStretch()
        header.addWidget(clear_btn)
        layout.addLayout(header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("background: transparent;")

        self.shelf_container = QWidget()
        self.shelf_container.setStyleSheet("background: transparent;")
        self.shelf_list_layout = QVBoxLayout(self.shelf_container)
        self.shelf_list_layout.setContentsMargins(0, 0, 4, 0)
        self.shelf_list_layout.setSpacing(5)
        self.shelf_list_layout.addStretch()

        scroll.setWidget(self.shelf_container)
        layout.addWidget(scroll, 1)
        self._refresh_shelf_ui()
        return w

    def _connect_signals(self) -> None:
        self.media_controller.media_updated.connect(self._on_media_updated)
        self.clipboard_manager.history_changed.connect(self._refresh_clipboard_ui)
        self.file_shelf.shelf_changed.connect(self._refresh_shelf_ui)
        self.widgets_panel.timer_tick.connect(self._on_timer_tick)
        self.widgets_panel.timer_finished.connect(self._on_timer_finished)

    def switch_tab(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        self._update_tab_styles(index)

    def _update_tab_styles(self, active_idx: int) -> None:
        accent = THEMES[self._theme_name]["accent"]
        for i, btn in enumerate(self._tab_buttons):
            if i == active_idx:
                btn.setStyleSheet(
                    f"""
                    QPushButton {{
                        background-color: {accent};
                        color: #FFFFFF;
                        border: none;
                        border-radius: 8px;
                        padding: 4px 10px;
                        font-size: 11px;
                        font-weight: 700;
                    }}
                    """
                )
            else:
                btn.setStyleSheet(
                    """
                    QPushButton {
                        background-color: rgba(255, 255, 255, 0.07);
                        color: #B4B4C0;
                        border: none;
                        border-radius: 8px;
                        padding: 4px 12px;
                        font-size: 11px;
                        font-weight: 600;
                    }
                    QPushButton:hover { background-color: rgba(255, 255, 255, 0.14); color: #FFFFFF; }
                    """
                )

    def _sync_volume_ui(self) -> None:
        if not hasattr(self, "vol_slider") or self.vol_slider.isSliderDown():
            return
        pct, muted = self.volume_control.get_state()
        self._is_muted = muted
        if self.vol_slider.value() != pct:
            self.vol_slider.blockSignals(True)
            self.vol_slider.setValue(pct)
            self.vol_slider.blockSignals(False)
        self.vol_pct_lbl.setText("Muted" if muted else f"{pct}%")
        self._update_mute_icon()

    def _on_volume_slider_changed(self, value: int) -> None:
        if self._is_muted and value > 0:
            self._is_muted = False
            self.volume_control.set_mute(False)
        self.volume_control.set_volume(value)
        self.vol_pct_lbl.setText(f"{value}%")
        self._update_mute_icon()

    def _on_volume_mute(self) -> None:
        self._is_muted = not self._is_muted
        self.volume_control.set_mute(self._is_muted)
        pct = self.vol_slider.value()
        self.vol_pct_lbl.setText("Muted" if self._is_muted else f"{pct}%")
        self._update_mute_icon()

    def _update_mute_icon(self) -> None:
        if self._is_muted:
            self.vol_mute_btn.setIcon(make_media_icon("vol_mute", "#FCA5A5"))
        else:
            self.vol_mute_btn.setIcon(make_media_icon("vol_waves", "#FFFFFF"))

    @staticmethod
    def _load_idle_avatar() -> Optional[QPixmap]:
        avatar_path = Path(__file__).resolve().parent / "assets" / "avatar.jpg"
        if avatar_path.exists():
            raw = QPixmap(str(avatar_path))
            if not raw.isNull():
                return rounded_pixmap(raw, 18, 9)
        return None

    def _set_idle_mini_art(self) -> None:
        if self._idle_avatar_pixmap is not None:
            self.mini_art.setPixmap(self._idle_avatar_pixmap)
            self.mini_art.setText("")
            self.mini_art.setStyleSheet("background-color: transparent; border-radius: 9px;")
        else:
            self.mini_art.setPixmap(QPixmap())
            self.mini_art.setText("S")
            self.mini_art.setStyleSheet("background-color: #1F2937; border-radius: 9px; color: #FFFFFF; font-size: 10px; font-weight: 700;")

    def _apply_theme(self, name: str = "spider") -> None:
        self._theme_name = "spider"
        t = THEMES["spider"]
        accent = t["accent"]

        self.shell.set_theme_colors(t["sheen_mid"], t["glow"])
        self.shell.setStyleSheet(
            f"""
            QFrame#NotchShell {{
                background-color: {t['shell_bg']};
                border-left: 1px solid {t['border_side']};
                border-right: 1px solid {t['border_side']};
                border-bottom: 1px solid {t['border_bottom']};
                border-top: none;
                border-bottom-left-radius: 20px;
                border-bottom-right-radius: 20px;
            }}
            """
        )

        self.mini_beats.set_color(accent)
        self.expanded_beats.set_color(accent)
        self.controls_panel.set_accent(accent)
        self.track_app.setStyleSheet(
            f"color: {t['app_label']}; font-size: 10px; font-weight: 700; letter-spacing: 0.8px;"
        )
        self._update_tab_styles(self.stack.currentIndex())

        self.vol_slider.setStyleSheet(
            f"""
            QSlider::groove:horizontal {{
                height: 6px;
                background: rgba(255, 255, 255, 0.16);
                border-radius: 3px;
            }}
            QSlider::sub-page:horizontal {{
                background: {accent};
                border-radius: 3px;
            }}
            QSlider::handle:horizontal {{
                background: #FFFFFF;
                width: 14px;
                height: 14px;
                margin: -4px 0;
                border-radius: 7px;
            }}
            QSlider::handle:horizontal:hover {{
                background: #FCA5A5;
            }}
            """
        )

    def _toggle_snow(self) -> None:
        enabled = self.snow_btn.isChecked()
        self.shell.set_snow_enabled(enabled)
        self._update_snow_btn_style()
        self.snow_toggled.emit(enabled)

    def _update_snow_btn_style(self) -> None:
        if self.snow_btn.isChecked():
            self.snow_btn.setText("❄ Snow")
            self.snow_btn.setStyleSheet(
                """
                QPushButton {
                    background-color: rgba(210, 232, 255, 0.18);
                    color: #E0F2FE;
                    border: 1px solid rgba(210, 232, 255, 0.40);
                    border-radius: 8px;
                    padding: 4px 9px;
                    font-size: 11px;
                    font-weight: 700;
                }
                """
            )
        else:
            self.snow_btn.setText("Snow Off")
            self.snow_btn.setStyleSheet(
                """
                QPushButton {
                    background-color: rgba(255, 255, 255, 0.07);
                    color: #9A9AA6;
                    border: none;
                    border-radius: 8px;
                    padding: 4px 9px;
                    font-size: 11px;
                    font-weight: 600;
                }
                """
            )

    def _toggle_pin(self) -> None:
        self._pinned = self.pin_btn.isChecked()
        self._update_pin_style()

    def _update_pin_style(self) -> None:
        if self._pinned:
            self.pin_btn.setText("Pinned")
            self.pin_btn.setStyleSheet(
                """
                QPushButton {
                    background-color: rgba(59, 130, 246, 0.28);
                    color: #93C5FD;
                    border: 1px solid rgba(59, 130, 246, 0.5);
                    border-radius: 8px;
                    padding: 4px 10px;
                    font-size: 11px;
                    font-weight: 700;
                }
                """
            )
        else:
            self.pin_btn.setText("Pin")
            self.pin_btn.setStyleSheet(
                """
                QPushButton {
                    background-color: rgba(255, 255, 255, 0.07);
                    color: #9A9AA6;
                    border: none;
                    border-radius: 8px;
                    padding: 4px 10px;
                    font-size: 11px;
                    font-weight: 600;
                }
                QPushButton:hover { background-color: rgba(255, 255, 255, 0.14); color: #FFFFFF; }
                """
            )

    def _on_media_updated(self, info: MediaInfo) -> None:
        self._current_media = info
        self.track_title.setText(info.title)
        self.track_artist.setText(info.artist)
        self.track_app.setText((info.app_name or "SPOTIFY").upper())
        self.play_btn.setIcon(make_media_icon("pause" if info.is_playing else "play", "#0B0B0E"))
        self.expanded_beats.set_active(info.is_playing)

        pix = info.to_pixmap()
        if pix:
            self.album_art.setPixmap(rounded_pixmap(pix, 92, 16))
            self.mini_art.setPixmap(rounded_pixmap(pix, 18, 9))
            self.mini_art.setText("")
            self.mini_art.setStyleSheet("background-color: transparent; border-radius: 9px;")
        else:
            self.album_art.setPixmap(QPixmap())
            self.album_art.setText("♪")
            if info.is_playing:
                self.mini_art.setPixmap(QPixmap())
                self.mini_art.setText("♪")
                self.mini_art.setStyleSheet("background-color: #1DB954; border-radius: 9px; color: #0B0B0E; font-size: 11px; font-weight: 700;")
            else:
                self._set_idle_mini_art()

        self._update_collapsed_pill()

    def _on_timer_tick(self, text: str) -> None:
        self._active_timer_text = text
        self._update_collapsed_pill()

    def _on_timer_finished(self, label: str) -> None:
        self.expand()
        self.switch_tab(4)
        self.mini_badge.setText("DONE!")
        QApplication.beep()

    def _update_collapsed_pill(self) -> None:
        if self._current_media.has_session and self._current_media.is_playing:
            title = self._current_media.title
            if len(title) > 20:
                title = title[:19] + "…"
            self.mini_status.setText(title)
            if self._active_timer_text:
                self.mini_badge.setText(self._active_timer_text)
                self.mini_badge.setStyleSheet("color: #F59E0B; font-size: 10px; font-weight: 700;")
                self.mini_badge.setVisible(True)
            else:
                self.mini_badge.setText("")
                self.mini_badge.setVisible(False)
            self.mini_beats.set_active(True)
        elif self._active_timer_text:
            self.mini_beats.set_active(False)
            self.mini_status.setText("Timer Running")
            self.mini_badge.setText(self._active_timer_text)
            self.mini_badge.setStyleSheet("color: #F59E0B; font-size: 11px; font-weight: 700;")
            self.mini_badge.setVisible(True)
        else:
            self.mini_beats.set_active(False)
            self.mini_status.setText("UD")
            count = len(self.file_shelf.items)
            self.mini_badge.setText(f"{count} files" if count else "")
            self.mini_badge.setStyleSheet("color: #9A9AA6; font-size: 10px; font-weight: 600;")
            self.mini_badge.setVisible(bool(count))

    def _refresh_clipboard_ui(self) -> None:
        while self.clip_list_layout.count() > 1:
            item = self.clip_list_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        entries = self.clipboard_manager.entries
        if not entries:
            empty = QLabel("Clipboard history is empty. Copy any text or image!")
            empty.setStyleSheet("color: #6B7280; font-size: 12px; padding: 24px;")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.clip_list_layout.insertWidget(0, empty)
            return

        for idx, entry in enumerate(entries):
            row = self._make_clip_row(idx, entry)
            self.clip_list_layout.insertWidget(idx, row)

    def _make_clip_row(self, idx: int, entry: ClipboardEntry) -> QFrame:
        frame = QFrame()
        frame.setObjectName("ClipRow")
        frame.setStyleSheet(
            """
            QFrame#ClipRow {
                background-color: rgba(255, 255, 255, 0.08);
                border: 1px solid rgba(255, 255, 255, 0.16);
                border-radius: 10px;
            }
            QFrame#ClipRow:hover {
                background-color: rgba(255, 255, 255, 0.14);
                border: 1px solid rgba(255, 255, 255, 0.28);
            }
            """
        )
        r = QHBoxLayout(frame)
        r.setContentsMargins(8, 5, 8, 5)
        r.setSpacing(8)

        badge = QLabel("IMG" if entry.kind == "image" else "TXT")
        badge.setFixedWidth(30)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setStyleSheet(
            "background-color: rgba(59, 130, 246, 0.18); color: #93C5FD; "
            "border-radius: 5px; font-size: 9px; font-weight: 700; padding: 2px; border: none;"
        )
        r.addWidget(badge)

        text_lbl = QLabel(entry.preview(62))
        text_lbl.setStyleSheet("color: #E4E4EA; font-size: 11px; border: none;")
        r.addWidget(text_lbl, 1)

        copy_btn = QPushButton("Copy")
        copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        copy_btn.setStyleSheet(
            """
            QPushButton {
                background-color: rgba(255, 255, 255, 0.08);
                color: #FFFFFF;
                border: none;
                border-radius: 6px;
                padding: 3px 9px;
                font-size: 11px;
                font-weight: 600;
            }
            QPushButton:hover { background-color: rgba(34, 197, 94, 0.30); color: #86EFAC; }
            """
        )
        copy_btn.clicked.connect(lambda _=False, i=idx: self.clipboard_manager.copy_entry(i))
        r.addWidget(copy_btn)
        return frame

    def _refresh_shelf_ui(self) -> None:
        while self.shelf_list_layout.count() > 1:
            item = self.shelf_list_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        items = self.file_shelf.items
        if not items:
            empty = QLabel("Drag & drop files onto the notch to pin them here")
            empty.setStyleSheet("color: #6B7280; font-size: 12px; padding: 24px;")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.shelf_list_layout.insertWidget(0, empty)
        else:
            for idx, item in enumerate(items):
                row = DraggableShelfRow(
                    item,
                    idx,
                    self._icon_provider,
                    self.file_shelf.remove_index,
                )
                self.shelf_list_layout.insertWidget(idx, row)

        self._update_collapsed_pill()

    # --- Expand / Collapse Animations ---
    def expand(self) -> None:
        self._collapse_timer.stop()
        if self._expanded:
            return
        self._expanded = True
        self._fade_delay_timer.stop()
        self._opacity_anim.stop()
        self._col_opacity_anim.stop()

        # Fade out the small pill smoothly as the notch begins expanding
        self._col_opacity_anim.setDuration(130)
        self._col_opacity_anim.setStartValue(self._col_opacity.opacity())
        self._col_opacity_anim.setEndValue(0.0)
        self._col_opacity_anim.start()

        self._exp_opacity.setOpacity(0.0)
        self.expanded_container.setVisible(True)
        self._anim.setDuration(420)
        self._anim.setEasingCurve(self._expand_curve)
        self._animate_to(self._target_rect(expanded=True))
        self._fade_delay_timer.start(95)

    def _fade_in_expanded(self) -> None:
        if not self._expanded:
            return
        self.collapsed_bar.setVisible(False)
        self._opacity_anim.stop()
        self._opacity_anim.setDuration(260)
        self._opacity_anim.setStartValue(0.0)
        self._opacity_anim.setEndValue(1.0)
        self._opacity_anim.start()

    def _try_collapse(self) -> None:
        if self._pinned:
            return
        self._force_collapse()

    def _force_collapse(self) -> None:
        self._expand_timer.stop()
        self._collapse_timer.stop()
        self._fade_delay_timer.stop()
        self._opacity_anim.stop()
        self._col_opacity_anim.stop()
        if not self._expanded:
            return
        self._pinned = False
        self.pin_btn.setChecked(False)
        self._update_pin_style()
        self._expanded = False
        self._exp_opacity.setOpacity(0.0)
        self.expanded_container.setVisible(False)
        self.collapsed_bar.setVisible(True)
        self._col_opacity.setOpacity(0.0)
        self._col_opacity_anim.setDuration(240)
        self._col_opacity_anim.setStartValue(0.0)
        self._col_opacity_anim.setEndValue(1.0)
        self._col_opacity_anim.start()
        self._anim.setDuration(360)
        self._anim.setEasingCurve(self._collapse_curve)
        self._animate_to(self._target_rect(expanded=False))

    def _animate_to(self, target: QRect) -> None:
        self._anim.stop()
        self._anim.setStartValue(self.geometry())
        self._anim.setEndValue(target)
        self._anim.start()

    # --- Mouse & Drag Events ---
    def enterEvent(self, event) -> None:
        self._collapse_timer.stop()
        if not self._expanded:
            self._expand_timer.start(130)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._expand_timer.stop()
        if self._expanded and not self._pinned:
            self._collapse_timer.start(340)
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and not self._expanded:
            self.expand()
        super().mousePressEvent(event)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self.expand()
            self.switch_tab(3)  # File Shelf tab
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        if event.mimeData().hasUrls():
            paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
            if paths:
                self.file_shelf.add_paths(paths)
                event.acceptProposedAction()
                return
        event.ignore()

    def _enable_glass_blur(self) -> None:
        try:
            class ACCENT_POLICY(ctypes.Structure):
                _fields_ = [
                    ("AccentState", ctypes.c_int),
                    ("AccentFlags", ctypes.c_int),
                    ("GradientColor", ctypes.c_uint32),
                    ("AnimationId", ctypes.c_int),
                ]

            class WINDOWCOMPOSITIONATTRIBDATA(ctypes.Structure):
                _fields_ = [
                    ("Attribute", ctypes.c_int),
                    ("Data", ctypes.POINTER(ACCENT_POLICY)),
                    ("SizeOfData", ctypes.c_size_t),
                ]

            hwnd = int(self.winId())
            accent = ACCENT_POLICY()
            accent.AccentState = 4  # ACCENT_ENABLE_ACRYLICBLURBEHIND
            accent.AccentFlags = 2
            accent.GradientColor = 0x44221810  # Subtle frosted dark-glass tint (AABBGGRR)

            data = WINDOWCOMPOSITIONATTRIBDATA()
            data.Attribute = 19  # WCA_ACCENT_POLICY
            data.Data = ctypes.pointer(accent)
            data.SizeOfData = ctypes.sizeof(accent)
            ctypes.windll.user32.SetWindowCompositionAttribute(hwnd, ctypes.byref(data))
        except Exception:
            pass

    def _update_glass_region(self) -> None:
        try:
            hwnd = int(self.winId())
            dpr = self.devicePixelRatioF()
            w = int(round(self.width() * dpr))
            h = int(round(self.height() * dpr))
            r = int(round(20 * dpr))
            rgn = ctypes.windll.gdi32.CreateRoundRectRgn(0, -r, w + 1, h + 1, r * 2, r * 2)
            ctypes.windll.user32.SetWindowRgn(hwnd, rgn, True)
        except Exception:
            pass

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        sw = max(0, self.width())
        self.collapsed_bar.setGeometry(12, 4, max(0, sw - 24), 26)
        ex_x = (sw - self.expanded_container.width()) // 2
        self.expanded_container.move(ex_x, 6)
        self._update_glass_region()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        try:
            hwnd = int(self.winId())
            user32 = ctypes.windll.user32
            SW_SHOWNOACTIVATE = 4
            HWND_TOPMOST = -1
            SWP_NOMOVE = 0x0002
            SWP_NOSIZE = 0x0001
            SWP_NOACTIVATE = 0x0010
            SWP_SHOWWINDOW = 0x0040
            user32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)
            user32.SetWindowPos(
                hwnd,
                HWND_TOPMOST,
                0,
                0,
                0,
                0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW,
            )
            self._enable_glass_blur()
            self._update_glass_region()
        except Exception:
            pass

    def closeEvent(self, event) -> None:
        self.media_controller.stop()
        super().closeEvent(event)
