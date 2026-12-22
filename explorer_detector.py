"""Detect the exact Windows folder/item under the mouse cursor in File Explorer & Desktop.

Supports:
- Windows 11 multi-tab File Explorer (exact active tab matching via IShellBrowser)
- Windows 10 File Explorer
- All Explorer view modes (Details, List, Icons, Tiles, Content)
- Home / Quick Access / Search Results (via UIA metadata & Shell.Folder.Items fallback)
- Explorer Left Navigation Tree (SysTreeView32 parent-chain resolution)
- Windows Desktop icons
"""

from __future__ import annotations

import ctypes
import os
import re
import time
from functools import cached_property
from ctypes import wintypes
from dataclasses import dataclass
from typing import Dict, List, Optional, Set, Tuple

import pythoncom
import pywintypes
import win32gui
from win32com.shell import shell, shellcon

from uia_client import (
    UIAClient,
    UIAElement,
    UIA_DataItemControlTypeId,
    UIA_ListItemControlTypeId,
    UIA_TreeItemControlTypeId,
)


user32 = ctypes.windll.user32
GA_ROOT = 2

user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
user32.GetCursorPos.restype = wintypes.BOOL
user32.WindowFromPoint.argtypes = [wintypes.POINT]
user32.WindowFromPoint.restype = wintypes.HWND
user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetAncestor.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.ShowWindow.restype = wintypes.BOOL

SID_STopLevelBrowser = pywintypes.IID("{4C96BE40-915C-11CF-99D3-00AA004AE837}")
IID_IShellBrowser = shell.IID_IShellBrowser

DRIVE_RE = re.compile(r"\(([A-Za-z]:)\)")


@dataclass
class HoveredTarget:
    path: str
    is_dir: bool
    rect: Optional[Tuple[int, int, int, int]] = None  # physical screen coords (l, t, r, b)
    source: str = ""  # "explorer_list", "explorer_tree", "desktop"


def _build_known_folders() -> Dict[str, str]:
    """Map common Windows localized & English folder labels to filesystem paths."""
    mapping: Dict[str, str] = {}
    csidl_pairs = [
        (shellcon.CSIDL_DESKTOPDIRECTORY, ["Desktop", "桌面"]),
        (shellcon.CSIDL_PERSONAL, ["Documents", "文档"]),
        (shellcon.CSIDL_MYPICTURES, ["Pictures", "图片"]),
        (shellcon.CSIDL_MYMUSIC, ["Music", "音乐"]),
        (shellcon.CSIDL_MYVIDEO, ["Videos", "视频"]),
    ]
    for csidl, aliases in csidl_pairs:
        try:
            p = shell.SHGetFolderPath(0, csidl, None, 0)
            if p and os.path.isdir(p):
                for a in aliases:
                    mapping[a.lower()] = p
                mapping[os.path.basename(p).lower()] = p
        except Exception:
            pass

    # Downloads & User Profile
    user_profile = os.environ.get("USERPROFILE", "")
    if user_profile and os.path.isdir(user_profile):
        mapping[os.path.basename(user_profile).lower()] = user_profile
        downloads = os.path.join(user_profile, "Downloads")
        if os.path.isdir(downloads):
            mapping["downloads"] = downloads
            mapping["下载"] = downloads

    # OneDrive
    for env_key in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        od = os.environ.get(env_key, "")
        if od and os.path.isdir(od):
            mapping["onedrive"] = od
            mapping[os.path.basename(od).lower()] = od

    return mapping


def _get_desktop_paths() -> List[str]:
    paths: List[str] = []
    for csidl in (shellcon.CSIDL_DESKTOPDIRECTORY, shellcon.CSIDL_COMMON_DESKTOPDIRECTORY):
        try:
            p = shell.SHGetFolderPath(0, csidl, None, 0)
            if p and os.path.isdir(p) and p not in paths:
                paths.append(p)
        except Exception:
            pass
    return paths


