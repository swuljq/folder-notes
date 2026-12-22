"""Quick popup dialog for creating, editing, or deleting a folder note."""

from __future__ import annotations

from typing import List, Optional

from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QFrame,
)

from ui_style import STYLE, button, label, icon
from storage import DEFAULT_COLORS, FolderNote, NoteStorage, clean_display_path


class NoteEditorDialog(QDialog):
    """Compact editor for a single folder's note."""

    def __init__(
        self,
        storage: NoteStorage,
        target_path: str = "",
        parent=None,
    ):
        super().__init__(parent)
        self.storage = storage
        self.target_path = clean_display_path(target_path) if target_path else ""
        self.existing_note: Optional[FolderNote] = (
            self.storage.get_note(self.target_path) if self.target_path else None
        )
        self.selected_color = self.existing_note.color if self.existing_note else DEFAULT_COLORS[0][0]
        self._color_buttons: List[tuple[str, QPushButton]] = []
        self.saved_note: Optional[FolderNote] = None
        self.deleted = False

        self.setWindowTitle("编辑目录备注" if self.existing_note else "添加目录备注")
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
        self.resize(570, 540)
        self._build_ui()
        self._load_existing()
        self.setStyleSheet(STYLE)

        # Ctrl+Enter / Ctrl+S quick save
        QShortcut(QKeySequence("Ctrl+Return"), self, activated=self._on_save)
        QShortcut(QKeySequence("Ctrl+Enter"), self, activated=self._on_save)
        QShortcut(QKeySequence("Ctrl+S"), self, activated=self._on_save)

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(12)

        heading = QHBoxLayout()
        self.folder_icon = QLabel()
        heading.addWidget(self.folder_icon)
        title = label(self.windowTitle(), "Heading")
        self.windowTitleChanged.connect(title.setText)
        heading.addWidget(title, 1)
        layout.addLayout(heading)

        path_row = QHBoxLayout()
        self.path_edit = QLineEdit(self.target_path)
        self.path_edit.setAccessibleName("目标文件夹")
        self.path_edit.setPlaceholderText("输入文件夹路径或点击右侧选择")
        path_row.addWidget(self.path_edit, 1)
        path_row.addWidget(button(" 选择文件夹", self._on_browse, "open"))
        layout.addLayout(path_row)

        meta = QHBoxLayout()
        meta.setSpacing(14)
        self.title_edit = QLineEdit()
        self.tags_edit = QLineEdit()
        for field, name, hint in [
            (self.title_edit, "标题", "默认使用文件夹名称"),
            (self.tags_edit, "标签", "多个标签用逗号分隔"),
        ]:
            col = QVBoxLayout()
            col.setSpacing(6)
            col.addWidget(label(name, "FieldLabel"))
            field.setPlaceholderText(hint)
            col.addWidget(field)
            meta.addLayout(col, 1)
        layout.addLayout(meta)

        caption = QHBoxLayout()
        caption.addWidget(label("备注内容", "FieldLabel"))
        caption.addStretch()
        caption.addWidget(label("支持 Markdown", "AppSubtitle"))
        layout.addLayout(caption)
        self.content_edit = QTextEdit()
        self.content_edit.setAcceptRichText(False)
        self.content_edit.setPlaceholderText("记录文件夹的用途、重要文件或待办事项…")
        layout.addWidget(self.content_edit, 1)

        color_row = QHBoxLayout()
        color_row.setSpacing(10)
        color_row.addWidget(label("色标", "FieldLabel"))
        for color, name in DEFAULT_COLORS:
            btn = button("", lambda checked=False, c=color: self._select_color(c))
            btn.setToolTip(name)
            btn.setAccessibleName(name)
            btn.setCheckable(True)
            btn.setFixedSize(26, 26)
            btn.setIconSize(QSize(18, 18))
            self._color_buttons.append((color, btn))
            color_row.addWidget(btn)
        color_row.addStretch()
        layout.addLayout(color_row)

        line = QFrame()
        line.setObjectName("Line")
        line.setFixedHeight(1)
        layout.addWidget(line)
        actions = QHBoxLayout()
        self.delete_btn = button(" 删除备注", self._on_delete, "trash", "DangerBtn")
        self.delete_btn.setVisible(self.existing_note is not None)
        actions.addWidget(self.delete_btn)
        actions.addStretch()
        actions.addWidget(button("取消", self.reject))
        self.save_btn = button("保存备注   Ctrl+Enter", self._on_save, role="PrimaryBtn")
        self.save_btn.setDefault(True)
        actions.addWidget(self.save_btn)
        layout.addLayout(actions)

    def _load_existing(self) -> None:
        if self.existing_note:
            self.title_edit.setText(self.existing_note.title)
            self.tags_edit.setText(self.existing_note.tags)
            self.content_edit.setPlainText(self.existing_note.content)
            self._select_color(self.existing_note.color)
        else:
            self._select_color(self.selected_color)
        self.content_edit.setFocus()

    def _select_color(self, hex_color: str) -> None:
        self.selected_color = hex_color
        self.folder_icon.setPixmap(icon("folder", hex_color).pixmap(36))
        for c, btn in self._color_buttons:
            btn.setChecked(c == hex_color)
            btn.setIcon(icon("check", "white") if btn.isChecked() else QIcon())
            btn.setStyleSheet(
                f"QPushButton {{background: {c}; border: 2px solid {c}; border-radius: 10px;"
                "min-height: 0; padding: 0;} QPushButton:hover, QPushButton:focus {border-color: #39405C;}"
            )

    def _on_browse(self) -> None:
        start_dir = self.path_edit.text().strip() or ""
        chosen = QFileDialog.getExistingDirectory(self, "选择文件夹", start_dir)
        if chosen:
            cleaned = clean_display_path(chosen)
            self.path_edit.setText(cleaned)
            existing = self.storage.get_note(cleaned)
            if existing:
                self.existing_note = existing
                self.title_edit.setText(existing.title)
                self.tags_edit.setText(existing.tags)
                self.content_edit.setPlainText(existing.content)
                self._select_color(existing.color)
                self.delete_btn.setVisible(True)
                self.setWindowTitle("编辑目录备注")

    def _on_save(self) -> None:
        path = self.path_edit.text().strip()
        content = self.content_edit.toPlainText().strip()
        if not path:
            QMessageBox.warning(self, "提示", "请先填写或选择一个目标目录路径。")
            return
        if not content:
            QMessageBox.warning(self, "提示", "备注内容不能为空。如需移除该备注，请点击左下角“删除备注”。")
            return
        self.saved_note = self.storage.upsert_note(
            path=path,
            content=content,
            title=self.title_edit.text(),
            color=self.selected_color,
            tags=self.tags_edit.text(),
        )
        self.accept()

    def _on_delete(self) -> None:
        path = self.path_edit.text().strip()
        if not path:
            return
        reply = QMessageBox.question(
            self,
            "确认删除",
            f"确定要删除该目录的备注吗？\n{path}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.storage.delete_note(path)
            self.deleted = True
            self.accept()
