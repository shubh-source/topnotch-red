from __future__ import annotations

import sys
import winreg
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from topnotch.notch_window import NotchWindow
from topnotch.snow_overlay import FullScreenSnowOverlay


RUN_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_REG_NAME = "XOXONotch"


def _startup_command() -> str:
    root = Path(__file__).resolve().parent
    pythonw = root / ".venv" / "Scripts" / "pythonw.exe"
    script = root / "main.py"
    exe = pythonw if pythonw.exists() else Path(sys.executable)
    return f'"{exe}" "{script}"'


def is_autostart_enabled() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, APP_REG_NAME)
            return bool(val)
    except OSError:
        return False


def set_autostart(enabled: bool) -> None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, APP_REG_NAME, 0, winreg.REG_SZ, _startup_command())
            else:
                try:
                    winreg.DeleteValue(key, APP_REG_NAME)
                except FileNotFoundError:
                    pass
    except OSError:
        pass


def create_tray_icon() -> QIcon:
    pix = QPixmap(64, 64)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    path = QPainterPath()
    path.addRoundedRect(4, 4, 56, 56, 16, 16)
    p.fillPath(path, QColor("#0B0B0E"))
    p.setPen(QColor(255, 255, 255, 50))
    p.drawPath(path)

    p.setPen(QColor("#FFFFFF"))
    font = QFont("Segoe UI", 28, QFont.Weight.Bold)
    p.setFont(font)
    p.drawText(pix.rect(), Qt.AlignmentFlag.AlignCenter, "A")
    p.end()
    return QIcon(pix)


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("XOXO")
    app.setQuitOnLastWindowClosed(False)
    app.setFont(QFont("Segoe UI", 10))

    snow_overlay = FullScreenSnowOverlay()
    snow_overlay.show()

    notch = NotchWindow()
    notch.snow_toggled.connect(snow_overlay.set_snow_enabled)
    notch.show()
    notch.raise_()
    QTimer.singleShot(150, notch.expand)
    QTimer.singleShot(2500, notch._try_collapse)

    # System tray integration
    tray = QSystemTrayIcon(create_tray_icon(), app)
    tray.setToolTip("XOXO — Dynamic Island for Windows")

    menu = QMenu()
    toggle_action = QAction("Show / Hide Notch", menu)
    expand_action = QAction("Expand Notch", menu)
    autostart_action = QAction("Start with Windows", menu)
    autostart_action.setCheckable(True)
    if not is_autostart_enabled():
        set_autostart(True)
    autostart_action.setChecked(is_autostart_enabled())
    quit_action = QAction("Quit XOXO", menu)

    def toggle_visible() -> None:
        if notch.isVisible():
            notch.hide()
        else:
            notch.show()
            notch.raise_()

    toggle_action.triggered.connect(toggle_visible)
    expand_action.triggered.connect(lambda: (notch.show(), notch.expand(), notch.raise_()))
    autostart_action.toggled.connect(set_autostart)
    quit_action.triggered.connect(lambda: (snow_overlay.close(), notch.close(), app.quit()))

    menu.addAction(toggle_action)
    menu.addAction(expand_action)
    menu.addAction(autostart_action)
    menu.addSeparator()
    menu.addAction(quit_action)

    tray.setContextMenu(menu)
    tray.activated.connect(
        lambda reason: expand_action.trigger()
        if reason == QSystemTrayIcon.ActivationReason.Trigger
        else None
    )
    notch.widgets_panel.timer_finished.connect(
        lambda label: tray.showMessage("TopNotch Timer", label, QSystemTrayIcon.MessageIcon.Information, 4000)
    )
    tray.show()

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
