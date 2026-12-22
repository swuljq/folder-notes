"""Frameless minimalist floating hover card displaying multi-line / Markdown folder notes."""

from __future__ import annotations

import html
import re
from typing import Any, Dict, List

from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QTimer, Qt
from PySide6.QtGui import QColor, QCursor, QGuiApplication
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from storage import FolderNote
from ui_style import icon
from windows_integration import is_explorer_native_infotip_enabled, suppress_explorer_native_tooltips


DARK_PALETTE = {
    "bg": "#202236",
    "border": "#373A52",
    "title": "#F3F5F8",
    "subtitle": "#8E98A8",
    "body": "#E2E8F0",
    "bullet": "#94A3B8",
    "sub_bullet": "#64748B",
    "tag_bg": "#252A36",
    "tag_fg": "#B7C2D4",
    "footer": "#ADB3CA",
    "code_bg": "#30354B",
    "hr": "#393D55",
    "quote_border": "#475569",
}

LIGHT_PALETTE = {
    "bg": "#FFFFFF",
    "border": "#DCE2EC",
    "title": "#141923",
    "subtitle": "#64748B",
    "body": "#1E293B",
    "bullet": "#64748B",
    "sub_bullet": "#94A3B8",
    "tag_bg": "#F1F5F9",
    "tag_fg": "#475569",
    "footer": "#69728A",
    "code_bg": "#F1F5F9",
    "hr": "#E2E8F0",
    "quote_border": "#CBD5E1",
}

_RE_HEADING = re.compile(r"^(#{1,4})\s+(.+)$")
_RE_HR = re.compile(r"^\s*([-*_])\1{2,}\s*$")
_RE_UL = re.compile(r"^([ \t]*)[-*+]\s+(.*)$")
_RE_OL = re.compile(r"^([ \t]*)(\d+\.)\s+(.*)$")
_RE_TASK = re.compile(r"^\[( |x|X)\]\s+(.*)$")
_RE_QUOTE = re.compile(r"^\s*>\s?(.*)$")
_RE_INLINE_CODE = re.compile(r"`([^`]+)`")
_RE_BOLD_STAR = re.compile(r"\*\*(.+?)\*\*")
_RE_BOLD_UNDER = re.compile(r"__(.+?)__")
_RE_STRIKE = re.compile(r"~~(.+?)~~")
_RE_ITALIC_STAR = re.compile(r"(?<!\*)\*(?!\s)(.+?)(?<!\s)\*(?!\*)")


def _format_inline_markdown(text: str, palette: Dict[str, str], accent: str) -> str:
    """Convert inline Markdown (**bold**, *italic*, ~~strike~~, `code`) safely to HTML."""
    escaped = html.escape(text)
    code_tokens: List[str] = []

    def _stash_code(match: re.Match) -> str:
        idx = len(code_tokens)
        code_html = (
            f"<span style='background-color:{palette['code_bg']}; color:{accent}; "
            f"font-family:Consolas, monospace; font-size:12px;'>&nbsp;{match.group(1)}&nbsp;</span>"
        )
        code_tokens.append(code_html)
        return f"\x00CODE{idx}\x00"

    escaped = _RE_INLINE_CODE.sub(_stash_code, escaped)
    escaped = _RE_BOLD_STAR.sub(f"<b style='color:{palette['title']};'>\\1</b>", escaped)
    escaped = _RE_BOLD_UNDER.sub(f"<b style='color:{palette['title']};'>\\1</b>", escaped)
    escaped = _RE_STRIKE.sub("<s>\\1</s>", escaped)
    escaped = _RE_ITALIC_STAR.sub("<i>\\1</i>", escaped)

    for idx, token_html in enumerate(code_tokens):
        escaped = escaped.replace(f"\x00CODE{idx}\x00", token_html)
    return escaped


