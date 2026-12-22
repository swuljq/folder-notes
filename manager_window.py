"""Main Note Manager & Settings window for Folder Notes."""

from __future__ import annotations

import os
from typing import Any, Callable, Dict, List, Optional

from PySide6.QtCore import QAbstractListModel, QModelIndex, Qt, QSize, Signal
from PySide6.QtGui import QColor, QPainter, QFont, QShortcut, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGridLayout,
    QGraphicsOpacityEffect,
    QSlider,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QListView,
    QListWidget,
    QListWidgetItem,
    QStyle,
    QStyledItemDelegate,
    QScrollArea,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ui_style import ACCENT, INK, MUTED, STYLE, button, icon, label
from editor_dialog import NoteEditorDialog
from storage import DEFAULT_SETTINGS, FolderNote, NoteStorage
from tooltip_widget import NoteCard
from windows_integration import (
    install_context_menu,
    is_autostart_enabled,
    is_context_menu_installed,
    is_explorer_native_infotip_enabled,
    set_autostart,
    set_explorer_native_infotip,
    uninstall_context_menu,
)


HOTKEY_PRESETS = [
    "Ctrl+Alt+N",
    "Ctrl+Alt+M",
    "Ctrl+Shift+N",
    "Alt+Shift+N",
    "Ctrl+Alt+B",
    "Ctrl+Alt+F8",
]


class NotesModel(QAbstractListModel):
    """Keep references to notes and check disk status only for painted rows."""

    def __init__(self, parent):
        super().__init__(parent)
        self.notes: List[FolderNote] = []
        self.path_status = {}

    def replace(self, notes):
        self.beginResetModel()
        self.notes = notes
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.notes)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self.notes):
            return None
        note = self.notes[index.row()]
        if role == Qt.ItemDataRole.UserRole:
            if note.path not in self.path_status:
                self.path_status[note.path] = note.exists_on_disk
            return note, self.path_status[note.path]
        if role == Qt.ItemDataRole.DisplayRole:
            return note.title or note.folder_name
        if role == Qt.ItemDataRole.ToolTipRole:
            return note.display_path + "\n" + "  ".join(note.tag_list)
        return None


class NoteRow(QStyledItemDelegate):
    """Two lines keep the full path and tags separate from the note preview."""

    def sizeHint(self, option, index):
        return QSize(0, 76)

    def paint(self, painter, option, index):
        note, exists = index.data(Qt.ItemDataRole.UserRole)
        painter.save()
        rect = option.rect.adjusted(0, 2, -3, -2)
        selected = option.state & QStyle.StateFlag.State_Selected
        hover = option.state & QStyle.StateFlag.State_MouseOver
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        if selected or hover:
            painter.setBrush(QColor("#EFEEFF" if selected else "#F7F8FC"))
            if selected and option.state & QStyle.StateFlag.State_HasFocus:
                painter.setPen(QColor("#B8B3FA"))
            painter.drawRoundedRect(rect, 10, 10)
        else:
            painter.fillRect(rect.left()+12, rect.bottom(), rect.width()-24, 1, QColor("#EDF0F6"))

        def draw(x, y, w, text, color, size=13, bold=False, middle=False):
            font = QFont(option.font)
            font.setPixelSize(size)
            font.setBold(bold)
            painter.setFont(font)
            painter.setPen(QColor(color))
            mode = Qt.TextElideMode.ElideMiddle if middle else Qt.TextElideMode.ElideRight
            text = painter.fontMetrics().elidedText(text, mode, w)
            painter.drawText(x, y, w, 22, Qt.AlignmentFlag.AlignVCenter, text)

        x, y = rect.left(), rect.center().y()
        icon("folder", note.color).paint(painter, x+12, y-17, 34, 34)
        preview = int(rect.width() * 0.42)
        time_x = rect.width() - 96
        draw(x+58, y-23, preview-76, note.title or note.folder_name, INK, 14, True)
        path = note.display_path if exists else "路径失效 · " + note.display_path
        draw(x+58, y+1, preview-76, path, MUTED if exists else "#BD344E", 12, middle=True)
        snippet = " ".join(note.content.replace("**", "").replace("`", "").split())
        draw(x+preview, y-23 if note.tag_list else y-11, time_x-preview-18, snippet, "#424A63")
        left = x + preview
        font = QFont(option.font)
        font.setPixelSize(11)
        painter.setFont(font)
        for tag in note.tag_list:
            width = min(painter.fontMetrics().horizontalAdvance(tag)+16, x+time_x-18-left)
            if width < 24:
                break
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#FFFFFF" if selected else "#F0F2F8"))
            painter.drawRoundedRect(left, y+3, width, 20, 6, 6)
            draw(left+8, y+2, width-15, tag, "#59627E", 11)
            left += width+5
        draw(x+time_x, y-23, 92, note.updated_at[:10], MUTED, 12)
        draw(x+time_x, y+1, 92, note.updated_at[11:16], MUTED, 12)
        painter.restore()


