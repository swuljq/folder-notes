"""SQLite storage and settings management for Folder Notes."""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


APP_DIR = Path(__file__).resolve().parent
DATA_DIR = APP_DIR / "data"
DB_PATH = DATA_DIR / "notes.db"
SETTINGS_PATH = DATA_DIR / "settings.json"

DEFAULT_COLORS = [
    ("#3B82F6", "海蓝"),
    ("#10B981", "翠绿"),
    ("#F59E0B", "琥珀"),
    ("#EF4444", "珊瑚红"),
    ("#8B5CF6", "紫罗兰"),
    ("#EC4899", "玫红"),
    ("#06B6D4", "青色"),
    ("#64748B", "石墨灰"),
]

DEFAULT_SETTINGS: Dict[str, Any] = {
    "enabled": True,
    "hover_delay_ms": 220,
    "theme": "dark",  # "dark" or "light"
    "max_width": 360,
    "render_markdown": True,
    "only_directories": True,
    "hotkey": "Ctrl+Alt+N",
    "show_header_in_tooltip": False,
    "show_path_in_tooltip": False,
    "suppress_native_tooltip": True,
    "opacity": 0.96,
}


def normalize_path(path: str) -> str:
    """Normalize a Windows path for reliable case-insensitive DB lookup."""
    if not path:
        return ""
    cleaned = os.path.normpath(path.strip().strip('"'))
    # Keep root drive trailing slash like "F:\\"
    if len(cleaned) == 2 and cleaned[1] == ":":
        cleaned += "\\"
    return cleaned.lower()


def clean_display_path(path: str) -> str:
    """Normalize a path while preserving its original casing for display."""
    if not path:
        return ""
    cleaned = os.path.normpath(path.strip().strip('"'))
    if len(cleaned) == 2 and cleaned[1] == ":":
        cleaned += "\\"
    return cleaned


@dataclass
class FolderNote:
    path: str  # normalized lowercase key
    display_path: str
    title: str = ""
    content: str = ""
    color: str = "#3B82F6"
    tags: str = ""
    created_at: str = ""
    updated_at: str = ""

    @property
    def folder_name(self) -> str:
        p = self.display_path.rstrip("\\/")
        if len(p) == 2 and p[1] == ":":
            return f"{p}\\"
        name = os.path.basename(p)
        return name or self.display_path

    @property
    def tag_list(self) -> List[str]:
        return [t.strip() for t in self.tags.split(",") if t.strip()]

    @property
    def exists_on_disk(self) -> bool:
        return os.path.exists(self.display_path)


