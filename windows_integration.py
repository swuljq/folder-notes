"""Windows OS integration: HKCU context menu, autostart, Win32 global hotkey, and app icon."""

from __future__ import annotations

import ctypes
import os
import sys
import winreg
from ctypes import wintypes
from pathlib import Path
from typing import Callable, Optional, Tuple

from PySide6.QtCore import QAbstractNativeEventFilter, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap


APP_NAME = "FolderNotes"
APP_DIR = Path(__file__).resolve().parent
MAIN_SCRIPT = APP_DIR / "main.py"

CONTEXT_MENU_KEY_DIR = r"Software\Classes\Directory\shell\FolderNotes"
CONTEXT_MENU_KEY_BG = r"Software\Classes\Directory\Background\shell\FolderNotes"
AUTOSTART_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
EXPLORER_ADV_KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced"

WM_HOTKEY = 0x0312
WM_SETTINGCHANGE = 0x001A
HWND_BROADCAST = 0xFFFF
SMTO_ABORTIFHUNG = 0x0002
TTM_POP = 0x041C  # WM_USER + 28
SW_HIDE = 0
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowExW.restype = wintypes.HWND
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsWindowVisible.restype = wintypes.BOOL
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.ShowWindow.restype = wintypes.BOOL
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.PostMessageW.restype = wintypes.BOOL
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.SendMessageTimeoutW.argtypes = [
    wintypes.HWND,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPCWSTR,
    wintypes.UINT,
    wintypes.UINT,
    ctypes.POINTER(ctypes.c_size_t),
]
user32.SendMessageTimeoutW.restype = ctypes.c_ssize_t

kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL
kernel32.QueryFullProcessImageNameW.argtypes = [
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.LPWSTR,
    ctypes.POINTER(wintypes.DWORD),
]
kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL


def get_pythonw_executable() -> str:
    """Return pythonw.exe sibling of current interpreter so launched scripts hide console."""
    exe = Path(sys.executable)
    if exe.name.lower() == "python.exe":
        candidate = exe.with_name("pythonw.exe")
        if candidate.exists():
            return str(candidate)
    return str(exe)


def create_app_icon(size: int = 64) -> QIcon:
    """Draw a crisp folder-with-note badge icon programmatically."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    # Folder back tab
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#2563EB"))
    painter.drawRoundedRect(QRectF(size * 0.08, size * 0.16, size * 0.36, size * 0.16), 5, 5)

    # Folder main body
    painter.setBrush(QColor("#3B82F6"))
    painter.drawRoundedRect(QRectF(size * 0.08, size * 0.24, size * 0.84, size * 0.62), 7, 7)

    # Floating note card overlay (bottom-right)
    painter.setBrush(QColor("#FEF3C7"))
    painter.setPen(QPen(QColor("#F59E0B"), max(1.5, size * 0.03)))
    card_rect = QRectF(size * 0.46, size * 0.40, size * 0.46, size * 0.48)
    painter.drawRoundedRect(card_rect, 5, 5)

    # Note lines
    painter.setPen(QPen(QColor("#B45309"), max(1.5, size * 0.035), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    painter.drawLine(int(size * 0.55), int(size * 0.54), int(size * 0.83), int(size * 0.54))
    painter.drawLine(int(size * 0.55), int(size * 0.66), int(size * 0.83), int(size * 0.66))
    painter.drawLine(int(size * 0.55), int(size * 0.78), int(size * 0.72), int(size * 0.78))

    painter.end()
    return QIcon(pixmap)


# ---------------------------------------------------------------------------
# HKCU Explorer Right-Click Context Menu (No Admin Required)
# ---------------------------------------------------------------------------


def is_context_menu_installed() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CONTEXT_MENU_KEY_DIR):
            return True
    except FileNotFoundError:
        return False
    except OSError:
        return False


def install_context_menu() -> None:
    pythonw = get_pythonw_executable()
    script = str(MAIN_SCRIPT)

    # Right-click on a folder item
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, CONTEXT_MENU_KEY_DIR) as key:
        winreg.SetValueEx(key, "", 0, winreg.REG_SZ, "编辑目录备注")
        winreg.SetValueEx(key, "Icon", 0, winreg.REG_SZ, "imageres.dll,-102")
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, CONTEXT_MENU_KEY_DIR + r"\command") as cmd_key:
        winreg.SetValueEx(cmd_key, "", 0, winreg.REG_SZ, f'"{pythonw}" "{script}" --edit "%1"')

    # Right-click inside an open folder background
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, CONTEXT_MENU_KEY_BG) as key:
        winreg.SetValueEx(key, "", 0, winreg.REG_SZ, "编辑当前目录备注")
        winreg.SetValueEx(key, "Icon", 0, winreg.REG_SZ, "imageres.dll,-102")
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, CONTEXT_MENU_KEY_BG + r"\command") as cmd_key:
        winreg.SetValueEx(cmd_key, "", 0, winreg.REG_SZ, f'"{pythonw}" "{script}" --edit "%V"')


def _delete_reg_tree(root, subkey: str) -> None:
    try:
        with winreg.OpenKey(root, subkey, 0, winreg.KEY_ALL_ACCESS) as key:
            while True:
                try:
                    child = winreg.EnumKey(key, 0)
                    _delete_reg_tree(root, f"{subkey}\\{child}")
                except OSError:
                    break
        winreg.DeleteKey(root, subkey)
    except FileNotFoundError:
        pass


def uninstall_context_menu() -> None:
    _delete_reg_tree(winreg.HKEY_CURRENT_USER, CONTEXT_MENU_KEY_DIR)
    _delete_reg_tree(winreg.HKEY_CURRENT_USER, CONTEXT_MENU_KEY_BG)


# ---------------------------------------------------------------------------
# HKCU Windows Startup Autostart
# ---------------------------------------------------------------------------


def is_autostart_enabled() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_KEY) as key:
            winreg.QueryValueEx(key, APP_NAME)
            return True
    except FileNotFoundError:
        return False
    except OSError:
        return False


def set_autostart(enabled: bool) -> None:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            pythonw = get_pythonw_executable()
            script = str(MAIN_SCRIPT)
            winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, f'"{pythonw}" "{script}" --silent')
        else:
            try:
                winreg.DeleteValue(key, APP_NAME)
            except FileNotFoundError:
                pass


# ---------------------------------------------------------------------------
# Explorer Native Tooltip Suppression & ShowInfoTip Toggle
# ---------------------------------------------------------------------------


def _is_explorer_hwnd(hwnd: int) -> bool:
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not pid.value:
        return False
    hproc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not hproc:
        return False
    try:
        buf = ctypes.create_unicode_buffer(260)
        size = wintypes.DWORD(260)
        if kernel32.QueryFullProcessImageNameW(hproc, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value).lower() == "explorer.exe"
    finally:
        kernel32.CloseHandle(hproc)
    return False


def suppress_explorer_native_tooltips() -> int:
    """Dismiss any visible native File Explorer tooltip (tooltips_class32)."""
    hidden = 0
    hwnd = user32.FindWindowExW(None, None, "tooltips_class32", None)
    guard = 0
    while hwnd and guard < 64:
        guard += 1
        if user32.IsWindowVisible(hwnd) and _is_explorer_hwnd(hwnd):
            user32.PostMessageW(hwnd, TTM_POP, 0, 0)
            user32.ShowWindow(hwnd, SW_HIDE)
            hidden += 1
        hwnd = user32.FindWindowExW(None, hwnd, "tooltips_class32", None)
    return hidden


def is_explorer_native_infotip_enabled() -> bool:
    """Check Windows Folder Option 'Show pop-up description for folder and desktop items'."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, EXPLORER_ADV_KEY) as key:
            val, _ = winreg.QueryValueEx(key, "ShowInfoTip")
            return bool(val)
    except FileNotFoundError:
        return True
    except OSError:
        return True


