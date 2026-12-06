from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QObject, Signal
from PySide6.QtGui import QClipboard, QImage, QPixmap
from PySide6.QtWidgets import QApplication


@dataclass
class ClipboardEntry:
    kind: str  # "text" or "image"
    text: str = ""
    image: Optional[QImage] = None
    timestamp: str = ""

    def preview(self, max_len: int = 90) -> str:
        if self.kind == "image":
            if self.image and not self.image.isNull():
                return f"Image ({self.image.width()}x{self.image.height()})"
            return "Image"
        single_line = " ".join(self.text.split())
        if len(single_line) > max_len:
            return single_line[: max_len - 1] + "…"
        return single_line


class ClipboardManager(QObject):
    """Monitors system clipboard and maintains recent history."""

    history_changed = Signal()

    MAX_ITEMS = 25

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._clipboard: QClipboard = QApplication.clipboard()
        self._entries: List[ClipboardEntry] = []
        self._ignore_next = False
        self._storage_path = self._get_storage_path()
        self._load_text_history()
        self._clipboard.dataChanged.connect(self._on_clipboard_changed)
        # Capture current clipboard if non-empty and not already top item
        self._on_clipboard_changed()

    @staticmethod
    def _get_storage_path() -> Path:
        base = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "TopNotch"
        base.mkdir(parents=True, exist_ok=True)
        return base / "clipboard.json"

    @property
    def entries(self) -> List[ClipboardEntry]:
        return list(self._entries)

    def copy_entry(self, index: int) -> None:
        if not (0 <= index < len(self._entries)):
            return
        entry = self._entries[index]
        self._ignore_next = True
        if entry.kind == "image" and entry.image and not entry.image.isNull():
            self._clipboard.setImage(entry.image)
        else:
            self._clipboard.setText(entry.text)
        # Move to top
        self._entries.pop(index)
        entry.timestamp = datetime.now().strftime("%H:%M")
        self._entries.insert(0, entry)
        self._save_text_history()
        self.history_changed.emit()

    def remove_entry(self, index: int) -> None:
        if 0 <= index < len(self._entries):
            self._entries.pop(index)
            self._save_text_history()
            self.history_changed.emit()

    def clear(self) -> None:
        self._entries.clear()
        self._save_text_history()
        self.history_changed.emit()

    def _on_clipboard_changed(self) -> None:
        if self._ignore_next:
            self._ignore_next = False
            return

        mime = self._clipboard.mimeData()
        if mime is None:
            return

        now = datetime.now().strftime("%H:%M")

        if mime.hasImage():
            img = self._clipboard.image()
            if not img.isNull():
                # Avoid duplicate image at top
                if self._entries and self._entries[0].kind == "image":
                    if self._images_equal(self._entries[0].image, img):
                        return
                self._entries.insert(0, ClipboardEntry(kind="image", image=img, timestamp=now))
                self._trim_and_save()
                return

        if mime.hasText():
            text = mime.text()
            if not text or not text.strip():
                return
            # Deduplicate existing identical text
            self._entries = [e for e in self._entries if not (e.kind == "text" and e.text == text)]
            self._entries.insert(0, ClipboardEntry(kind="text", text=text, timestamp=now))
            self._trim_and_save()

    @staticmethod
    def _images_equal(a: Optional[QImage], b: Optional[QImage]) -> bool:
        if a is None or b is None or a.size() != b.size():
            return False
        ba1, ba2 = QByteArray(), QByteArray()
        buf1, buf2 = QBuffer(ba1), QBuffer(ba2)
        buf1.open(QIODevice.OpenModeFlag.WriteOnly)
        buf2.open(QIODevice.OpenModeFlag.WriteOnly)
        a.save(buf1, "PNG")
        b.save(buf2, "PNG")
        return ba1 == ba2

    def _trim_and_save(self) -> None:
        if len(self._entries) > self.MAX_ITEMS:
            self._entries = self._entries[: self.MAX_ITEMS]
        self._save_text_history()
        self.history_changed.emit()

    def _save_text_history(self) -> None:
        try:
            data = [
                {"kind": "text", "text": e.text, "timestamp": e.timestamp}
                for e in self._entries
                if e.kind == "text"
            ]
            self._storage_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    def _load_text_history(self) -> None:
        try:
            if not self._storage_path.exists():
                return
            data = json.loads(self._storage_path.read_text(encoding="utf-8"))
            for item in data[: self.MAX_ITEMS]:
                if item.get("kind") == "text" and item.get("text"):
                    self._entries.append(
                        ClipboardEntry(
                            kind="text",
                            text=item["text"],
                            timestamp=item.get("timestamp", ""),
                        )
                    )
        except Exception:
            pass
