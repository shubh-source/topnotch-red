from __future__ import annotations

import sys

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from topnotch.notch_window import NotchWindow
from topnotch.snow_overlay import FullScreenSnowOverlay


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
    quit_action = QAction("Quit XOXO", menu)

    def toggle_visible() -> None:
        if notch.isVisible():
            notch.hide()
        else:
            notch.show()
            notch.raise_()

    toggle_action.triggered.connect(toggle_visible)
    expand_action.triggered.connect(lambda: (notch.show(), notch.expand(), notch.raise_()))
    quit_action.triggered.connect(lambda: (snow_overlay.close(), notch.close(), app.quit()))

    menu.addAction(toggle_action)
    menu.addAction(expand_action)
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