def _render_note_html(content: str, render_markdown: bool, palette: Dict[str, str], accent: str) -> str:
    """Render note body to crisp Qt RichText HTML.

    Level-1 lists sit flush-left (0px indent) aligned with normal text;
    only nested sub-lists (Level 2+) indent cleanly by 16px per level.
    """
    base_style = (
        f"color:{palette['body']}; "
        f"font-family:Microsoft YaHei UI,Segoe UI,sans-serif; "
        f"font-size:14px; line-height:135%;"
    )

    if not render_markdown:
        escaped = html.escape(content).replace("\n", "<br>")
        return f"<div style='{base_style}'>{escaped}</div>"

    lines = content.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    blocks: List[str] = []
    indent_stack: List[int] = []
    in_code_block = False
    code_lines: List[str] = []

    def _flush_code_block() -> None:
        if not code_lines:
            return
        code_text = html.escape("\n".join(code_lines)).replace("\n", "<br>").replace(" ", "&nbsp;")
        blocks.append(
            f"<div style='background-color:{palette['code_bg']}; color:{palette['body']}; "
            f"font-family:Consolas, monospace; font-size:12px; padding:5px 8px; margin:3px 0;'>"
            f"{code_text}</div>"
        )
        code_lines.clear()

    for raw_line in lines:
        stripped = raw_line.strip()

        # Fenced code block
        if stripped.startswith("```"):
            indent_stack.clear()
            if in_code_block:
                _flush_code_block()
                in_code_block = False
            else:
                in_code_block = True
            continue

        if in_code_block:
            code_lines.append(raw_line)
            continue

        # Blank line: add gentle vertical spacing without giant gaps
        if not stripped:
            indent_stack.clear()
            if blocks and not blocks[-1].endswith("height:4px;'></div>"):
                blocks.append("<div style='height:4px;'></div>")
            continue

        # Horizontal rule
        if _RE_HR.match(raw_line):
            indent_stack.clear()
            blocks.append(f"<hr style='border:none; border-top:1px solid {palette['hr']}; margin:5px 0;'>")
            continue

        # Heading
        m_head = _RE_HEADING.match(stripped)
        if m_head:
            indent_stack.clear()
            level = len(m_head.group(1))
            size_px = {1: 15, 2: 14, 3: 13, 4: 13}.get(level, 13)
            head_html = _format_inline_markdown(m_head.group(2), palette, accent)
            blocks.append(
                f"<div style='color:{palette['title']}; font-size:{size_px}px; "
                f"font-weight:600; margin:3px 0 2px 0;'>{head_html}</div>"
            )
            continue

        # Blockquote
        m_quote = _RE_QUOTE.match(raw_line)
        if m_quote:
            indent_stack.clear()
            q_html = _format_inline_markdown(m_quote.group(1), palette, accent)
            blocks.append(
                f"<table cellspacing='0' cellpadding='0' style='margin:2px 0;'><tr>"
                f"<td style='background-color:{palette['quote_border']}; width:3px;'></td>"
                f"<td style='padding-left:8px; color:{palette['subtitle']};'>{q_html}</td>"
                f"</tr></table>"
            )
            continue

        # Unordered or ordered list item
        m_ul = _RE_UL.match(raw_line)
        m_ol = None if m_ul else _RE_OL.match(raw_line)
        if m_ul or m_ol:
            if m_ul:
                ws, item_text = m_ul.group(1), m_ul.group(2)
                is_ordered = False
                ordered_marker = ""
            else:
                assert m_ol is not None
                ws, ordered_marker, item_text = m_ol.group(1), m_ol.group(2), m_ol.group(3)
                is_ordered = True

            # Normalize tab to 2 spaces so either 2 spaces or Tab starts a nested level
            indent_cols = len(ws.replace("\t", "  "))
            if not indent_stack:
                indent_stack.append(indent_cols)
            elif indent_cols > indent_stack[-1]:
                indent_stack.append(indent_cols)
            else:
                while len(indent_stack) > 1 and indent_cols < indent_stack[-1]:
                    indent_stack.pop()
                if indent_cols < indent_stack[-1]:
                    indent_stack[-1] = indent_cols

            depth = len(indent_stack) - 1  # 0 = Level 1 (NO indent), 1 = Level 2 (indented), ...
            left_px = min(depth, 4) * 16

            # Task checkbox inside unordered list
            marker_color = palette["bullet"] if depth == 0 else palette["sub_bullet"]
            m_task = _RE_TASK.match(item_text) if not is_ordered else None
            if m_task:
                checked = m_task.group(1).lower() == "x"
                marker = "☑" if checked else "☐"
                marker_color = accent if checked else palette["bullet"]
                item_text = m_task.group(2)
            elif is_ordered:
                marker = html.escape(ordered_marker)
            else:
                marker = "•" if depth == 0 else ("◦" if depth == 1 else "▪")

            item_html = _format_inline_markdown(item_text, palette, accent)
            blocks.append(
                f"<table cellspacing='0' cellpadding='0' style='margin:2px 0 2px {left_px}px;'>"
                f"<tr>"
                f"<td valign='top' style='padding-right:6px; color:{marker_color}; white-space:nowrap;'>{marker}</td>"
                f"<td valign='top' style='color:{palette['body']};'>{item_html}</td>"
                f"</tr></table>"
            )
            continue

        # Normal paragraph line
        indent_stack.clear()
        p_html = _format_inline_markdown(stripped, palette, accent)
        blocks.append(f"<div style='margin:2px 0;'>{p_html}</div>")

    if in_code_block:
        _flush_code_block()

    return f"<div style='{base_style}'>{''.join(blocks)}</div>"


