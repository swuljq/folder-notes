"""Folder Notes - Zero-intrusion floating hover notes for Windows File Explorer.

Usage:
    python main.py                  # Start tray service & open manager on first launch
    python main.py --silent         # Start silently in system tray
    python main.py --edit <path>    # Open note editor for <path> (uses running instance if any)
    python main.py --show-manager   # Show/bring manager window to front
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Dict

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from hover_watcher import HoverWatcher
from storage import APP_DIR, FolderNote, NoteStorage
from windows_integration import Win32HotkeyFilter, create_app_icon


IPC_SERVER_NAME = "FolderNotes_LocalIPC_v1"


def try_send_ipc(payload: Dict[str, Any]) -> bool:
    """If another instance is already running, forward the command and return True."""
    socket = QLocalSocket()
    socket.connectToServer(IPC_SERVER_NAME)
    if not socket.waitForConnected(250):
        return False
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    socket.write(data)
    socket.flush()
    socket.waitForBytesWritten(500)
    socket.disconnectFromServer()
    return True


class FolderNotesApp:
    """Coordinates system tray, hover watcher, tooltip card, IPC server, and editor."""

    def __init__(
        self,
        app: QApplication,
        start_silent: bool = False,
        initial_edit_path: str = "",
        debug: bool = False,
    ):
        self.app = app
        self.debug = debug
        self.storage = NoteStorage()
        self.settings = self.storage.load_settings()

        # First-run welcome sample note so the user can test hovering immediately
        if not self.settings.get("_welcomed", False):
            if not self.storage.list_notes():
                self.storage.upsert_note(
                    path=str(APP_DIR),
                    title="目录悬浮备注工具（示例）",
                    tags="工具,示例",
                    color="#3B82F6",
                    content=(
                        "恭喜！**Folder Notes** 已正常运行。\n\n"
                        "- 将鼠标悬停在任意已添加备注的文件夹上即可查看\n"
                        "- 悬停在任意文件夹上按 `Ctrl+Alt+N` 可快速写备注\n"
                        "- 数据存放在本目录 `data/notes.db`，**不会**在目标目录生成任何隐藏文件"
                    ),
                )
            self.settings["_welcomed"] = True
            self.storage.save_settings(self.settings)

        self.icon = create_app_icon(64)
        self.app.setWindowIcon(self.icon)

        self.manager = None
        self.tooltip = None
        self._preview_timer = QTimer()
        self._preview_timer.setSingleShot(True)
        self._preview_timer.timeout.connect(self._hide_tooltip)
        self._release_timer = QTimer()
        self._release_timer.setSingleShot(True)
        self._release_timer.timeout.connect(self._release_tooltip)

        self._editor_open = False

        # Background hover watcher
        self.watcher = HoverWatcher(
            hover_delay_ms=int(self.settings.get("hover_delay_ms", 220)),
            only_directories=bool(self.settings.get("only_directories", True)),
            debug=self.debug,
        )
        self.watcher.set_enabled(bool(self.settings.get("enabled", True)))
        self.watcher.target_hovered.connect(self._on_target_hovered)
        self.watcher.hover_cleared.connect(self._on_hover_cleared)
        self.watcher.hotkey_target_resolved.connect(self._on_hotkey_target_resolved)
        self.watcher.start()

        # Global Win32 hotkey
        self.hotkey_filter = Win32HotkeyFilter(self._on_hotkey_triggered)
        self.app.installNativeEventFilter(self.hotkey_filter)
        self._init_tray()
        self._register_current_hotkey()

        # Local IPC server for context menu & single-instance activations
        self.ipc_server = QLocalServer()
        QLocalServer.removeServer(IPC_SERVER_NAME)
        self.ipc_server.listen(IPC_SERVER_NAME)
        self.ipc_server.newConnection.connect(self._on_ipc_connection)

        if initial_edit_path:
            QTimer.singleShot(80, lambda: self.open_editor(initial_edit_path))
        elif not start_silent:
            self.show_manager()
        else:
            self.tray.showMessage(
                "Folder Notes 已在后台运行",
                f"悬停在文件夹上查看备注，按 {self.settings.get('hotkey', 'Ctrl+Alt+N')} 快速编辑。",
                self.icon,
                2500,
            )

    def _init_tray(self) -> None:
        self.tray = QSystemTrayIcon(self.icon, self.app)
        self.tray.setToolTip("Folder Notes · 目录悬浮备注")

        menu = QMenu()

        act_manager = QAction("打开备注管理中心", menu)
        act_manager.triggered.connect(self.show_manager)
        menu.addAction(act_manager)

        act_new = QAction("新建目录备注...", menu)
        act_new.triggered.connect(lambda: self.open_editor(""))
        menu.addAction(act_new)

        menu.addSeparator()

        self.act_enable = QAction("启用悬停显示", menu)
        self.act_enable.setCheckable(True)
        self.act_enable.setChecked(bool(self.settings.get("enabled", True)))
        self.act_enable.triggered.connect(self._on_tray_toggle_enabled)
        menu.addAction(self.act_enable)

        menu.addSeparator()

        act_quit = QAction("退出 Folder Notes", menu)
        act_quit.triggered.connect(self.quit)
        menu.addAction(act_quit)

        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.DoubleClick,
            QSystemTrayIcon.ActivationReason.Trigger,
        ):
            self.show_manager()

    def _on_tray_toggle_enabled(self, checked: bool) -> None:
        self.settings["enabled"] = checked
        self.storage.save_settings(self.settings)
        self.watcher.set_enabled(checked)
        if self.manager is not None:
            self.manager.set_hover_enabled(checked)
        if not checked:
            self._hide_tooltip()

    def _register_current_hotkey(self) -> None:
        hk = str(self.settings.get("hotkey", "Ctrl+Alt+N"))
        ok = self.hotkey_filter.register(hk)
        if not ok:
            self.tray.showMessage(
                "快捷键注册提示",
                f"全局快捷键 {hk} 可能已被其他程序占用，可在设置中更换。",
                QSystemTrayIcon.MessageIcon.Warning,
                3000,
            )

    def _apply_settings(self, new_settings: Dict[str, Any]) -> None:
        old_hk = self.settings.get("hotkey")
        self.settings = dict(new_settings)
        self.watcher.set_enabled(bool(self.settings.get("enabled", True)))
        self.watcher.set_hover_delay_ms(int(self.settings.get("hover_delay_ms", 280)))
        self.watcher.set_only_directories(bool(self.settings.get("only_directories", True)))
        self.act_enable.setChecked(bool(self.settings.get("enabled", True)))
        if self.settings.get("hotkey") != old_hk:
            self._register_current_hotkey()

    def _show_tooltip(self, note: FolderNote) -> None:
        self._release_timer.stop()
        if self.tooltip is None:
            from tooltip_widget import NoteTooltipWidget
            self.tooltip = NoteTooltipWidget()
        self.tooltip.show_note(note, self.settings)

    def _hide_tooltip(self) -> None:
        self._preview_timer.stop()
        if self.tooltip is not None:
            self.tooltip.hide_note()
            # Reuse the widget during bursts of movement between folders.
            self._release_timer.start(15000)

    def _release_tooltip(self) -> None:
        if self.tooltip is not None:
            self.tooltip.deleteLater()
            self.tooltip = None

    def _on_target_hovered(self, path: str) -> None:
        if self._editor_open or not self.settings.get("enabled", True):
            return
        note = self.storage.get_note(path)
        if note is not None:
            self._preview_timer.stop()
            self._show_tooltip(note)
        else:
            self._hide_tooltip()

    def _on_hover_cleared(self) -> None:
        if not self._preview_timer.isActive():
            self._hide_tooltip()

    def _show_preview_card(self, note: FolderNote) -> None:
        self._show_tooltip(note)
        self._preview_timer.start(3500)

    def _on_hotkey_triggered(self) -> None:
        if self._editor_open:
            return
        self._hide_tooltip()
        self.watcher.request_hotkey_probe()

    def _on_hotkey_target_resolved(self, path: str) -> None:
        if path:
            self.open_editor(path)
        else:
            self.tray.showMessage(
                "未检测到目标文件夹",
                "请将鼠标悬停在文件资源管理器或桌面的文件夹上，再按快捷键编辑备注。",
                QSystemTrayIcon.MessageIcon.Information,
                2500,
            )

    def _on_ipc_connection(self) -> None:
        while self.ipc_server.hasPendingConnections():
            sock = self.ipc_server.nextPendingConnection()
            if sock is None:
                continue
            if sock.waitForReadyRead(500):
                raw = bytes(sock.readAll()).decode("utf-8", errors="ignore")
                try:
                    msg = json.loads(raw)
                except Exception:
                    msg = {}
                cmd = msg.get("cmd")
                if cmd == "edit":
                    self.open_editor(str(msg.get("path", "")))
                elif cmd == "show_manager":
                    self.show_manager()
            sock.disconnectFromServer()
            sock.deleteLater()

    def _manager_closed(self) -> None:
        self.manager = None

    def show_manager(self) -> None:
        if self.manager is None:
            from manager_window import ManagerWindow
            self.manager = ManagerWindow(self.storage, self.settings, self._hide_tooltip)
            self.manager.setWindowIcon(self.icon)
            self.manager.settings_changed.connect(self._apply_settings)
            self.manager.preview_requested.connect(self._show_preview_card)
            self.manager.closed.connect(self._manager_closed)
        else:
            self.manager.refresh_notes()
        self.manager.show()
        self.manager.setWindowState(
            self.manager.windowState() & ~Qt.WindowState.WindowMinimized
        )
        self.manager.raise_()
        self.manager.activateWindow()

    def open_editor(self, target_path: str) -> None:
        if self._editor_open:
            return
        from editor_dialog import NoteEditorDialog
        self._editor_open = True
        self._hide_tooltip()
        try:
            dlg = NoteEditorDialog(self.storage, target_path=target_path)
            dlg.setWindowIcon(self.icon)
            dlg.show()
            dlg.raise_()
            dlg.activateWindow()
            if dlg.exec() and self.manager is not None:
                self.manager.refresh_notes()
            dlg.deleteLater()
        finally:
            self._editor_open = False

    def quit(self) -> None:
        self._hide_tooltip()
        self.hotkey_filter.unregister()
        self.watcher.stop()
        self.watcher.wait(1500)
        self.ipc_server.close()
        self.tray.hide()
        self.app.quit()


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Folder Notes - Windows Explorer Hover Notes")
    parser.add_argument("--edit", type=str, default="", help="Open note editor for the specified folder path")
    parser.add_argument("--silent", action="store_true", help="Start silently minimized to system tray")
    parser.add_argument("--show-manager", action="store_true", help="Show the manager window")
    parser.add_argument("--debug", action="store_true", help="Print hover detection debug logs to console")
    return parser.parse_args(argv)


def main() -> int:
    args = parse_args(sys.argv[1:])

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("FolderNotes")

    # Single-instance check: forward command to running instance if present
    if args.edit:
        if try_send_ipc({"cmd": "edit", "path": args.edit}):
            return 0
    else:
        if try_send_ipc({"cmd": "show_manager"}):
            return 0

    controller = FolderNotesApp(
        app=app,
        start_silent=args.silent,
        initial_edit_path=args.edit,
        debug=args.debug,
    )
    # Keep a strong reference until event loop exits
    app._folder_notes_controller = controller  # type: ignore[attr-defined]
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
