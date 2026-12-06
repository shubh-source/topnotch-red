from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import QFileInfo, QObject, Signal


@dataclass
class ShelfItem:
    path: str
    name: str
    size_bytes: int

    @property
    def exists(self) -> bool:
        return Path(self.path).exists()

    def formatted_size(self) -> str:
        size = float(self.size_bytes)
        for unit in ("B", "KB", "MB", "GB"):
            if size < 1024 or unit == "GB":
                return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
            size /= 1024
        return f"{self.size_bytes} B"


class FileShelfManager(QObject):
    """Manages temporary files dropped onto the notch for quick access & drag-out."""

    shelf_changed = Signal()

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._items: List[ShelfItem] = []
        self._storage_path = self._get_storage_path()
        self._load()

    @staticmethod
    def _get_storage_path() -> Path:
        base = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "TopNotch"
        base.mkdir(parents=True, exist_ok=True)
        return base / "shelf.json"

    @property
    def items(self) -> List[ShelfItem]:
        return list(self._items)

    def add_paths(self, paths: List[str]) -> int:
        added = 0
        existing = {item.path.lower() for item in self._items}
        for raw in paths:
            p = Path(raw)
            if not p.exists():
                continue
            norm = str(p.resolve())
            if norm.lower() in existing:
                continue
            size = p.stat().st_size if p.is_file() else 0
            self._items.insert(0, ShelfItem(path=norm, name=p.name or norm, size_bytes=size))
            existing.add(norm.lower())
            added += 1
        if added:
            self._save()
            self.shelf_changed.emit()
        return added

    def remove_index(self, index: int) -> None:
        if 0 <= index < len(self._items):
            self._items.pop(index)
            self._save()
            self.shelf_changed.emit()

    def clear(self) -> None:
        self._items.clear()
        self._save()
        self.shelf_changed.emit()

    def _save(self) -> None:
        try:
            data = [
                {"path": item.path, "name": item.name, "size_bytes": item.size_bytes}
                for item in self._items
            ]
            self._storage_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    def _load(self) -> None:
        try:
            if not self._storage_path.exists():
                return
            data = json.loads(self._storage_path.read_text(encoding="utf-8"))
            for row in data:
                p = Path(row.get("path", ""))
                if p.exists():
                    self._items.append(
                        ShelfItem(
                            path=str(p),
                            name=row.get("name", p.name),
                            size_bytes=row.get("size_bytes", 0),
                        )
                    )
        except Exception:
            pass