def _get_ancestor_hwnds(hwnd: int) -> Tuple[int, Set[int]]:
    ancestors: Set[int] = set()
    cur = hwnd
    steps = 0
    while cur and steps < 32:
        ancestors.add(cur)
        parent = win32gui.GetParent(cur)
        if not parent or parent == cur:
            break
        cur = parent
        steps += 1
    root = user32.GetAncestor(hwnd, GA_ROOT)
    if root:
        ancestors.add(root)
    return root or cur, ancestors


def _get_window_pid(hwnd: int) -> int:
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


class ExplorerDetector:
    """Resolves a screen point (physical px) to a hovered folder/file path."""

    def __init__(self, own_pid: Optional[int] = None):
        self.own_pid = own_pid if own_pid is not None else os.getpid()
        self._uia: Optional[UIAClient] = None
        self._shell_app = None
        self._last_com_use = 0.0

    @cached_property
    def _known_folders(self):
        return _build_known_folders()

    @cached_property
    def _desktop_paths(self):
        return _get_desktop_paths()

    def release_if_idle(self, now: float) -> None:
        if self._uia is not None and now - self._last_com_use >= 30:
            self.close()

    def _ensure_com(self) -> None:
        self._last_com_use = time.monotonic()
        if self._uia is None:
            self._uia = UIAClient()

    def close(self) -> None:
        if self._uia is not None:
            self._uia.close()
            self._uia = None
        self._shell_app = None

    def get_cursor_pos(self) -> Tuple[int, int]:
        pt = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        return pt.x, pt.y

    def detect_at(self, x: int, y: int, only_directories: bool = True) -> Optional[HoveredTarget]:
        hwnd = user32.WindowFromPoint(wintypes.POINT(int(x), int(y)))
        if not hwnd:
            return None

        # If a native Explorer tooltip happens to sit right under the cursor, hide it and re-probe
        try:
            if win32gui.GetClassName(hwnd) == "tooltips_class32":
                user32.ShowWindow(hwnd, 0)
                hwnd = user32.WindowFromPoint(wintypes.POINT(int(x), int(y)))
                if not hwnd:
                    return None
        except Exception:
            pass

        # Ignore our own tooltip / editor / manager windows
        if _get_window_pid(hwnd) == self.own_pid:
            return None

        root_hwnd, ancestors = _get_ancestor_hwnds(hwnd)
        try:
            root_cls = win32gui.GetClassName(root_hwnd)
        except Exception:
            return None

        if root_cls in ("CabinetWClass", "ExploreWClass"):
            return self._detect_in_explorer(x, y, hwnd, root_hwnd, ancestors, only_directories)

        if root_cls in ("Progman", "WorkerW"):
            try:
                cls = win32gui.GetClassName(hwnd)
            except Exception:
                cls = ""
            if cls in ("SysListView32", "SHELLDLL_DefView"):
                return self._detect_on_desktop(x, y, only_directories)

        return None

    def _find_explorer_window(self, root_hwnd: int, ancestors: Set[int]):
        """Find the exact ShellWindow COM object for the hovered Windows 11 tab."""
        from win32com.client import Dispatch
        if self._shell_app is None:
            self._shell_app = Dispatch("Shell.Application")
        try:
            windows = self._shell_app.Windows()
        except Exception:
            self._shell_app = Dispatch("Shell.Application")
            windows = self._shell_app.Windows()

        fallback_visible = None
        fallback_any = None

        count = windows.Count
        for i in range(count):
            try:
                w = windows.Item(i)
                if w is None or int(w.HWND) != int(root_hwnd):
                    continue
                if fallback_any is None:
                    fallback_any = w
                sp = w._oleobj_.QueryInterface(pythoncom.IID_IServiceProvider)
                browser = sp.QueryService(SID_STopLevelBrowser, IID_IShellBrowser)
                tab_hwnd = int(browser.GetWindow())
                view_hwnd = 0
                try:
                    view = browser.QueryActiveShellView()
                    view_hwnd = int(view.GetWindow())
                except Exception:
                    pass

                # Exact hit: the hovered control is inside this tab's HWND tree
                if (view_hwnd and view_hwnd in ancestors) or (tab_hwnd and tab_hwnd in ancestors):
                    return w

                # Secondary match: the currently visible tab inside this CabinetWClass
                if tab_hwnd and win32gui.IsWindow(tab_hwnd) and win32gui.IsWindowVisible(tab_hwnd):
                    fallback_visible = w
            except Exception:
                continue

        return fallback_visible or fallback_any

    def _detect_in_explorer(
        self,
        x: int,
        y: int,
        hwnd: int,
        root_hwnd: int,
        ancestors: Set[int],
        only_directories: bool,
    ) -> Optional[HoveredTarget]:
        self._ensure_com()
        assert self._uia is not None

        el = self._uia.element_from_point(x, y)
        if el is None:
            return None

        # Walk up to find a ListItem / DataItem (main view) or TreeItem (navigation pane)
        item_el: Optional[UIAElement] = None
        item_ct = 0
        cur: Optional[UIAElement] = el
        for _ in range(7):
            if cur is None:
                break
            ct = cur.control_type
            if ct in (UIA_ListItemControlTypeId, UIA_DataItemControlTypeId, UIA_TreeItemControlTypeId):
                item_el = cur
                item_ct = ct
                break
            cur = self._uia.get_parent(cur)

        if item_el is None:
            return None

        rect = item_el.bounding_rect

        # Branch 1: Left navigation tree item
        if item_ct == UIA_TreeItemControlTypeId:
            resolved = self._resolve_tree_item(item_el)
            if resolved and os.path.exists(resolved):
                is_dir = os.path.isdir(resolved)
                if (not only_directories) or is_dir:
                    return HoveredTarget(path=resolved, is_dir=is_dir, rect=rect, source="explorer_tree")
            return None

        # Branch 2: Main file/folder list item
        item_name = item_el.name.strip()
        meta_name = ""
        meta_parent_dir = ""
        for child in self._uia.iter_children(item_el, limit=20):
            aid = child.automation_id
            if aid == "System.ItemNameDisplay" and not meta_name:
                meta_name = (child.get_value_pattern_text() or child.name).strip()
            elif aid in ("System.ItemFolderPathDisplay", "System.ItemFolderPathDisplayNarrow") and not meta_parent_dir:
                meta_parent_dir = (child.get_value_pattern_text() or child.name).strip()

        effective_name = meta_name or item_name
        if not effective_name:
            return None

        # Check drive pattern directly (e.g. in "This PC": "本地磁盘 (F:)")
        drive_match = DRIVE_RE.search(effective_name)
        if drive_match:
            drive_path = drive_match.group(1).upper() + "\\"
            if os.path.isdir(drive_path):
                return HoveredTarget(path=drive_path, is_dir=True, rect=rect, source="explorer_list")

        # If Details/Search/Home exposed explicit parent folder path
        if meta_parent_dir and os.path.isdir(meta_parent_dir):
            cand = os.path.join(meta_parent_dir, effective_name)
            if os.path.exists(cand):
                is_dir = os.path.isdir(cand)
                if (not only_directories) or is_dir:
                    return HoveredTarget(path=cand, is_dir=is_dir, rect=rect, source="explorer_list")

        # Match exact active Explorer tab
        shell_win = self._find_explorer_window(root_hwnd, ancestors)
        if shell_win is not None:
            try:
                folder = shell_win.Document.Folder
                current_dir = str(folder.Self.Path or "")
            except Exception:
                folder = None
                current_dir = ""

            if current_dir and os.path.isdir(current_dir):
                cand = os.path.join(current_dir, effective_name)
                if os.path.exists(cand):
                    is_dir = os.path.isdir(cand)
                    if (not only_directories) or is_dir:
                        return HoveredTarget(path=cand, is_dir=is_dir, rect=rect, source="explorer_list")

                # If Windows hides file extensions and user enabled file notes, scan matches
                if not only_directories:
                    matched = self._match_hidden_extension(current_dir, effective_name)
                    if matched:
                        return HoveredTarget(path=matched, is_dir=False, rect=rect, source="explorer_list")

            # Virtual folder fallback (Quick Access / Home / This PC / Libraries / Search)
            if folder is not None:
                resolved = self._resolve_via_shell_folder(folder, effective_name, item_name)
                if resolved and os.path.exists(resolved):
                    is_dir = os.path.isdir(resolved)
                    if (not only_directories) or is_dir:
                        return HoveredTarget(path=resolved, is_dir=is_dir, rect=rect, source="explorer_list")

        # Known folder name fallback (e.g., Desktop / Documents / Downloads in Home)
        known = self._known_folders.get(effective_name.lower())
        if known and os.path.isdir(known):
            return HoveredTarget(path=known, is_dir=True, rect=rect, source="explorer_list")

        return None

    def _resolve_via_shell_folder(self, folder, effective_name: str, raw_name: str) -> Optional[str]:
        # Try ParseName first (O(1))
        for candidate_name in (effective_name, raw_name):
            if not candidate_name:
                continue
            try:
                item = folder.ParseName(candidate_name)
                if item is not None:
                    p = str(item.Path or "")
                    if p and os.path.exists(p):
                        return p
            except Exception:
                pass

        # Fallback: iterate items up to a safe cap (Quick Access / Home / This PC usually has < 100 items)
        try:
            items = folder.Items()
            count = min(int(items.Count), 250)
            targets = {effective_name.lower(), raw_name.lower()}
            for i in range(count):
                it = items.Item(i)
                if it is None:
                    continue
                n = str(it.Name or "").lower()
                if n in targets:
                    p = str(it.Path or "")
                    if p and os.path.exists(p):
                        return p
        except Exception:
            pass
        return None

    def _resolve_tree_item(self, tree_item: UIAElement) -> Optional[str]:
        """Reconstruct a filesystem path by walking up Explorer's navigation TreeItems."""
        assert self._uia is not None
        chain: List[str] = []
        cur: Optional[UIAElement] = tree_item
        for _ in range(20):
            if cur is None:
                break
            if cur.control_type != UIA_TreeItemControlTypeId:
                break
            label = cur.name.strip()
            if label:
                chain.append(label)
            cur = self._uia.get_parent(cur)

        if not chain:
            return None

        # Walk from ancestor down to leaf, anchoring on the first Drive or Known Folder
        chain.reverse()
        base_path: Optional[str] = None
        start_idx = 0

        for idx, segment in enumerate(chain):
            m = DRIVE_RE.search(segment)
            if m:
                base_path = m.group(1).upper() + "\\"
                start_idx = idx + 1
                break
            known = self._known_folders.get(segment.lower())
            if known:
                base_path = known
                start_idx = idx + 1
                break

        if base_path is None:
            return None

        resolved = base_path
        for seg in chain[start_idx:]:
            # Strip trailing " - 固定" or similar badges if any
            cand = os.path.join(resolved, seg)
            if os.path.exists(cand):
                resolved = cand
            else:
                return None
        return resolved

    def _detect_on_desktop(self, x: int, y: int, only_directories: bool) -> Optional[HoveredTarget]:
        self._ensure_com()
        assert self._uia is not None

        el = self._uia.element_from_point(x, y)
        if el is None:
            return None

        cur: Optional[UIAElement] = el
        item_el: Optional[UIAElement] = None
        for _ in range(4):
            if cur is None:
                break
            if cur.control_type == UIA_ListItemControlTypeId:
                item_el = cur
                break
            cur = self._uia.get_parent(cur)

        if item_el is None:
            return None

        name = item_el.name.strip()
        if not name:
            return None
        rect = item_el.bounding_rect

        for desktop_dir in self._desktop_paths:
            cand = os.path.join(desktop_dir, name)
            if os.path.exists(cand):
                is_dir = os.path.isdir(cand)
                if (not only_directories) or is_dir:
                    return HoveredTarget(path=cand, is_dir=is_dir, rect=rect, source="desktop")
        return None

    @staticmethod
    def _match_hidden_extension(directory: str, stem_name: str) -> Optional[str]:
        target_lower = stem_name.lower()
        try:
            with os.scandir(directory) as it:
                for entry in it:
                    if not entry.is_file():
                        continue
                    stem, _ = os.path.splitext(entry.name)
                    if stem.lower() == target_lower:
                        return entry.path
        except Exception:
            pass
        return None
