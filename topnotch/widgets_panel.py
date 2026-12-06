from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from typing import Optional

import psutil
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class StatCard(QFrame):
    """Compact metric card with label, value, and subtle progress bar."""

    def __init__(self, title: str, accent_hex: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("StatCard")
        self.setStyleSheet(
            f"""
            QFrame#StatCard {{
                background-color: rgba(255, 255, 255, 0.08);
                border: 1px solid rgba(255, 255, 255, 0.16);
                border-radius: 12px;
            }}
            """
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(4)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        self.title_lbl = QLabel(title)
        self.title_lbl.setStyleSheet("color: #9A9AA6; font-size: 11px; font-weight: 600; border: none;")
        self.value_lbl = QLabel("--")
        self.value_lbl.setStyleSheet("color: #FFFFFF; font-size: 12px; font-weight: 700; border: none;")
        top.addWidget(self.title_lbl)
        top.addStretch()
        top.addWidget(self.value_lbl)
        layout.addLayout(top)

        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(5)
        self.bar.setStyleSheet(
            f"""
            QProgressBar {{
                background-color: rgba(255, 255, 255, 0.08);
                border-radius: 2px;
                border: none;
            }}
            QProgressBar::chunk {{
                background-color: {accent_hex};
                border-radius: 2px;
            }}
            """
        )
        layout.addWidget(self.bar)

    def set_metric(self, text: str, percent: int) -> None:
        self.value_lbl.setText(text)
        self.bar.setValue(max(0, min(100, percent)))


class WidgetsPanel(QWidget):
    """Quick widgets: Clock, System Stats, Timer/Reminder, and Quick Note."""

    timer_finished = Signal(str)  # emits reminder label
    timer_tick = Signal(str)      # emits formatted remaining time or ""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._remaining_seconds = 0
        self._timer_running = False
        self._note_path = self._get_note_path()

        root = QVBoxLayout(self)
        root.setContentsMargins(4, 2, 4, 2)
        root.setSpacing(8)

        # Top row: Clock + System Stats
        top_row = QHBoxLayout()
        top_row.setSpacing(8)

        clock_card = QFrame()
        clock_card.setObjectName("ClockCard")
        clock_card.setStyleSheet(
            """
            QFrame#ClockCard {
                background-color: rgba(255, 255, 255, 0.08);
                border: 1px solid rgba(255, 255, 255, 0.16);
                border-radius: 12px;
            }
            """
        )
        clock_layout = QVBoxLayout(clock_card)
        clock_layout.setContentsMargins(12, 8, 12, 8)
        clock_layout.setSpacing(1)
        self.time_lbl = QLabel("--:--")
        self.time_lbl.setStyleSheet("color: #FFFFFF; font-size: 20px; font-weight: 700; border: none;")
        self.date_lbl = QLabel("---")
        self.date_lbl.setStyleSheet("color: #9A9AA6; font-size: 11px; border: none;")
        clock_layout.addWidget(self.time_lbl)
        clock_layout.addWidget(self.date_lbl)
        clock_card.setFixedWidth(138)
        top_row.addWidget(clock_card)

        self.cpu_card = StatCard("CPU", "#3B82F6")
        self.ram_card = StatCard("RAM", "#A855F7")
        self.bat_card = StatCard("BATTERY", "#22C55E")
        top_row.addWidget(self.cpu_card, 1)
        top_row.addWidget(self.ram_card, 1)
        top_row.addWidget(self.bat_card, 1)

        root.addLayout(top_row)

        # Bottom row: Quick Timer + Quick Reminder Note
        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(8)

        # Timer card
        timer_card = QFrame()
        timer_card.setObjectName("TimerCard")
        timer_card.setStyleSheet(
            """
            QFrame#TimerCard {
                background-color: rgba(255, 255, 255, 0.08);
                border: 1px solid rgba(255, 255, 255, 0.16);
                border-radius: 12px;
            }
            """
        )
        t_layout = QVBoxLayout(timer_card)
        t_layout.setContentsMargins(10, 8, 10, 8)
        t_layout.setSpacing(6)

        t_header = QHBoxLayout()
        t_title = QLabel("Quick Timer")
        t_title.setStyleSheet("color: #9A9AA6; font-size: 11px; font-weight: 600; border: none;")
        self.timer_display = QLabel("00:00")
        self.timer_display.setStyleSheet("color: #F59E0B; font-size: 14px; font-weight: 700; border: none;")
        t_header.addWidget(t_title)
        t_header.addStretch()
        t_header.addWidget(self.timer_display)
        t_layout.addLayout(t_header)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(4)
        for mins in (1, 5, 15, 25):
            b = QPushButton(f"{mins}m")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(
                """
                QPushButton {
                    background-color: rgba(255, 255, 255, 0.07);
                    color: #E4E4EA;
                    border: none;
                    border-radius: 6px;
                    padding: 4px 8px;
                    font-size: 11px;
                    font-weight: 600;
                }
                QPushButton:hover { background-color: rgba(255, 255, 255, 0.15); }
                """
            )
            b.clicked.connect(lambda _=False, m=mins: self.start_timer(m * 60))
            btn_row.addWidget(b)

        self.stop_btn = QPushButton("Reset")
        self.stop_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.stop_btn.setStyleSheet(
            """
            QPushButton {
                background-color: rgba(239, 68, 68, 0.18);
                color: #FCA5A5;
                border: none;
                border-radius: 6px;
                padding: 4px 8px;
                font-size: 11px;
                font-weight: 600;
            }
            QPushButton:hover { background-color: rgba(239, 68, 68, 0.32); }
            """
        )
        self.stop_btn.clicked.connect(self.reset_timer)
        btn_row.addWidget(self.stop_btn)
        t_layout.addLayout(btn_row)
        bottom_row.addWidget(timer_card, 1)

        # Quick Reminder / Scratchpad card
        note_card = QFrame()
        note_card.setObjectName("NoteCard")
        note_card.setStyleSheet(
            """
            QFrame#NoteCard {
                background-color: rgba(255, 255, 255, 0.08);
                border: 1px solid rgba(255, 255, 255, 0.16);
                border-radius: 12px;
            }
            """
        )
        n_layout = QVBoxLayout(note_card)
        n_layout.setContentsMargins(10, 8, 10, 8)
        n_layout.setSpacing(6)

        n_title = QLabel("Quick Reminder / Note")
        n_title.setStyleSheet("color: #9A9AA6; font-size: 11px; font-weight: 600; border: none;")
        self.note_input = QLineEdit()
        self.note_input.setPlaceholderText("Type a quick reminder…")
        self.note_input.setStyleSheet(
            """
            QLineEdit {
                background-color: rgba(255, 255, 255, 0.06);
                color: #FFFFFF;
                border: 1px solid rgba(255, 255, 255, 0.08);
                border-radius: 7px;
                padding: 5px 8px;
                font-size: 12px;
            }
            QLineEdit:focus {
                border: 1px solid rgba(59, 130, 246, 0.6);
            }
            """
        )
        self._load_note()
        self.note_input.textChanged.connect(self._save_note)
        n_layout.addWidget(n_title)
        n_layout.addWidget(self.note_input)
        bottom_row.addWidget(note_card, 1)

        root.addLayout(bottom_row)

        # Periodic refresh every 1s
        self._tick_timer = QTimer(self)
        self._tick_timer.timeout.connect(self._on_tick)
        self._tick_timer.start(1000)
        self._on_tick()

    @staticmethod
    def _get_note_path() -> Path:
        base = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "TopNotch"
        base.mkdir(parents=True, exist_ok=True)
        return base / "reminder.txt"

    def _load_note(self) -> None:
        try:
            if self._note_path.exists():
                self.note_input.setText(self._note_path.read_text(encoding="utf-8"))
        except Exception:
            pass

    def _save_note(self, text: str) -> None:
        try:
            self._note_path.write_text(text, encoding="utf-8")
        except Exception:
            pass

    def start_timer(self, seconds: int) -> None:
        self._remaining_seconds = seconds
        self._timer_running = True
        self._update_timer_display()

    def reset_timer(self) -> None:
        self._remaining_seconds = 0
        self._timer_running = False
        self.timer_display.setText("00:00")
        self.timer_tick.emit("")

    def _update_timer_display(self) -> None:
        mins, secs = divmod(self._remaining_seconds, 60)
        formatted = f"{mins:02d}:{secs:02d}"
        self.timer_display.setText(formatted)
        self.timer_tick.emit(formatted if self._timer_running else "")

    def _on_tick(self) -> None:
        now = datetime.now()
        self.time_lbl.setText(now.strftime("%I:%M %p").lstrip("0"))
        self.date_lbl.setText(now.strftime("%a, %b %d"))

        cpu = int(psutil.cpu_percent(interval=None))
        self.cpu_card.set_metric(f"{cpu}%", cpu)

        mem = psutil.virtual_memory()
        ram_pct = int(mem.percent)
        used_gb = mem.used / (1024**3)
        self.ram_card.set_metric(f"{used_gb:.1f}G", ram_pct)

        bat = psutil.sensors_battery()
        if bat is not None:
            pct = int(bat.percent)
            plug = "⚡" if bat.power_plugged else ""
            self.bat_card.set_metric(f"{pct}%{plug}", pct)
        else:
            self.bat_card.set_metric("AC", 100)

        if self._timer_running:
            if self._remaining_seconds > 0:
                self._remaining_seconds -= 1
                self._update_timer_display()
            if self._remaining_seconds == 0:
                self._timer_running = False
                self._update_timer_display()
                label = self.note_input.text().strip() or "Timer finished!"
                self.timer_finished.emit(label)
