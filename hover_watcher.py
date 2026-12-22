"""Background cursor hover watcher running in its own COM STA QThread."""

from __future__ import annotations

import queue
import time
from typing import Optional, Tuple

import pythoncom
import win32api
from PySide6.QtCore import QThread, Signal

from explorer_detector import ExplorerDetector, HoveredTarget


def _movement_time(now: float, previous_sample: float) -> float:
    """Credit idle time only if Windows recorded input since the previous poll."""
    try:
        age_ms = (win32api.GetTickCount() - win32api.GetLastInputInfo()) & 0xFFFFFFFF
    except (OSError, win32api.error):
        return now
    input_time = now - age_ms / 1000
    return input_time if input_time >= previous_sample else now


def _point_in_rect(x: int, y: int, rect: Tuple[int, int, int, int], pad: int = 2) -> bool:
    l, t, r, b = rect
    return (l - pad) <= x <= (r + pad) and (t - pad) <= y <= (b + pad)


class HoverWatcher(QThread):
    """Polls cursor dwell in Explorer/Desktop with minimal CPU usage.

    Signals:
        target_hovered(str): Emitted with the hovered path once dwell threshold is met.
        hover_cleared(): Emitted when the cursor leaves the active item.
        hotkey_target_resolved(str): Emitted in response to an on-demand hotkey probe.
    """

    target_hovered = Signal(str)
    hover_cleared = Signal()
    hotkey_target_resolved = Signal(str)

    def __init__(self, hover_delay_ms: int = 220, only_directories: bool = True, debug: bool = False, parent=None):
        super().__init__(parent)
        self._running = True
        self._enabled = True
        self._debug = debug
        self._hover_delay_sec = max(0.08, hover_delay_ms / 1000.0)
        self._only_directories = only_directories
        self._probe_queue: "queue.Queue[str]" = queue.Queue()

    def set_enabled(self, enabled: bool) -> None:
        if self._enabled != bool(enabled):
            self._enabled = bool(enabled)
            self._probe_queue.put_nowait("reset")

    def set_hover_delay_ms(self, delay_ms: int) -> None:
        self._hover_delay_sec = max(0.08, delay_ms / 1000.0)

    def set_only_directories(self, only_dirs: bool) -> None:
        self._only_directories = bool(only_dirs)

    def request_hotkey_probe(self) -> None:
        """Ask the worker thread to immediately resolve whatever folder is under the cursor."""
        self._probe_queue.put_nowait("probe")

    def stop(self) -> None:
        self._running = False
        self._probe_queue.put_nowait("stop")

    def run(self) -> None:
        pythoncom.CoInitializeEx(pythoncom.COINIT_APARTMENTTHREADED)
        detector = ExplorerDetector()
        try:
            last_x, last_y = detector.get_cursor_pos()
            still_since = time.monotonic()
            probed_for_still = False

            active_target: Optional[HoveredTarget] = None

            sampled_at = still_since
            timeout = 0.0
            while self._running:
                # Commands interrupt the wait, including when hover is disabled.
                try:
                    command = self._probe_queue.get(timeout=timeout)
                except queue.Empty:
                    command = None
                if command == "stop":
                    break
                if command == "reset":
                    if active_target is not None:
                        self.hover_cleared.emit()
                    active_target = None
                    probed_for_still = False
                    still_since = time.monotonic()
                elif command == "probe":
                    try:
                        cx, cy = detector.get_cursor_pos()
                        hit = detector.detect_at(cx, cy, only_directories=self._only_directories)
                    except Exception as exc:
                        if self._debug:
                            print(f"[HoverWatcher] hotkey error: {exc}", flush=True)
                        hit = None
                    self.hotkey_target_resolved.emit(hit.path if hit else "")

                if not self._enabled:
                    detector.close()
                    timeout = None
                    continue

                previous_sample = sampled_at
                now = sampled_at = time.monotonic()
                detector.release_if_idle(now)
                cx, cy = detector.get_cursor_pos()
                timeout = 0.045

                # 2. If a tooltip is active, check whether cursor left its item's bounding box
                if active_target is not None:
                    left_box = False
                    if active_target.rect is not None:
                        if not _point_in_rect(cx, cy, active_target.rect, pad=3):
                            left_box = True
                    else:
                        if abs(cx - last_x) > 10 or abs(cy - last_y) > 10:
                            left_box = True

                    if left_box:
                        active_target = None
                        self.hover_cleared.emit()
                        last_x, last_y = cx, cy
                        still_since = now
                        probed_for_still = False
                        continue

                # 3. Track cursor movement / stillness
                if abs(cx - last_x) > 4 or abs(cy - last_y) > 4:
                    last_x, last_y = cx, cy
                    still_since = _movement_time(now, previous_sample) if probed_for_still else now
                    probed_for_still = False
                elif not probed_for_still and (now - still_since) >= self._hover_delay_sec:
                    probed_for_still = True
                    try:
                        hit = detector.detect_at(cx, cy, only_directories=self._only_directories)
                    except Exception as exc:
                        if self._debug:
                            print(f"[HoverWatcher] detect_at({cx}, {cy}) error: {exc}", flush=True)
                        hit = None

                    if self._debug:
                        print(f"[HoverWatcher] probe ({cx}, {cy}) -> {hit}", flush=True)

                    if hit is not None:
                        if active_target is None or active_target.path.lower() != hit.path.lower():
                            active_target = hit
                            self.target_hovered.emit(hit.path)
                        else:
                            active_target = hit
                    else:
                        if active_target is not None:
                            active_target = None
                            self.hover_cleared.emit()

                # No repeat UIA probes while stationary. Keep fast dismissal
                # inside a detected folder, and slow down over idle desktop/apps.
                elapsed = time.monotonic() - still_since
                if not probed_for_still:
                    timeout = min(timeout, max(0.001, self._hover_delay_sec - elapsed))
                elif active_target is None and elapsed > 1.0:
                    timeout = min(0.25, self._hover_delay_sec * 0.85)
        finally:
            detector.close()
            pythoncom.CoUninitialize()