def set_explorer_native_infotip(enabled: bool) -> None:
    """Toggle Windows Explorer native hover InfoTip (HKCU, no admin required)."""
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, EXPLORER_ADV_KEY) as key:
        winreg.SetValueEx(key, "ShowInfoTip", 0, winreg.REG_DWORD, 1 if enabled else 0)
    result = ctypes.c_size_t(0)
    user32.SendMessageTimeoutW(
        HWND_BROADCAST,
        WM_SETTINGCHANGE,
        0,
        "ShellState",
        SMTO_ABORTIFHUNG,
        1000,
        ctypes.byref(result),
    )


# ---------------------------------------------------------------------------
# Win32 Global Hotkey via Qt Native Event Filter
# ---------------------------------------------------------------------------


def parse_hotkey(hotkey_str: str) -> Optional[Tuple[int, int]]:
    """Parse strings like 'Ctrl+Alt+N' into (modifiers, virtual_key_code)."""
    parts = [p.strip().lower() for p in hotkey_str.split("+") if p.strip()]
    if len(parts) < 2:
        return None
    mods = MOD_NOREPEAT
    vk = 0
    for part in parts:
        if part in ("ctrl", "control"):
            mods |= MOD_CONTROL
        elif part == "alt":
            mods |= MOD_ALT
        elif part == "shift":
            mods |= MOD_SHIFT
        elif part in ("win", "meta", "super"):
            mods |= MOD_WIN
        elif len(part) == 1 and part.isalnum():
            vk = ord(part.upper())
        elif part.startswith("f") and part[1:].isdigit():
            fnum = int(part[1:])
            if 1 <= fnum <= 12:
                vk = 0x70 + (fnum - 1)
    if vk == 0:
        return None
    return mods, vk


class Win32HotkeyFilter(QAbstractNativeEventFilter):
    """Registers a single Win32 global hotkey and invokes callback on WM_HOTKEY."""

    HOTKEY_ID = 0x51A1

    def __init__(self, callback: Callable[[], None]):
        super().__init__()
        self._callback = callback
        self._registered = False

    def register(self, hotkey_str: str) -> bool:
        self.unregister()
        parsed = parse_hotkey(hotkey_str)
        if not parsed:
            return False
        mods, vk = parsed
        ok = bool(user32.RegisterHotKey(None, self.HOTKEY_ID, mods, vk))
        self._registered = ok
        return ok

    def unregister(self) -> None:
        if self._registered:
            try:
                user32.UnregisterHotKey(None, self.HOTKEY_ID)
            except Exception:
                pass
            self._registered = False

    def nativeEventFilter(self, eventType, message):
        if eventType in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            try:
                msg = wintypes.MSG.from_address(int(message))
                if msg.message == WM_HOTKEY and msg.wParam == self.HOTKEY_ID:
                    self._callback()
                    return True, 0
            except Exception:
                pass
        return False, 0
