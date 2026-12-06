from __future__ import annotations

import os
import subprocess
import threading
from typing import Optional

import psutil
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from .volume_control import WindowsVolumeControl


def _get_brightness_sync() -> int:
    try:
        out = subprocess.check_output(
            [
                "powershell",
                "-NoProfile",
                "-WindowStyle",
                "Hidden",
                "-Command",
                "(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness).CurrentBrightness",
            ],
            text=True,
            timeout=2.5,
            creationflags=0x08000000,  # CREATE_NO_WINDOW
        ).strip()
        return max(0, min(100, int(out.splitlines()[0])))
    except Exception:
        return 70


def _set_brightness_async(percent: int) -> None:
    pct = max(5, min(100, int(percent)))

    def _run() -> None:
        try:
            subprocess.run(
                [
                    "powershell",
                    "-NoProfile",
                    "-WindowStyle",
                    "Hidden",
                    "-Command",
                    f"(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods).WmiSetBrightness(1, {pct})",
                ],
                timeout=3.0,
                creationflags=0x08000000,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception:
            pass

    threading.Thread(target=_run, daemon=True).start()


class VerticalPillSlider(QFrame):
    """Tall iOS/NotchPixel-style vertical frosted glass slider card."""

    def __init__(self, title: str, accent: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedWidth(70)
        self.setObjectName("PillSliderCard")
        self.setStyleSheet(
            """
            QFrame#PillSliderCard {
                background-color: rgba(255, 255, 255, 0.08);
                border: 1px solid rgba(255, 255, 255, 0.16);
                border-radius: 14px;
            }
            """
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 8, 6, 8)
        layout.setSpacing(4)
        layout.setAlignment(Qt.AlignmentFlag.AlignHCenter)

        self.pct_lbl = QLabel("--%")
        self.pct_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.pct_lbl.setStyleSheet("color: #FFFFFF; font-size: 11px; font-weight: 700; border: none;")
        layout.addWidget(self.pct_lbl)

        self._accent = accent
        self.slider = QSlider(Qt.Orientation.Vertical)
        self.slider.setRange(0, 100)
        self.slider.setCursor(Qt.CursorShape.PointingHandCursor)
        self.set_accent(accent)
        layout.addWidget(self.slider, 1, Qt.AlignmentFlag.AlignHCenter)

        self.title_lbl = QLabel(title)
        self.title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title_lbl.setStyleSheet("color: #9A9AA6; font-size: 9px; font-weight: 700; border: none;")
        layout.addWidget(self.title_lbl)

    def set_accent(self, accent: str) -> None:
        self._accent = accent
        self.slider.setStyleSheet(
            f"""
            QSlider::groove:vertical {{
                width: 18px;
                background: rgba(255, 255, 255, 0.14);
                border-radius: 9px;
            }}
            QSlider::add-page:vertical {{
                background: {accent};
                border-radius: 9px;
            }}
            QSlider::sub-page:vertical {{
                background: transparent;
            }}
            QSlider::handle:vertical {{
                height: 6px;
                background: #FFFFFF;
                border-radius: 3px;
                margin: 0 -2px;
            }}
            """
        )


class ControlsPanel(QWidget):
    """NotchPixel-inspired Control Center tab with Brightness, Volume, and Quick Toggles."""

    def __init__(self, volume_control: WindowsVolumeControl, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._vol = volume_control
        self._muted = False

        root = QHBoxLayout(self)
        root.setContentsMargins(4, 2, 4, 2)
        root.setSpacing(10)

        # Left: Brightness & Volume vertical pill sliders (uniform Spider-Man crimson)
        self.bright_pill = VerticalPillSlider("BRIGHT", "#B91C1C")
        self.vol_pill = VerticalPillSlider("VOL", "#B91C1C")
        self.bright_pill.slider.setValue(70)
        self.bright_pill.pct_lbl.setText("70%")
        self.bright_pill.slider.valueChanged.connect(self._on_brightness_changed)
        self.vol_pill.slider.valueChanged.connect(self._on_volume_changed)

        root.addWidget(self.bright_pill)
        root.addWidget(self.vol_pill)

        # Right: 3x2 Quick Control Tiles (uniform frosted glass + crimson accent)
        grid = QGridLayout()
        grid.setSpacing(7)

        crimson = "#B91C1C"
        self.wifi_btn = self._make_tile("Wi-Fi", "Networks", crimson, lambda: self._open_uri("ms-availablenetworks:"))
        self.bt_btn = self._make_tile("Bluetooth", "Devices", crimson, lambda: self._open_uri("ms-settings:bluetooth"))
        self.night_btn = self._make_tile("Night Light", "Display", crimson, lambda: self._open_uri("ms-settings:nightlight"))
        self.mute_btn = self._make_tile("Sound", "On", crimson, self._toggle_mute)
        self.bat_btn = self._make_tile("Battery", "--%", crimson, lambda: self._open_uri("ms-settings:powersleep"))
        self.disp_btn = self._make_tile("Settings", "Windows", crimson, lambda: self._open_uri("ms-settings:"))

        grid.addWidget(self.wifi_btn, 0, 0)
        grid.addWidget(self.bt_btn, 0, 1)
        grid.addWidget(self.night_btn, 0, 2)
        grid.addWidget(self.mute_btn, 1, 0)
        grid.addWidget(self.bat_btn, 1, 1)
        grid.addWidget(self.disp_btn, 1, 2)

        root.addLayout(grid, 1)

        # Refresh brightness & battery asynchronously on startup + every 1.5s
        threading.Thread(target=self._init_brightness, daemon=True).start()
        self._sync_timer = QTimer(self)
        self._sync_timer.timeout.connect(self.refresh)
        self._sync_timer.start(1500)
        self.refresh()

    def _make_tile(self, title: str, subtitle: str, accent: str, on_click) -> QPushButton:
        btn = QPushButton(f"{title}\n{subtitle}")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setMinimumHeight(64)
        self._style_tile(btn, accent)
        btn.clicked.connect(on_click)
        return btn

    @staticmethod
    def _style_tile(btn: QPushButton, accent: str) -> None:
        btn.setStyleSheet(
            f"""
            QPushButton {{
                background-color: rgba(255, 255, 255, 0.08);
                color: #FFFFFF;
                border: 1px solid rgba(255, 255, 255, 0.16);
                border-left: 3px solid {accent};
                border-radius: 12px;
                font-size: 11px;
                font-weight: 700;
                text-align: left;
                padding: 8px 10px;
            }}
            QPushButton:hover {{
                background-color: rgba(255, 255, 255, 0.16);
                border: 1px solid rgba(255, 255, 255, 0.28);
                border-left: 3px solid {accent};
            }}
            """
        )

    def set_accent(self, accent: str) -> None:
        self.bright_pill.set_accent(accent)
        self.vol_pill.set_accent(accent)
        for btn in (self.wifi_btn, self.bt_btn, self.night_btn, self.mute_btn, self.bat_btn, self.disp_btn):
            self._style_tile(btn, accent)

    @staticmethod
    def _open_uri(uri: str) -> None:
        try:
            os.startfile(uri)
        except Exception:
            pass

    def _init_brightness(self) -> None:
        val = _get_brightness_sync()
        QTimer.singleShot(0, lambda: self._apply_brightness_ui(val))

    def _apply_brightness_ui(self, val: int) -> None:
        if not self.bright_pill.slider.isSliderDown():
            self.bright_pill.slider.blockSignals(True)
            self.bright_pill.slider.setValue(val)
            self.bright_pill.slider.blockSignals(False)
            self.bright_pill.pct_lbl.setText(f"{val}%")

    def _on_brightness_changed(self, value: int) -> None:
        self.bright_pill.pct_lbl.setText(f"{value}%")
        _set_brightness_async(value)

    def _on_volume_changed(self, value: int) -> None:
        if self._muted and value > 0:
            self._muted = False
            self._vol.set_mute(False)
        self._vol.set_volume(value)
        self.vol_pill.pct_lbl.setText(f"{value}%")
        self._update_mute_tile()

    def _toggle_mute(self) -> None:
        self._muted = not self._muted
        self._vol.set_mute(self._muted)
        self._update_mute_tile()

    def _update_mute_tile(self) -> None:
        if self._muted:
            self.mute_btn.setText("Sound\nMuted")
        else:
            self.mute_btn.setText("Sound\nOn")

    def refresh(self) -> None:
        if not self.vol_pill.slider.isSliderDown():
            pct, muted = self._vol.get_state()
            self._muted = muted
            self.vol_pill.slider.blockSignals(True)
            self.vol_pill.slider.setValue(pct)
            self.vol_pill.slider.blockSignals(False)
            self.vol_pill.pct_lbl.setText("Mute" if muted else f"{pct}%")
            self._update_mute_tile()

        bat = psutil.sensors_battery()
        if bat is not None:
            plug = " ⚡" if bat.power_plugged else ""
            self.bat_btn.setText(f"Battery\n{int(bat.percent)}%{plug}")
        else:
            self.bat_btn.setText("Battery\nAC Power")