class NoteCard(QWidget):
    """Shared content for the floating window and the inline settings preview."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._outer_layout = QVBoxLayout(self)
        self._outer_layout.setContentsMargins(10, 10, 10, 10)

        self._card = QFrame(self)
        self._card.setObjectName("NoteCard")
        self._outer_layout.addWidget(self._card)

        self._card_layout = QVBoxLayout(self._card)
        self._card_layout.setContentsMargins(0, 0, 0, 0)
        self._card_layout.setSpacing(0)

        # Optional top accent stripe (only shown when header mode is enabled)
        self._accent_bar = QFrame(self._card)
        self._accent_bar.setFixedHeight(3)
        self._card_layout.addWidget(self._accent_bar)

        # Inner content container
        self._inner = QWidget(self._card)
        self._inner_layout = QVBoxLayout(self._inner)
        self._inner_layout.setContentsMargins(16, 13, 16, 12)
        self._inner_layout.setSpacing(8)
        self._card_layout.addWidget(self._inner)

        # Optional header widgets (hidden in minimalist mode)
        self._title_label = QLabel(self._inner)
        self._title_label.setWordWrap(True)
        self._inner_layout.addWidget(self._title_label)

        self._path_label = QLabel(self._inner)
        self._path_label.setWordWrap(True)
        self._inner_layout.addWidget(self._path_label)

        self._tags_container = QWidget(self._inner)
        self._tags_layout = QHBoxLayout(self._tags_container)
        self._tags_layout.setContentsMargins(0, 0, 0, 0)
        self._tags_layout.setSpacing(5)
        self._inner_layout.addWidget(self._tags_container)

        self._divider = QFrame(self._inner)
        self._divider.setFixedHeight(1)
        self._inner_layout.addWidget(self._divider)

        # Main note body
        self._body_label = QLabel(self._inner)
        self._body_label.setWordWrap(True)
        self._body_label.setTextFormat(Qt.TextFormat.RichText)
        self._body_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self._inner_layout.addWidget(self._body_label)

        self._footer_rule = QFrame()
        self._footer_rule.setFixedHeight(1)
        self._inner_layout.addWidget(self._footer_rule)
        footer = QHBoxLayout()
        footer.setSpacing(6)
        self._folder = QLabel()
        footer.addWidget(self._folder)
        self._footer_label = QLabel()
        footer.addWidget(self._footer_label, 1)
        self._shortcut = QLabel()
        self._shortcut.setTextFormat(Qt.TextFormat.PlainText)
        footer.addWidget(self._shortcut)
        self._inner_layout.addLayout(footer)

    def _clear_tags(self) -> None:
        while self._tags_layout.count():
            item = self._tags_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def set_note(self, note: FolderNote, settings: Dict[str, Any]) -> None:
        theme = settings.get("theme", "dark")
        palette = LIGHT_PALETTE if theme == "light" else DARK_PALETTE
        accent = QColor(note.color or "#3B82F6")
        self._folder.setPixmap(icon("folder", accent.name()).pixmap(17))
        # Keep inline code readable on both card themes.
        if theme == "dark":
            accent = accent.lighter(145)
        else:
            accent = accent.darker(155)
        accent = accent.name()
        max_width = int(settings.get("max_width", 360))
        render_md = bool(settings.get("render_markdown", True))
        show_header = bool(settings.get("show_header_in_tooltip", False))
        show_path = bool(settings.get("show_path_in_tooltip", False)) and show_header
        hotkey = settings.get("hotkey", "Ctrl+Alt+N")

        self._card.setStyleSheet(
            f"""
            QFrame#NoteCard {{
                background-color: {palette['bg']};
                border: 1px solid {palette['border']};
                border-radius: 12px;
            }}
            """
        )

        if show_header:
            self._accent_bar.setStyleSheet(
                f"""
                background-color: {accent};
                border-top-left-radius: 7px;
                border-top-right-radius: 7px;
                """
            )
            self._accent_bar.show()
            self._divider.setStyleSheet(f"background-color: {palette['hr']};")
            self._divider.show()

            header_text = note.title if note.title else note.folder_name
            if note.title and note.title != note.folder_name:
                header_html = (
                    f"<span style='color:{palette['title']}; font-size:14px; font-weight:600;'>"
                    f"{html.escape(note.title)}</span> "
                    f"<span style='color:{palette['subtitle']}; font-size:11px;'>({html.escape(note.folder_name)})</span>"
                )
            else:
                header_html = (
                    f"<span style='color:{palette['title']}; font-size:14px; font-weight:600;'>"
                    f"{html.escape(header_text)}</span>"
                )
            self._title_label.setText(header_html)
            self._title_label.show()

            if show_path:
                self._path_label.setText(note.display_path)
                self._path_label.setStyleSheet(
                    f"color: {palette['subtitle']}; font-size: 11px; font-family: 'Segoe UI', 'Microsoft YaHei UI';"
                )
                self._path_label.show()
            else:
                self._path_label.hide()

            self._clear_tags()
            tags = note.tag_list
            if tags:
                for tag in tags[:6]:
                    chip = QLabel(f"#{tag}", self._tags_container)
                    chip.setStyleSheet(
                        f"""
                        background-color: {palette['tag_bg']};
                        color: {palette['tag_fg']};
                        border-radius: 4px;
                        padding: 1px 6px;
                        font-size: 11px;
                        font-family: "Microsoft YaHei UI";
                        """
                    )
                    self._tags_layout.addWidget(chip)
                self._tags_layout.addStretch(1)
                self._tags_container.show()
            else:
                self._tags_container.hide()
        else:
            # Minimalist mode: only show note body + subtle footer
            self._accent_bar.hide()
            self._title_label.hide()
            self._path_label.hide()
            self._clear_tags()
            self._tags_container.hide()
            self._divider.hide()

        self._body_label.setMaximumWidth(max_width)
        self._body_label.setText(_render_note_html(note.content, render_md, palette, accent))

        self._footer_rule.setStyleSheet(f"background: {palette['hr']};")
        self._footer_label.setText(note.updated_at[:16])
        self._footer_label.setStyleSheet(
            f"color: {palette['footer']}; font: 12px 'Segoe UI';"
        )
        self._shortcut.setText(f"{hotkey}  编辑")
        self._shortcut.setStyleSheet(
            f"background: {palette['tag_bg']}; color: {palette['tag_fg']};"
            "font: 11px 'Microsoft YaHei UI'; border-radius: 5px; padding: 2px 6px;"
        )

        self._card.setMaximumWidth(max_width + 34)
        self._card.setMinimumWidth(min(200, max_width))
        self.updateGeometry()


class NoteTooltipWidget(NoteCard):
    """Non-focus-stealing, click-through floating note card."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.ToolTip
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

        shadow = QGraphicsDropShadowEffect(self._card)
        shadow.setBlurRadius(20)
        shadow.setOffset(0, 5)
        shadow.setColor(QColor(0, 0, 0, 90))
        self._card.setGraphicsEffect(shadow)

        self._fade_anim = QPropertyAnimation(self, b"windowOpacity")
        self._fade_anim.setDuration(120)
        self._fade_anim.setStartValue(0.0)
        self._fade_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._target_opacity = 0.96
        self._suppress_timer = QTimer(self)
        self._suppress_timer.setInterval(50)
        self._suppress_timer.timeout.connect(suppress_explorer_native_tooltips)

    def show_note(self, note: FolderNote, settings: Dict[str, Any]) -> None:
        self.set_note(note, settings)
        self._target_opacity = float(settings.get("opacity", 0.96))
        self.adjustSize()
        self._position_near_cursor()

        if settings.get("suppress_native_tooltip", True) and is_explorer_native_infotip_enabled():
            suppress_explorer_native_tooltips()
            self._suppress_timer.start()
        else:
            self._suppress_timer.stop()

        self._fade_anim.stop()
        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()

        self._fade_anim.setEndValue(self._target_opacity)
        self._fade_anim.start()

    def _position_near_cursor(self) -> None:
        cursor_pos = QCursor.pos()
        screen = QGuiApplication.screenAt(cursor_pos) or QGuiApplication.primaryScreen()
        avail = screen.availableGeometry()

        w = self.width()
        h = self.height()
        offset_x = 18
        offset_y = 22

        x = cursor_pos.x() + offset_x
        y = cursor_pos.y() + offset_y

        if x + w > avail.right() - 6:
            x = cursor_pos.x() - w - 12
        if y + h > avail.bottom() - 6:
            y = cursor_pos.y() - h - 12

        x = max(avail.left() + 6, min(x, avail.right() - w - 6))
        y = max(avail.top() + 6, min(y, avail.bottom() - h - 6))
        self.move(QPoint(x, y))

    def hide_note(self) -> None:
        self._suppress_timer.stop()
        self._fade_anim.stop()
        if self.isVisible():
            self.hide()