class NoteStorage:
    """Thread-safe SQLite repository for folder notes and JSON settings."""

    def __init__(self, db_path: Path = DB_PATH, settings_path: Path = SETTINGS_PATH):
        self.db_path = Path(db_path)
        self.settings_path = Path(settings_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.settings_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=5.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with closing(self._connect()) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS notes (
                    path TEXT PRIMARY KEY,
                    display_path TEXT NOT NULL,
                    title TEXT NOT NULL DEFAULT '',
                    content TEXT NOT NULL DEFAULT '',
                    color TEXT NOT NULL DEFAULT '#3B82F6',
                    tags TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def _row_to_note(self, row: sqlite3.Row) -> FolderNote:
        return FolderNote(
            path=row["path"],
            display_path=row["display_path"],
            title=row["title"],
            content=row["content"],
            color=row["color"],
            tags=row["tags"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def get_note(self, path: str) -> Optional[FolderNote]:
        key = normalize_path(path)
        if not key:
            return None
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT * FROM notes WHERE path = ?", (key,)).fetchone()
            return self._row_to_note(row) if row else None

    def upsert_note(
        self,
        path: str,
        content: str,
        title: str = "",
        color: str = "#3B82F6",
        tags: str = "",
    ) -> FolderNote:
        display_path = clean_display_path(path)
        key = normalize_path(display_path)
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with closing(self._connect()) as conn:
            conn.execute(
                """
                INSERT INTO notes (path, display_path, title, content, color, tags, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(path) DO UPDATE SET
                    display_path = excluded.display_path,
                    title = excluded.title,
                    content = excluded.content,
                    color = excluded.color,
                    tags = excluded.tags,
                    updated_at = excluded.updated_at
                """,
                (key, display_path, title.strip(), content.strip(), color, tags.strip(), now, now),
            )
            conn.commit()
        return self.get_note(key)  # type: ignore[return-value]

    def delete_note(self, path: str) -> bool:
        key = normalize_path(path)
        with closing(self._connect()) as conn:
            cur = conn.execute("DELETE FROM notes WHERE path = ?", (key,))
            conn.commit()
            return cur.rowcount > 0

    def relocate_note(self, old_path: str, new_path: str) -> Optional[FolderNote]:
        """Move an existing note to a new folder path (useful after renaming/moving a folder)."""
        existing = self.get_note(old_path)
        if not existing:
            return None
        new_display = clean_display_path(new_path)
        new_key = normalize_path(new_display)
        old_key = existing.path
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with closing(self._connect()) as conn:
            if new_key != old_key:
                conn.execute("DELETE FROM notes WHERE path = ?", (old_key,))
            conn.execute(
                """
                INSERT INTO notes (path, display_path, title, content, color, tags, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(path) DO UPDATE SET
                    display_path = excluded.display_path,
                    title = excluded.title,
                    content = excluded.content,
                    color = excluded.color,
                    tags = excluded.tags,
                    updated_at = excluded.updated_at
                """,
                (
                    new_key,
                    new_display,
                    existing.title,
                    existing.content,
                    existing.color,
                    existing.tags,
                    existing.created_at,
                    now,
                ),
            )
            conn.commit()
        return self.get_note(new_key)

    def list_notes(self, query: str = "", tag: str = "") -> List[FolderNote]:
        with closing(self._connect()) as conn:
            rows = conn.execute("SELECT * FROM notes ORDER BY updated_at DESC")
            notes = [self._row_to_note(r) for r in rows]
        return self.filter_notes(notes, query, tag)

    @staticmethod
    def filter_notes(notes: List[FolderNote], query: str = "", tag: str = "") -> List[FolderNote]:
        if tag:
            tag_lower = tag.lower()
            notes = [n for n in notes if any(t.lower() == tag_lower for t in n.tag_list)]
        if query:
            q = query.lower()
            notes = [
                n
                for n in notes
                if q in n.display_path.lower()
                or q in n.title.lower()
                or q in n.content.lower()
                or q in n.tags.lower()
            ]
        return notes

    def all_tags(self, notes: Optional[List[FolderNote]] = None) -> List[str]:
        tags = set()
        for note in (self.list_notes() if notes is None else notes):
            for t in note.tag_list:
                tags.add(t)
        return sorted(tags, key=str.lower)

    def export_json(self, output_path: str) -> int:
        notes = self.list_notes()
        payload = {
            "version": 1,
            "exported_at": datetime.now().isoformat(timespec="seconds"),
            "notes": [asdict(n) for n in notes],
        }
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        return len(notes)

    def import_json(self, input_path: str) -> int:
        with open(input_path, "r", encoding="utf-8") as f:
            payload = json.load(f)
        items = payload.get("notes", []) if isinstance(payload, dict) else payload
        count = 0
        for item in items:
            if not isinstance(item, dict):
                continue
            path = item.get("display_path") or item.get("path")
            content = item.get("content", "")
            if not path or not content:
                continue
            self.upsert_note(
                path=path,
                content=content,
                title=item.get("title", ""),
                color=item.get("color", "#3B82F6"),
                tags=item.get("tags", ""),
            )
            count += 1
        return count

    def load_settings(self) -> Dict[str, Any]:
        settings = dict(DEFAULT_SETTINGS)
        if self.settings_path.exists():
            try:
                with open(self.settings_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    settings.update(data)
            except Exception:
                pass
        return settings

    def save_settings(self, settings: Dict[str, Any]) -> None:
        merged = dict(DEFAULT_SETTINGS)
        merged.update(settings)
        with open(self.settings_path, "w", encoding="utf-8") as f:
            json.dump(merged, f, ensure_ascii=False, indent=2)
