"""Lightweight pure-ctypes Windows UI Automation (UIA) client.

Avoids external dependencies (comtypes/uiautomation) by invoking verified
vtable slots on UIAutomationCore.dll COM interfaces directly.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from typing import Optional, Tuple


ole32 = ctypes.windll.ole32
oleaut32 = ctypes.windll.oleaut32


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_ulong),
        ("Data2", ctypes.c_ushort),
        ("Data3", ctypes.c_ushort),
        ("Data4", ctypes.c_ubyte * 8),
    ]


def _guid_from_str(guid_str: str) -> GUID:
    g = GUID()
    hr = ole32.CLSIDFromString(guid_str, ctypes.byref(g))
    if hr != 0:
        raise OSError(f"CLSIDFromString failed for {guid_str}: {hex(hr & 0xFFFFFFFF)}")
    return g


CLSID_CUIAutomation = _guid_from_str("{FF48DBA4-60EF-4201-AA87-54103EEF594E}")
IID_IUIAutomation = _guid_from_str("{30CBE57D-D9D0-452A-AB13-7AC5AC4825EE}")

# UIA ControlType IDs
UIA_EditControlTypeId = 50004
UIA_ListItemControlTypeId = 50007
UIA_TextControlTypeId = 50020
UIA_TreeControlTypeId = 50023
UIA_TreeItemControlTypeId = 50024
UIA_DataItemControlTypeId = 50029
UIA_WindowControlTypeId = 50032
UIA_PaneControlTypeId = 50033

# UIA Pattern IDs
UIA_ValuePatternId = 10002

CLSCTX_INPROC_SERVER = 0x1


def _call_vtable(ptr: int, slot: int, restype, argtypes, *args):
    vtable = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    fn = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(vtable[slot])
    return fn(ptr, *args)


def _release(ptr: Optional[int]) -> None:
    if ptr:
        try:
            _call_vtable(ptr, 2, ctypes.c_ulong, [])
        except Exception:
            pass


def _read_bstr(bstr_ptr: ctypes.c_void_p) -> str:
    if not bstr_ptr.value:
        return ""
    try:
        return ctypes.wstring_at(bstr_ptr.value)
    finally:
        oleaut32.SysFreeString(bstr_ptr)


class UIAElement:
    """Managed wrapper around an IUIAutomationElement COM pointer."""

    def __init__(self, ptr: int):
        self._ptr = ptr

    def __del__(self):
        self.release()

    def release(self) -> None:
        if self._ptr:
            _release(self._ptr)
            self._ptr = 0

    @property
    def ptr(self) -> int:
        return self._ptr

    @property
    def control_type(self) -> int:
        if not self._ptr:
            return 0
        val = ctypes.c_int(0)
        hr = _call_vtable(self._ptr, 21, ctypes.c_long, [ctypes.POINTER(ctypes.c_int)], ctypes.byref(val))
        return val.value if hr == 0 else 0

    @property
    def name(self) -> str:
        if not self._ptr:
            return ""
        bstr = ctypes.c_void_p()
        hr = _call_vtable(self._ptr, 23, ctypes.c_long, [ctypes.POINTER(ctypes.c_void_p)], ctypes.byref(bstr))
        return _read_bstr(bstr) if hr == 0 else ""

    @property
    def automation_id(self) -> str:
        if not self._ptr:
            return ""
        bstr = ctypes.c_void_p()
        hr = _call_vtable(self._ptr, 29, ctypes.c_long, [ctypes.POINTER(ctypes.c_void_p)], ctypes.byref(bstr))
        return _read_bstr(bstr) if hr == 0 else ""

    @property
    def class_name(self) -> str:
        if not self._ptr:
            return ""
        bstr = ctypes.c_void_p()
        hr = _call_vtable(self._ptr, 30, ctypes.c_long, [ctypes.POINTER(ctypes.c_void_p)], ctypes.byref(bstr))
        return _read_bstr(bstr) if hr == 0 else ""

    @property
    def bounding_rect(self) -> Optional[Tuple[int, int, int, int]]:
        if not self._ptr:
            return None
        rect = wintypes.RECT()
        hr = _call_vtable(self._ptr, 43, ctypes.c_long, [ctypes.POINTER(wintypes.RECT)], ctypes.byref(rect))
        if hr != 0:
            return None
        return (rect.left, rect.top, rect.right, rect.bottom)

    def get_value_pattern_text(self) -> str:
        """Read IUIAutomationValuePattern::CurrentValue if supported."""
        if not self._ptr:
            return ""
        p_pat = ctypes.c_void_p()
        hr = _call_vtable(
            self._ptr,
            16,  # GetCurrentPattern
            ctypes.c_long,
            [ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)],
            UIA_ValuePatternId,
            ctypes.byref(p_pat),
        )
        if hr != 0 or not p_pat.value:
            return ""
        try:
            bstr = ctypes.c_void_p()
            hr2 = _call_vtable(
                p_pat.value,
                4,  # IUIAutomationValuePattern::get_CurrentValue
                ctypes.c_long,
                [ctypes.POINTER(ctypes.c_void_p)],
                ctypes.byref(bstr),
            )
            return _read_bstr(bstr) if hr2 == 0 else ""
        finally:
            _release(p_pat.value)


class UIAClient:
    """Thread-local UI Automation client. Create and use on a single COM STA thread."""

    def __init__(self):
        self._uia_ptr = 0
        self._walker_ptr = 0

        p_uia = ctypes.c_void_p()
        hr = ole32.CoCreateInstance(
            ctypes.byref(CLSID_CUIAutomation),
            None,
            CLSCTX_INPROC_SERVER,
            ctypes.byref(IID_IUIAutomation),
            ctypes.byref(p_uia),
        )
        if hr != 0 or not p_uia.value:
            raise RuntimeError(f"CoCreateInstance(CUIAutomation) failed: {hex(hr & 0xFFFFFFFF)}")
        self._uia_ptr = p_uia.value

        p_walker = ctypes.c_void_p()
        hr2 = _call_vtable(
            self._uia_ptr,
            14,  # get_ControlViewWalker
            ctypes.c_long,
            [ctypes.POINTER(ctypes.c_void_p)],
            ctypes.byref(p_walker),
        )
        if hr2 == 0 and p_walker.value:
            self._walker_ptr = p_walker.value

    def close(self) -> None:
        if self._walker_ptr:
            _release(self._walker_ptr)
            self._walker_ptr = 0
        if self._uia_ptr:
            _release(self._uia_ptr)
            self._uia_ptr = 0

    def __del__(self):
        self.close()

    def element_from_point(self, x: int, y: int) -> Optional[UIAElement]:
        if not self._uia_ptr:
            return None
        pt = wintypes.POINT(int(x), int(y))
        p_el = ctypes.c_void_p()
        hr = _call_vtable(
            self._uia_ptr,
            7,  # ElementFromPoint
            ctypes.c_long,
            [wintypes.POINT, ctypes.POINTER(ctypes.c_void_p)],
            pt,
            ctypes.byref(p_el),
        )
        if hr != 0 or not p_el.value:
            return None
        return UIAElement(p_el.value)

    def get_parent(self, element: UIAElement) -> Optional[UIAElement]:
        if not self._walker_ptr or not element.ptr:
            return None
        p_parent = ctypes.c_void_p()
        hr = _call_vtable(
            self._walker_ptr,
            3,  # GetParentElement
            ctypes.c_long,
            [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)],
            element.ptr,
            ctypes.byref(p_parent),
        )
        if hr != 0 or not p_parent.value:
            return None
        return UIAElement(p_parent.value)

    def iter_children(self, element: UIAElement, limit: int = 24):
        """Yield direct ControlView children of a UIAElement."""
        if not self._walker_ptr or not element.ptr:
            return
        p_child = ctypes.c_void_p()
        hr = _call_vtable(
            self._walker_ptr,
            4,  # GetFirstChildElement
            ctypes.c_long,
            [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)],
            element.ptr,
            ctypes.byref(p_child),
        )
        count = 0
        while hr == 0 and p_child.value and count < limit:
            child_el = UIAElement(p_child.value)
            yield child_el
            count += 1
            p_next = ctypes.c_void_p()
            hr = _call_vtable(
                self._walker_ptr,
                6,  # GetNextSiblingElement
                ctypes.c_long,
                [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)],
                child_el.ptr,
                ctypes.byref(p_next),
            )
            p_child = p_next