class ManagerWindow(QMainWindow):
    """Browse, search, edit, relocate notes and configure application settings."""

    closed = Signal()
    settings_changed = Signal(dict)
    preview_requested = Signal(object)  # FolderNote

    def __init__(
        self,
        storage: NoteStorage,
        settings: Dict[str, Any],
        on_notes_updated: Optional[Callable[[], None]] = None,
        parent=None,
    ):
        super().__init__(parent)
        self.storage = storage
        self.settings = dict(settings)
        self._on_notes_updated = on_notes_updated

        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle("Folder Notes · 目录悬浮备注管理中心")
        self.resize(1000, 680)
        self._build_ui()
        self.setStyleSheet(STYLE)
        self.refresh_notes()

    def _build_ui(self) -> None:
        central = QWidget(self)
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(196)
        root.addWidget(sidebar)
        nav = QVBoxLayout(sidebar)
        nav.setContentsMargins(14, 24, 14, 18)
        nav.setSpacing(5)
        brand = QHBoxLayout()
        brand.setContentsMargins(6, 0, 0, 0)
        logo = QLabel()
        logo.setPixmap(icon("folder", ACCENT).pixmap(34))
        brand.addWidget(logo)
        brand.addWidget(label("Folder Notes", "Brand"), 1)
        nav.addLayout(brand)
        nav.addSpacing(21)
        self.tabs = QStackedWidget()
        root.addWidget(self.tabs, 1)

        self.all_btn = button("  全部备注", lambda: self._show_page(0), "notes", "Nav")
        self.all_btn.setCheckable(True)
        nav.addWidget(self.all_btn)
        nav.addSpacing(15)
        nav.addWidget(label("   标签", "AppSubtitle"))
        self.tags = QListWidget()
        self.tags.setObjectName("Tags")
        self.tags.setIconSize(QSize(16, 16))
        self.tags.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.tags.itemSelectionChanged.connect(self._show_tag)
        self.tags.setCursor(Qt.CursorShape.PointingHandCursor)
        nav.addWidget(self.tags, 1)
        line = QFrame()
        line.setObjectName("Line")
        line.setFixedHeight(1)
        nav.addWidget(line)
        nav.addSpacing(6)
        nav.addWidget(button("  导入 JSON", self._on_import_json, "import", "Nav"))
        nav.addWidget(button("  导出备份", self._on_export_json, "export", "Nav"))
        self.settings_btn = button("  设置", lambda: self._show_page(1), "settings", "Nav")
        self.settings_btn.setCheckable(True)
        nav.addWidget(self.settings_btn)
        self._build_notes_tab()
        self.all_btn.setChecked(True)
        self.search_input.setFocus()

    def _show_tag(self):
        self._show_page(0, self.tags.selectionModel().hasSelection())

    def set_hover_enabled(self, enabled: bool) -> None:
        self.settings["enabled"] = enabled
        if self.tabs.count() > 1:
            self.chk_enabled.setChecked(enabled)

    def _show_page(self, page, keep_tag=False):
        if page == 1 and self.tabs.count() == 1:
            self._build_settings_tab()
        self.tabs.setCurrentIndex(page)
        self.settings_btn.setChecked(page == 1)
        self.all_btn.setChecked(page == 0 and not keep_tag)
        if not keep_tag:
            self.tags.blockSignals(True)
            self.tags.setCurrentRow(-1)
            self.tags.blockSignals(False)
        if page == 0:
            self._filter_notes()

    def _build_notes_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(26, 24, 26, 20)
        layout.setSpacing(16)
        heading = QHBoxLayout()
        heading.setSpacing(12)
        self.heading = label("全部备注", "Heading")
        self.heading.setMaximumWidth(350)
        self.count_badge = label("", "Count")
        heading.addWidget(self.heading)
        heading.addWidget(self.count_badge)
        heading.addStretch()
        heading.addWidget(button(" 新建备注", self._on_add_note, "plus", "PrimaryBtn"))
        layout.addLayout(heading)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("搜索文件夹、路径、标签或备注内容")
        self.search_input.addAction(icon("search"), QLineEdit.ActionPosition.LeadingPosition)
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self._filter_notes)
        QShortcut(QKeySequence("Ctrl+F"), self, activated=self.search_input.setFocus)
        layout.addWidget(self.search_input)

        self.table = QListView()
        self.notes_model = NotesModel(self.table)
        self.table.setModel(self.notes_model)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setItemDelegate(NoteRow(self.table))
        self.table.setUniformItemSizes(True)
        self.table.setMouseTracking(True)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.table.activated.connect(self._on_edit_selected)
        layout.addWidget(self.table, 1)
        self.empty = QWidget()
        empty_layout = QVBoxLayout(self.empty)
        empty_layout.addStretch()
        empty_icon = QLabel()
        empty_icon.setPixmap(icon("folder", "#ACA7EF").pixmap(62))
        empty_layout.addWidget(empty_icon, 0, Qt.AlignmentFlag.AlignCenter)
        self.empty_title = label("", "FieldLabel")
        self.empty_hint = label("", "AppSubtitle")
        for widget in (self.empty_title, self.empty_hint):
            empty_layout.addWidget(widget, 0, Qt.AlignmentFlag.AlignCenter)
        empty_layout.addStretch()
        layout.addWidget(self.empty, 1)

        line = QFrame()
        line.setObjectName("Line")
        line.setFixedHeight(1)
        layout.addWidget(line)
        actions = QHBoxLayout()
        self.action_buttons = []
        for text, symbol, slot in [
            ("编辑备注", "edit", self._on_edit_selected),
            ("打开文件夹", "open", self._on_open_folder),
            ("预览卡片", "preview", self._on_preview_selected),
            ("迁移路径", "move", self._on_relocate_selected),
            ("删除", "trash", self._on_delete_selected),
        ]:
            if symbol == "trash":
                actions.addStretch()
            btn = button(" " + text, slot, symbol, "DangerBtn" if symbol == "trash" else "")
            if symbol == "move":
                btn.setToolTip("文件夹改名或移动后，将备注绑定到新路径")
            actions.addWidget(btn)
            self.action_buttons.append(btn)
        layout.addLayout(actions)
        self.table.selectionModel().selectionChanged.connect(self._update_actions)
        self.tabs.addWidget(tab)

    def _update_actions(self):
        selected = self.table.selectionModel().hasSelection()
        for widget in self.action_buttons:
            widget.setEnabled(selected)

    def _build_settings_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        tab.setObjectName("Page")
        layout.setContentsMargins(26, 24, 26, 20)
        layout.addWidget(label("设置", "Heading"))
        layout.setSpacing(14)

        # Group 1: Hover behavior & appearance
        grp_hover = QGroupBox("悬浮卡片")
        form = QGridLayout(grp_hover)
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(9)
        form.setColumnStretch(0, 1)
        form.setColumnStretch(1, 1)

        self.chk_enabled = QCheckBox("启用资源管理器悬停显示备注")
        form.addWidget(self.chk_enabled, 0, 0, 1, 2)

        self.spin_delay = QSpinBox()
        self.spin_delay.setRange(80, 1500)
        self.spin_delay.setSingleStep(40)
        self.spin_delay.setSuffix(" 毫秒")
        form.addWidget(label("悬停延迟", "AppSubtitle"), 1, 0)
        form.addWidget(self.spin_delay, 2, 0)

        self.combo_theme = QComboBox()
        self.combo_theme.addItem("深色", "dark")
        self.combo_theme.addItem("浅色", "light")
        form.addWidget(label("卡片主题", "AppSubtitle"), 1, 1)
        form.addWidget(self.combo_theme, 2, 1)

        self.spin_width = QSpinBox()
        self.spin_width.setRange(240, 560)
        self.spin_width.setSingleStep(20)
        self.spin_width.setSuffix(" px")
        form.addWidget(label("卡片最大宽度", "AppSubtitle"), 3, 0)
        form.addWidget(self.spin_width, 4, 0)

        self.combo_hotkey = QComboBox()
        self.combo_hotkey.setEditable(True)
        for hk in HOTKEY_PRESETS:
            self.combo_hotkey.addItem(hk)
        form.addWidget(label("快速编辑快捷键", "AppSubtitle"), 3, 1)
        form.addWidget(self.combo_hotkey, 4, 1)

        opacity_controls = QVBoxLayout()
        caption = QHBoxLayout()
        caption.addWidget(label("卡片不透明度", "FieldLabel"))
        self.opacity_value = label("", "FieldLabel")
        caption.addStretch()
        caption.addWidget(self.opacity_value)
        opacity_controls.addLayout(caption)
        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setAccessibleName("卡片不透明度")
        self.opacity_slider.setRange(10, 100)
        self.opacity_slider.setCursor(Qt.CursorShape.PointingHandCursor)
        opacity_controls.addWidget(self.opacity_slider)
        ends = QHBoxLayout()
        ends.addWidget(label("更透明", "AppSubtitle"))
        ends.addStretch()
        ends.addWidget(label("完全不透明", "AppSubtitle"))
        opacity_controls.addLayout(ends)
        form.addLayout(opacity_controls, 5, 0)

        backdrop = QFrame()
        backdrop.setObjectName("PreviewBackdrop")
        preview_layout = QVBoxLayout(backdrop)
        preview_layout.setContentsMargins(0, 3, 0, 3)
        self.preview_card = NoteCard()
        self.preview_effect = QGraphicsOpacityEffect(self.preview_card)
        self.preview_card.setGraphicsEffect(self.preview_effect)
        preview_layout.addWidget(self.preview_card, 0, Qt.AlignmentFlag.AlignCenter)
        form.addWidget(backdrop, 5, 1, 2, 1)

        save = button(" 保存设置", self._on_save_settings, "check", "PrimaryBtn")
        form.addWidget(save, 6, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(grp_hover)

        # Group 2: Windows System Integration
        grp_sys = QGroupBox("Windows 集成")
        sys_layout = QVBoxLayout(grp_sys)
        sys_layout.setSpacing(10)

        # Context menu row
        ctx_row = QHBoxLayout()
        self.lbl_ctx_status = QLabel()
        ctx_row.addWidget(self.lbl_ctx_status, 1)
        self.btn_ctx_toggle = QPushButton()
        self.btn_ctx_toggle.clicked.connect(self._on_toggle_context_menu)
        ctx_row.addWidget(self.btn_ctx_toggle)
        sys_layout.addLayout(ctx_row)

        # Autostart row
        auto_row = QHBoxLayout()
        self.lbl_auto_status = QLabel()
        auto_row.addWidget(self.lbl_auto_status, 1)
        self.btn_auto_toggle = QPushButton()
        self.btn_auto_toggle.clicked.connect(self._on_toggle_autostart)
        auto_row.addWidget(self.btn_auto_toggle)
        sys_layout.addLayout(auto_row)

        # Native Explorer InfoTip global toggle row
        infotip_row = QHBoxLayout()
        self.lbl_infotip_status = QLabel()
        infotip_row.addWidget(self.lbl_infotip_status, 1)
        self.btn_infotip_toggle = QPushButton()
        self.btn_infotip_toggle.clicked.connect(self._on_toggle_native_infotip)
        infotip_row.addWidget(self.btn_infotip_toggle)
        sys_layout.addLayout(infotip_row)

        # Data location hint
        db_row = QHBoxLayout()
        lbl_db = label("数据文件    " + self.storage.db_path.name, "AppSubtitle")
        lbl_db.setToolTip(str(self.storage.db_path))
        db_row.addWidget(lbl_db, 1)
        open_db_btn = QPushButton("打开数据目录")
        open_db_btn.clicked.connect(lambda: os.startfile(str(self.storage.db_path.parent)))
        db_row.addWidget(open_db_btn)
        sys_layout.addLayout(db_row)

        for btn in (self.btn_auto_toggle, self.btn_infotip_toggle, self.btn_ctx_toggle, open_db_btn):
            btn.setFixedWidth(158)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
        layout.addWidget(grp_sys)
        layout.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(tab)
        self.tabs.addWidget(scroll)
        self._load_settings_ui()
        self.opacity_slider.valueChanged.connect(self._preview_opacity)
        self.combo_theme.currentIndexChanged.connect(self._preview_theme)
        self.combo_hotkey.currentTextChanged.connect(self._preview_theme)

    # ------------------------------------------------------------------
    # Data Refresh & Actions
    # ------------------------------------------------------------------

    def refresh_notes(self) -> None:
        self._snapshot = self.storage.list_notes()
        self.notes_model.path_status.clear()
        current = next(iter(self.tags.selectedItems()), None)
        tag = current.data(Qt.ItemDataRole.UserRole) if current else None
        self.tags.blockSignals(True)
        self.tags.clear()
        for name in self.storage.all_tags(self._snapshot):
            item = QListWidgetItem(icon("tag"), "  " + name)
            item.setData(Qt.ItemDataRole.UserRole, name)
            item.setToolTip(name)
            self.tags.addItem(item)
            if name == tag:
                self.tags.setCurrentItem(item)
        self.tags.blockSignals(False)
        self.all_btn.setChecked(self.tabs.currentIndex() == 0 and not self.tags.selectedItems())
        self._filter_notes()

    def _filter_notes(self):
        current = next(iter(self.tags.selectedItems()), None)
        tag = current.data(Qt.ItemDataRole.UserRole) if current else ""
        query = self.search_input.text().strip()
        self.heading.setText(self.heading.fontMetrics().elidedText(
            tag or "全部备注", Qt.TextElideMode.ElideRight, self.heading.maximumWidth()))
        selected = self._selected_note()
        notes = self.storage.filter_notes(self._snapshot, query=query, tag=tag)
        self.count_badge.setText(str(len(notes)))
        self.notes_model.replace(notes)
        if selected:
            for row, note in enumerate(notes):
                if selected.path == note.path:
                    self.table.setCurrentIndex(self.notes_model.index(row))
                    break
        self.table.setVisible(bool(notes))
        self.empty.setVisible(not notes)
        self.empty_title.setText("没有找到匹配的备注" if query else "还没有备注")
        self.empty_hint.setText("试试其他关键词或标签" if query else "点击「新建备注」，为文件夹添加说明")
        self._update_actions()

    def _selected_note(self) -> Optional[FolderNote]:
        row = self.table.currentIndex().row()
        if self.table.selectionModel().hasSelection() and 0 <= row < len(self.notes_model.notes):
            return self.notes_model.notes[row]
        return None

    def _on_add_note(self) -> None:
        dlg = NoteEditorDialog(self.storage, parent=self)
        accepted = dlg.exec()
        dlg.deleteLater()
        if accepted:
            self.refresh_notes()
            if self._on_notes_updated:
                self._on_notes_updated()

    def _on_edit_selected(self) -> None:
        note = self._selected_note()
        if not note:
            return
        dlg = NoteEditorDialog(self.storage, target_path=note.display_path, parent=self)
        accepted = dlg.exec()
        dlg.deleteLater()
        if accepted:
            self.refresh_notes()
            if self._on_notes_updated:
                self._on_notes_updated()

    def _on_open_folder(self) -> None:
        note = self._selected_note()
        if not note:
            return
        if os.path.exists(note.display_path):
            os.startfile(note.display_path)
        else:
            QMessageBox.warning(self, "路径不存在", f"目标路径已不存在：\n{note.display_path}\n\n可点击“迁移路径”重新绑定。")

    def _on_relocate_selected(self) -> None:
        note = self._selected_note()
        if not note:
            return
        new_dir = QFileDialog.getExistingDirectory(self, f"为「{note.folder_name}」选择新的目标文件夹")
        if new_dir:
            self.storage.relocate_note(note.display_path, new_dir)
            self.refresh_notes()
            if self._on_notes_updated:
                self._on_notes_updated()

    def _on_preview_selected(self) -> None:
        note = self._selected_note()
        if not note:
            QMessageBox.information(self, "提示", "请先在列表中选中一条备注。")
            return
        self.preview_requested.emit(note)

    def _on_delete_selected(self) -> None:
        note = self._selected_note()
        if not note:
            return
        reply = QMessageBox.question(
            self,
            "确认删除",
            f"确定要删除该目录备注吗？\n{note.display_path}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.storage.delete_note(note.display_path)
            self.refresh_notes()
            if self._on_notes_updated:
                self._on_notes_updated()

    def _on_export_json(self) -> None:
        out_path, _ = QFileDialog.getSaveFileName(self, "导出备注备份", "folder_notes_backup.json", "JSON (*.json)")
        if not out_path:
            return
        count = self.storage.export_json(out_path)
        QMessageBox.information(self, "导出成功", f"已成功导出 {count} 条备注到：\n{out_path}")

    def _on_import_json(self) -> None:
        in_path, _ = QFileDialog.getOpenFileName(self, "导入备注备份", "", "JSON (*.json)")
        if not in_path:
            return
        try:
            count = self.storage.import_json(in_path)
            self.refresh_notes()
            if self._on_notes_updated:
                self._on_notes_updated()
            QMessageBox.information(self, "导入成功", f"已成功导入/更新 {count} 条备注。")
        except Exception as e:
            QMessageBox.critical(self, "导入失败", f"解析文件出错：{e}")

    # ------------------------------------------------------------------
    # Settings Actions
    # ------------------------------------------------------------------

    def _load_settings_ui(self) -> None:
        self.chk_enabled.setChecked(bool(self.settings.get("enabled", True)))
        self.spin_delay.setValue(int(self.settings.get("hover_delay_ms", 220)))
        theme_idx = self.combo_theme.findData(self.settings.get("theme", "dark"))
        self.combo_theme.setCurrentIndex(theme_idx if theme_idx >= 0 else 0)
        self.spin_width.setValue(int(self.settings.get("max_width", 360)))
        self.combo_hotkey.setCurrentText(str(self.settings.get("hotkey", "Ctrl+Alt+N")))
        opacity = self.settings.get("opacity", DEFAULT_SETTINGS["opacity"])
        self.opacity_slider.setValue(round(float(opacity) * 100))
        self._preview_opacity(self.opacity_slider.value())
        self._preview_theme()
        self._refresh_integration_status()

    def _preview_opacity(self, value: int) -> None:
        self.opacity_value.setText(f"{value}%")
        self.preview_effect.setOpacity(value / 100)

    def _preview_theme(self) -> None:
        sample = FolderNote(
            path="sample", display_path="项目资料", color=ACCENT,
            content="**项目资料**  ·  设计稿与会议记录", updated_at="2026-12-22 10:30",
        )
        self.preview_card.set_note(sample, {
            "theme": self.combo_theme.currentData(),
            "hotkey": self.combo_hotkey.currentText().strip() or "Ctrl+Alt+N",
            "max_width": 240,
        })

    def _refresh_integration_status(self) -> None:
        ctx_ok = is_context_menu_installed()
        self.lbl_ctx_status.setText(
            "资源管理器右键菜单：已安装"
            if ctx_ok
            else "资源管理器右键菜单：未安装"
        )
        self.btn_ctx_toggle.setText("卸载右键菜单" if ctx_ok else "一键添加到右键菜单")

        auto_ok = is_autostart_enabled()
        self.lbl_auto_status.setText(
            "开机自动启动：已开启"
            if auto_ok
            else "开机自动启动：未开启"
        )
        self.btn_auto_toggle.setText("关闭开机自启" if auto_ok else "开启开机自启")

        infotip_on = is_explorer_native_infotip_enabled()
        self.lbl_infotip_status.setText(
            "Windows 原生文件夹悬停提示：已开启"
            if infotip_on
            else "Windows 原生文件夹悬停提示：已全局关闭"
        )
        self.btn_infotip_toggle.setText("全局关闭原生提示" if infotip_on else "恢复原生提示")

    def _on_save_settings(self) -> None:
        new_settings = dict(self.settings)
        new_settings["enabled"] = self.chk_enabled.isChecked()
        new_settings["hover_delay_ms"] = self.spin_delay.value()
        new_settings["theme"] = self.combo_theme.currentData()
        new_settings["opacity"] = self.opacity_slider.value() / 100
        new_settings["max_width"] = self.spin_width.value()
        new_settings["render_markdown"] = True
        new_settings["show_header_in_tooltip"] = False
        new_settings["show_path_in_tooltip"] = False
        new_settings["suppress_native_tooltip"] = True
        new_settings["only_directories"] = True
        new_settings["hotkey"] = self.combo_hotkey.currentText().strip() or "Ctrl+Alt+N"

        self.settings = new_settings
        self.storage.save_settings(new_settings)
        self.settings_changed.emit(new_settings)
        QMessageBox.information(self, "已保存", "设置已立即生效。")

    def _on_toggle_context_menu(self) -> None:
        try:
            if is_context_menu_installed():
                uninstall_context_menu()
                QMessageBox.information(self, "完成", "已移除文件夹右键菜单项。")
            else:
                install_context_menu()
                QMessageBox.information(
                    self,
                    "安装成功",
                    "已添加到 Windows 文件夹右键菜单！\n\n"
                    "提示：在 Windows 11 新版右键菜单中，可在“显示更多选项”或按住 Shift+右键 看到“编辑目录备注”。",
                )
        except Exception as e:
            QMessageBox.critical(self, "操作失败", str(e))
        self._refresh_integration_status()

    def _on_toggle_autostart(self) -> None:
        try:
            currently = is_autostart_enabled()
            set_autostart(not currently)
        except Exception as e:
            QMessageBox.critical(self, "操作失败", str(e))
        self._refresh_integration_status()

    def _on_toggle_native_infotip(self) -> None:
        try:
            currently = is_explorer_native_infotip_enabled()
            set_explorer_native_infotip(not currently)
            QMessageBox.information(
                self,
                "已更新",
                "已全局关闭 Windows 原生文件夹悬停提示（重新打开资源管理器窗口后完全生效）。"
                if currently
                else "已恢复 Windows 原生文件夹悬停提示。",
            )
        except Exception as e:
            QMessageBox.critical(self, "操作失败", str(e))
        self._refresh_integration_status()

    def closeEvent(self, event) -> None:
        event.accept()
        self.closed.emit()
